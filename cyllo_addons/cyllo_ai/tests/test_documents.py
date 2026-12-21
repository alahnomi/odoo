# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
#    Author: Cyllo(<https://www.cyllo.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
import time
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.cyllo_ai.core.documents import chunking, extract, schema
from odoo.addons.cyllo_ai.core.llm_client import LLMClient

CSV = (b"item,amount,currency\nSolar panels,12000,EUR\nInverters,4500,EUR\n"
       b"Total contract value,16500,EUR\n")


def _llm_reply(page=1, value="16500", quote="Total contract value | 16500 | EUR"):
    return json.dumps({
        'document_type': 'financial_statement', 'title': 'Quote',
        'summary': 'A quote for solar equipment totalling 16500 EUR.',
        'key_points': ['Solar panels 12000', 'Inverters 4500'],
        'fields': [
            {'key': 'Total Value', 'value': value, 'category': 'financial',
             'page': page, 'quote': quote},
            {'key': 'invented', 'value': '999999', 'category': 'financial',
             'page': 1, 'quote': 'not in the document'},
        ],
        'gaps': ['No payment terms stated.'],
    })


class _Pg:
    def __init__(self, no, text, method='text', conf=None):
        self.page_no, self.text, self.method, self.confidence = no, text, method, conf


@tagged('post_install', '-at_install', 'cyllo_ai_docs')
class TestDocumentCore(TransactionCase):
    """Pure-Python layers: detection, extraction, chunking, validation."""

    def test_detect_kind(self):
        self.assertEqual(extract.detect_kind('a.bin', b'%PDF-1.7'), 'pdf')
        self.assertEqual(extract.detect_kind('a.png', b'\x89PNG....'), 'image')
        self.assertEqual(extract.detect_kind('a.csv', b'x,y'), 'csv')
        self.assertEqual(extract.detect_kind('a.xlsx', b'PK\x03\x04'), 'excel')
        self.assertIsNone(extract.detect_kind('a.exe', b'MZ'))

    def test_csv_extraction_keeps_table(self):
        result = extract.extract('q.csv', CSV)
        self.assertEqual(result.doc_type, 'csv')
        self.assertIn('Total contract value | 16500 | EUR', result.pages[0].text)

    def test_text_layer_threshold(self):
        self.assertFalse(extract.has_text_layer('  \n 12 '))
        self.assertTrue(extract.has_text_layer('Annual report ' * 10))

    def test_chunks_keep_page_and_heading(self):
        pages = [_Pg(1, "# Scope\n\n" + "alpha beta gamma. " * 40),
                 _Pg(2, "## Payment\n\nNet 30 days after delivery of the goods.")]
        chunks = chunking.chunk_pages(pages)
        self.assertEqual({c['page_no'] for c in chunks}, {1, 2})
        self.assertTrue(any(c['heading'] == 'Payment' and c['page_no'] == 2 for c in chunks))
        self.assertTrue(all(len(c['text']) <= chunking.CHUNK_CHARS + 50 for c in chunks))

    def test_ungrounded_field_dropped_and_ocr_flagged(self):
        pages = [_Pg(1, 'Total contract value: 16500 EUR', 'text'),
                 _Pg(2, 'Emissions 420 tCO2e', 'ocr', 55.0)]
        good = schema.ground_field({'key': 'total', 'value': '16500', 'page': 1,
                                    'category': 'financial', 'quote': 'x'}, {p.page_no: p for p in pages})
        self.assertEqual(good['confidence'], 'high')
        self.assertTrue(good['needs_review'])          # financial → human check
        ocr = schema.ground_field({'key': 'co2', 'value': '420 tCO2e', 'page': 2,
                                   'category': 'climate'}, {p.page_no: p for p in pages})
        self.assertEqual(ocr['confidence'], 'low')
        self.assertTrue(ocr['from_ocr'])
        self.assertIsNone(schema.ground_field({'key': 'x', 'value': '77', 'page': 1},
                                              {1: pages[0]}))           # not on the page
        self.assertIsNone(schema.ground_field({'key': 'x', 'value': '16500', 'page': 9},
                                              {1: pages[0]}))           # no such page

    def test_validate_rejects_garbage(self):
        with self.assertRaises(ValueError):
            schema.validate({'summary': ''}, [])
        with self.assertRaises(ValueError):
            schema.parse_json('no json here')
        data = schema.validate({'summary': 's', 'document_type': 'hack'}, [])
        self.assertEqual(data['document_type'], 'other')

    def test_prompt_is_delimited_and_bounded(self):
        text, truncated = schema.build_prompt([_Pg(i, 'word ' * 3000) for i in range(1, 30)])
        self.assertTrue(text.startswith('<document>') and text.endswith('</document>'))
        self.assertTrue(truncated)
        self.assertLessEqual(len(text), schema.PROMPT_CHARS + 2000)


