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
"""Tests for the communication tools: send_email / send_text preview+confirm."""
import json

from unittest.mock import patch

from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.cyllo_ai.core.tools.builtins import build_default_registry


class TestCommunicationTools(TransactionCase):

    def setUp(self):
        super().setUp()
        self.tools = self.env["chatbot.tools"]
        # prepare_email() refuses to draft until an outgoing server exists.
        # The test is about the draft/confirm flow, so provide a dummy server.
        if not self.env["ir.mail_server"].search([], limit=1):
            self.env["ir.mail_server"].create({
                "name": "Test SMTP",
                "smtp_host": "localhost",
                "smtp_port": 25,
            })
        self.partner = self.env["res.partner"].create({
            "name": "Comm Test Partner",
            "email": "comm.test@example.com",
            "phone": "+10000000001",
        })
        self.no_contact = self.env["res.partner"].create({
            "name": "No Contact Partner",
        })

    # -- prepare_email ----------------------------------------------------------

    def test_prepare_email_pauses_with_preview(self):
        out = self.tools.prepare_email("Hello,\nYour order shipped.\nThanks",
                                       partner_id=self.partner.id,
                                       subject="Order update")
        self.assertTrue(out.get("__interrupt__"), "must pause for confirmation")
        self.assertIn("comm.test@example.com", out["message"])
        self.assertIn("Order update", out["message"])
        payload = json.loads(out["pending_query"])
        self.assertEqual(payload["kind"], "send_email")
        self.assertEqual(payload["partner_id"], self.partner.id)
        self.assertEqual(payload["body"], "Hello,\nYour order shipped.\nThanks")

    def test_prepare_email_resolves_by_name(self):
        out = self.tools.prepare_email("hi", partner="Comm Test Partner")
        self.assertTrue(out.get("__interrupt__"))
        self.assertEqual(json.loads(out["pending_query"])["partner_id"], self.partner.id)

    def test_prepare_email_default_subject(self):
        out = self.tools.prepare_email("hi", partner_id=self.partner.id)
        payload = json.loads(out["pending_query"])
        self.assertTrue(payload["subject"], "a default subject must be set")

    def test_prepare_email_errors(self):
        self.assertIn("error", self.tools.prepare_email("", partner_id=self.partner.id))
        self.assertIn("error", self.tools.prepare_email("hi"))  # no recipient
        self.assertIn("error", self.tools.prepare_email("hi", partner="Zzyzx Nobody"))
        out = self.tools.prepare_email("hi", partner_id=self.no_contact.id)
        self.assertIn("error", out)
        self.assertIn("email", out["error"])

    # -- execute_confirmed_email -------------------------------------------------

    def test_execute_confirmed_email_posts_message(self):
        before = len(self.partner.message_ids)
        query = json.dumps({"kind": "send_email", "partner_id": self.partner.id,
                            "subject": "Test subject", "body": "line1\nline2"})
        with self._server_answers('sent'):
            out = self.tools.execute_confirmed_email(query)
        self.assertIn("message", out)
        self.assertIn("✅", out["message"])
        self.partner.invalidate_recordset()
        msgs = self.partner.message_ids
        self.assertEqual(len(msgs), before + 1)
        self.assertEqual(msgs[0].subject, "Test subject")
        self.assertIn("line1", msgs[0].body)
        self.assertIn(self.partner, msgs[0].partner_ids)

    def _confirm_email(self, partner):
        return self.tools.execute_confirmed_email(json.dumps({
            "kind": "send_email", "partner_id": partner.id,
            "subject": "Overdue invoice", "body": "Please pay."}))

    @staticmethod
    def _server_answers(state, reason=False):
        """Odoo never really sends mail in tests, so simulate the answer of the
        mail server: ``mail.mail.send`` leaves each mail in ``state``."""
        def send(self, *args, **kwargs):
            if state == 'sent':
                self.unlink()  # a delivered mail is deleted (auto_delete)
            else:
                self.write({'state': state, 'failure_reason': reason})
        # In tests Odoo sends inside message_post (send_after_commit); in
        # production that happens after the commit, so defer it here too.
        class Both:
            def __enter__(self_inner):
                self_inner.patches = [
                    patch('odoo.addons.mail.models.mail_mail.MailMail.send', send),
                    patch('odoo.addons.mail.models.mail_mail.MailMail.send_after_commit',
                          lambda self: None),
                ]
                for item in self_inner.patches:
                    item.start()

            def __exit__(self_inner, *exc):
                for item in self_inner.patches:
                    item.stop()
        return Both()

    def test_confirmed_email_reports_a_refused_delivery(self):
        """A mail server that refuses the message must show up in the reply,
        not be reported as sent."""
        with self._server_answers('exception', '550 5.7.1\nRelay access denied'):
            out = self._confirm_email(self.partner)
        self.assertIn("error", out)
        self.assertIn("NOT delivered", out["error"])
        self.assertIn("550 5.7.1 Relay access denied", out["error"])
        self.assertNotIn("✅", out["error"])
        self.assertNotIn("Tell the user", out["error"])  # shown to the user verbatim

    def test_confirmed_email_reports_what_the_server_accepted(self):
        # Odoo deletes a delivered mail; reading it afterwards used to turn a
        # successful send into a "Record does not exist" failure.
        with self._server_answers('sent'):
            out = self._confirm_email(self.partner)
        self.assertIn("✅", out["message"])
        self.assertIn("accepted", out["message"])
        self.assertIn(self.partner.email, out["message"])

    def test_confirmed_email_says_when_it_is_only_queued(self):
        with self._server_answers('outgoing'):
            out = self._confirm_email(self.partner)
        self.assertIn("queued", out["message"])
        self.assertNotIn("✅", out["message"])

    def test_confirmed_email_says_so_when_no_email_was_generated(self):
        """A recipient who only gets notifications inside Odoo gets no email."""
        user = new_test_user(self.env, login='cy_mail_inbox', groups='base.group_user',
                             email='inbox.user@example.com', notification_type='inbox')
        out = self._confirm_email(user.partner_id)
        self.assertIn("error", out)
        self.assertIn("no email was generated", out["error"])

    # -- an address the user typed ------------------------------------------------

    def test_prepare_email_to_a_typed_address(self):
        out = self.tools.prepare_email("hi", email="Testing.User@Gmail.com")
        self.assertTrue(out.get("__interrupt__"))
        self.assertIn("**To:** testing.user@gmail.com", out["message"])
        self.assertEqual(json.loads(out["pending_query"])["email"], "testing.user@gmail.com")

    def test_typed_address_wins_over_the_partners_own(self):
        out = self.tools.prepare_email("hi", partner_id=self.partner.id, email="me@gmail.com")
        self.assertIn("me@gmail.com", out["message"])
        self.assertNotIn(self.partner.email, out["message"])
        self.assertEqual(json.loads(out["pending_query"])["email"], "me@gmail.com")

    def test_prepare_email_refuses_an_invalid_address(self):
        out = self.tools.prepare_email("hi", email="not an address")
        self.assertIn("not a valid email address", out["error"])

    def test_confirmed_email_to_a_typed_address_is_sent_there(self):
        query = json.dumps({"kind": "send_email", "partner_id": False,
                            "email": "testing.user@gmail.com",
                            "subject": "Overdue invoice", "body": "Please pay."})
        with self._server_answers('exception', '535 Authentication failed'):
            out = self.tools.execute_confirmed_email(query)
        mail = self.env['mail.mail'].sudo().search([('email_to', '=', 'testing.user@gmail.com')])
        self.assertEqual(len(mail), 1)
        self.assertEqual(mail.subject, "Overdue invoice")
        self.assertIn("Please pay.", mail.body_html)
        self.assertIn("NOT delivered", out["error"])
        self.assertIn("testing.user@gmail.com", out["error"])
        with self._server_answers('sent'):
            out = self.tools.execute_confirmed_email(query)
        self.assertIn("✅", out["message"])
        self.assertIn("testing.user@gmail.com", out["message"])

    def test_execute_confirmed_email_bad_payload(self):
        self.assertIn("error", self.tools.execute_confirmed_email("not json"))

    # -- prepare_text_message ------------------------------------------------------

    def test_prepare_text_requires_message(self):
        self.assertIn("error", self.tools.prepare_text_message(""))

    def test_prepare_text_gateway_paths(self):
        out = self.tools.prepare_text_message("ping", partner_id=self.partner.id)
        if 'send.sms' not in self.env:
            self.assertIn("not installed", out["error"])
        elif not self.env['sms.gateway.config'].search([('is_active', '=', True)], limit=1):
            self.assertIn("gateway", out["error"])
        else:
            self.assertTrue(out.get("__interrupt__"))
            payload = json.loads(out["pending_query"])
            self.assertEqual(payload["kind"], "send_text")
            self.assertEqual(payload["number"], self.partner.phone)

    def test_prepare_text_no_number(self):
        if 'send.sms' not in self.env:
            self.skipTest("sms gateway module not installed")
        if not self.env['sms.gateway.config'].search([('is_active', '=', True)], limit=1):
            self.skipTest("no active sms gateway")
        out = self.tools.prepare_text_message("ping", partner_id=self.no_contact.id)
        self.assertIn("error", out)
        self.assertIn("phone", out["error"])

    # -- registration -------------------------------------------------------------

    def test_tools_registered_as_write_tools(self):
        reg = build_default_registry()
        for name in ("send_email", "send_text"):
            tool = reg.get(name)
            self.assertFalse(tool.is_read_only, f"{name} must be a write tool")
            self.assertEqual(tool.input_schema["required"], ["message"])