@tagged('post_install', '-at_install', 'cyllo_ai_docs')
class TestDocumentFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.alice = cls.env['res.users'].create({
            'name': 'Alice Doc', 'login': 'alice_doc', 'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])]})
        cls.bob = cls.env['res.users'].create({
            'name': 'Bob Doc', 'login': 'bob_doc', 'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])]})

    def _upload(self, user, name='quote.csv', data=CSV, reply=None):
        Doc = self.env['cyllo.ai.document'].with_user(user)
        doc = Doc.create_from_upload(name, data)
        with patch.object(LLMClient, 'is_configured', return_value=True), \
                patch.object(LLMClient, 'complete', return_value=reply or _llm_reply()):
            doc.sudo()._process()
        return doc.sudo()

    def test_process_stores_grounded_fields_only(self):
        doc = self._upload(self.alice)
        self.assertEqual(doc.state, 'done')
        self.assertEqual(doc.doc_type, 'csv')
        self.assertEqual(doc.field_ids.mapped('key'), ['total_value'])   # invented one dropped
        field = doc.field_ids
        self.assertEqual(field.verification, 'pending')                  # financial → unverified
        self.assertIn('No payment terms stated.', doc.gaps)
        self.assertTrue(doc.chunk_ids)

    def test_duplicate_and_version_tracking(self):
        first = self._upload(self.alice)
        again = self.env['cyllo.ai.document'].with_user(self.alice).create_from_upload('quote.csv', CSV)
        self.assertEqual(again.id, first.id)                             # no reprocessing
        new = self.env['cyllo.ai.document'].with_user(self.alice).create_from_upload(
            'quote.csv', CSV + b"Extra,1,EUR\n")
        self.assertEqual(new.version, 2)
        first.invalidate_recordset()
        self.assertFalse(first.is_current)
        self.assertFalse(first.chunk_ids)                                # stale text unsearchable

    def test_other_user_cannot_see_or_search(self):
        doc = self._upload(self.alice)
        Doc = self.env['cyllo.ai.document'].with_user(self.bob)
        self.assertFalse(Doc.search([('id', '=', doc.id)]))
        self.assertEqual(Doc.search_excerpts('solar panels inverters'), [])
        self.assertEqual(Doc.search_excerpts('solar', document_ids=[doc.id]), [])
        with self.assertRaises(AccessError):
            doc.with_user(self.bob).name

    def test_owner_retrieval_cites_page(self):
        doc = self._upload(self.alice)
        hits = self.env['cyllo.ai.document'].with_user(self.alice).search_excerpts('Inverters')
        self.assertTrue(hits)
        self.assertEqual(hits[0]['document_id'], doc.id)
        self.assertEqual(hits[0]['page'], 1)

    def test_users_cannot_edit_ai_output(self):
        doc = self._upload(self.alice)
        with self.assertRaises(AccessError):
            doc.with_user(self.alice).write({'summary': 'tampered'})
        with self.assertRaises(AccessError):
            doc.field_ids.with_user(self.alice).write({'value': '1'})

    def test_verification_is_audited(self):
        doc = self._upload(self.alice)
        doc.field_ids.with_user(self.alice).action_verify()
        self.assertEqual(doc.field_ids.verification, 'verified')
        self.assertIn('verify', doc.log_ids.mapped('action'))

    def test_failure_then_retry_controls(self):
        Doc = self.env['cyllo.ai.document'].with_user(self.alice)
        doc = Doc.create_from_upload('bad.csv', b"a,b\n1,2\n")
        with patch.object(LLMClient, 'is_configured', return_value=True), \
                patch.object(LLMClient, 'complete', return_value='not json'):
            for _i in range(3):
                doc.sudo()._process()
        doc = doc.sudo()
        self.assertEqual(doc.state, 'failed')
        self.assertTrue(doc.error_message)
        doc.with_user(self.alice).action_retry()
        self.assertEqual(doc.sudo().state, 'queued')

    def test_unsupported_and_empty_rejected(self):
        Doc = self.env['cyllo.ai.document'].with_user(self.alice)
        with self.assertRaises(UserError):
            Doc.create_from_upload('x.exe', b'MZ....')
        with self.assertRaises(UserError):
            Doc.create_from_upload('x.csv', b'')

    def test_tools_enforce_access_and_label_untrusted(self):
        from odoo.addons.cyllo_ai.core.tools.base import ToolContext
        from odoo.addons.cyllo_ai.core.tools.documents import DocumentSummaryTool, SearchDocumentsTool
        doc = self._upload(self.alice)
        mine = ToolContext(env=self.env(user=self.alice))
        theirs = ToolContext(env=self.env(user=self.bob))
        out = DocumentSummaryTool().run(mine, document_id=doc.id)
        self.assertIn('untrusted', out['notice'])
        self.assertTrue(any('not yet verified' in w.lower() for w in out['warnings']))
        self.assertIn('error', DocumentSummaryTool().run(theirs, document_id=doc.id))
        self.assertEqual(SearchDocumentsTool().run(theirs, 'solar')['excerpts'], [])

    def test_summary_is_cached_not_regenerated(self):
        doc = self._upload(self.alice)
        from odoo.addons.cyllo_ai.core.tools.base import ToolContext
        from odoo.addons.cyllo_ai.core.tools.documents import DocumentSummaryTool
        with patch.object(LLMClient, 'complete', side_effect=AssertionError('LLM called')):
            DocumentSummaryTool().run(ToolContext(env=self.env(user=self.alice)), document_id=doc.id)

    def test_latency_budget_small_doc(self):
        started = time.monotonic()
        self._upload(self.alice, name='perf.csv', data=CSV * 50)
        self.assertLess(time.monotonic() - started, 5.0)

    def test_token_budget_recorded(self):
        doc = self._upload(self.alice)
        self.assertLessEqual(len(schema.build_prompt(doc.page_ids)[0]), schema.PROMPT_CHARS + 2000)


UPLOAD_SCRIPT = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    async function waitFor(check, label, timeout = 30000) {
        const start = Date.now();
        while (Date.now() - start < timeout) {
            const value = check();
            if (value) { return value; }
            await sleep(100);
        }
        throw new Error("Timed out waiting for " + label);
    }
    const $ = (selector) => document.querySelector(selector);
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_minimized"), "the AI chat");
    (await waitFor(() => $(".o_menu_systray .cy_ai_systray_owl"), "the navbar owl")).click();
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_maximized .cy_ai_add_btn"), "the + button");
    const plus = $(".cy_ai_add_btn");
    const barButtons = [...plus.parentElement.children];
    if (barButtons[1] !== plus && barButtons.indexOf(plus) > barButtons.indexOf($(".cy_ai_agent_btn") || plus)) {
        throw new Error("+ must be left of the agent button");
    }
    const input = $(".cy_ai_input_bar_left input[type=file]");
    let pickerOpened = false;
    input.addEventListener("click", () => { pickerOpened = true; });
    plus.click();
    if (!pickerOpened) {
        throw new Error("Clicking + did not open the file picker");
    }
    const transfer = new DataTransfer();
    transfer.items.add(new File(["item,amount\\nSolar,12000\\nTotal,12000\\n"], "ui_quote.csv", { type: "text/csv" }));
    input.files = transfer.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
    await waitFor(() => $(".cy_ai_doc_chip"), "the document chip");
    if (!$(".cy_ai_doc_chip").innerText.includes("ui_quote.csv")) {
        throw new Error("Chip does not show the file name");
    }
    // The chip must survive the upload response (it once removed itself).
    await waitFor(() => $(".cy_ai_doc_chip:not(.cy_ai_doc_queued)") || $(".cy_ai_doc_queued"), "chip after upload");
    await sleep(2500);
    if (!$(".cy_ai_doc_chip") || !$(".cy_ai_doc_chip").innerText.includes("ui_quote.csv")) {
        throw new Error("The chip disappeared after the upload finished");
    }
    console.log("test successful");
})().catch((error) => console.error(error.message || error));
"""


@tagged('post_install', '-at_install', 'cyllo_ai_docs')
class TestDocumentUploadUi(HttpCase):

    def test_plus_button_uploads_a_document(self):
        self.env['cyllo.ai.config'].search([]).write({'is_active': False})
        self.env['cyllo.ai.config'].create({
            'name': 'UI test', 'is_active': True, 'provider': 'OpenRouter',
            'api_key': 'test-key', 'openrouter_model': 'test/model',
        })
        self.browser_js('/web', UPLOAD_SCRIPT, ready='odoo.isReady', login='admin', timeout=180)
        doc = self.env['cyllo.ai.document'].sudo().search([('name', '=', 'ui_quote.csv')])
        self.assertEqual(len(doc), 1)
        self.assertEqual(doc.user_id, self.env.ref('base.user_admin'))


@tagged('post_install', '-at_install', 'cyllo_ai_docs')
class TestFailedUploadRerun(TransactionCase):

    def test_reupload_after_failure_requeues(self):
        Doc = self.env['cyllo.ai.document']
        doc = Doc.create_from_upload('again.csv', CSV)
        doc.sudo().write({'state': 'failed', 'error_message': 'LLM not configured'})
        again = Doc.create_from_upload('again.csv', CSV)
        self.assertEqual(again.id, doc.id)
        self.assertEqual(again.state, 'queued')
