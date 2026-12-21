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
"""AI Document Intelligence — upload a document, get a grounded summary.

Models
    cyllo.ai.document        one uploaded file version + processing state
    cyllo.ai.document.page   page-level extracted text (text layer or OCR)
    cyllo.ai.document.chunk  searchable excerpts (full-text + optional pgvector)
    cyllo.ai.document.field  structured values, each with page, quote,
                             confidence and a human verification state
    cyllo.ai.document.log    audit trail of every action on a document

Access: a user sees only their own documents inside their allowed companies
(ir.rule); a document linked to a business record is additionally usable only
by someone who can read that record. Retrieval always searches ORM-visible
documents first and only then ranks them, so vector/full-text search can
never reach a document the user could not open.
"""
import hashlib
import json
import logging
import time

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cyllo_ai.core.documents import chunking, extract, schema
from odoo.addons.cyllo_ai.core.llm_client import LLMClient

_logger = logging.getLogger(__name__)

MAX_RETRIES = 3
BATCH_PER_CRON = 5
RRF_K = 60


def vector_literal(vector):
    return '[%s]' % ','.join('%.7f' % v for v in vector)


class CylloAiDocument(models.Model):
    _name = 'cyllo.ai.document'
    _description = 'Cyllo AI Document'
    _order = 'create_date desc, id desc'

    name = fields.Char(required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Owner', required=True, readonly=True,
                              default=lambda self: self.env.user, index=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True,
                                 default=lambda self: self.env.company)
    attachment_id = fields.Many2one('ir.attachment', readonly=True, ondelete='set null')
    mimetype = fields.Char(readonly=True)
    file_size = fields.Integer(readonly=True)
    file_hash = fields.Char(readonly=True, index=True, help='SHA-256 of the uploaded bytes.')
    version = fields.Integer(default=1, readonly=True)
    is_current = fields.Boolean(
        default=True, readonly=True, index=True,
        help='False once a newer upload of the same file name replaced this version.')
    res_model = fields.Char(
        readonly=True, help='Optional business record (e.g. a project) this document belongs to.')
    res_id = fields.Many2oneReference(model_field='res_model', readonly=True, index=True)
    state = fields.Selection(
        [('queued', 'Queued'), ('processing', 'Processing'), ('done', 'Ready'),
         ('failed', 'Failed')], default='queued', readonly=True, index=True)
    doc_type = fields.Selection(
        [('pdf_text', 'PDF (text)'), ('pdf_scanned', 'PDF (scanned)'),
         ('pdf_mixed', 'PDF (text + scanned pages)'), ('image', 'Image'),
         ('excel', 'Excel'), ('csv', 'CSV')], readonly=True)
    category = fields.Selection([(c, c.replace('_', ' ').title()) for c in schema.CATEGORIES],
                                readonly=True, string='Classified As')
    page_count = fields.Integer(readonly=True)
    ocr_page_count = fields.Integer(readonly=True)
    metadata_json = fields.Text(readonly=True)
    title = fields.Char(readonly=True)
    summary = fields.Text(readonly=True)
    key_points = fields.Text(readonly=True, help='JSON list.')
    gaps = fields.Text(readonly=True, help='JSON list of missing or conflicting information.')
    truncated = fields.Boolean(readonly=True, help='The model saw only part of the text.')
    error_message = fields.Text(readonly=True)
    retry_count = fields.Integer(readonly=True)
    processed_date = fields.Datetime(readonly=True)
    processing_ms = fields.Integer(readonly=True)
    prompt_tokens = fields.Integer(readonly=True)
    completion_tokens = fields.Integer(readonly=True)
    embedded = fields.Boolean(readonly=True, help='Chunks have embeddings (semantic search on).')
    page_ids = fields.One2many('cyllo.ai.document.page', 'document_id')
    chunk_ids = fields.One2many('cyllo.ai.document.chunk', 'document_id')
    field_ids = fields.One2many('cyllo.ai.document.field', 'document_id')
    log_ids = fields.One2many('cyllo.ai.document.log', 'document_id')
    unverified_count = fields.Integer(compute='_compute_unverified')

    @api.depends('field_ids.verification')
    def _compute_unverified(self):
        for rec in self:
            rec.unverified_count = len(rec.field_ids.filtered(
                lambda f: f.needs_review and f.verification == 'pending'))

    # -- access ---------------------------------------------------------------

    def _check_source_access(self):
        """Raise if a linked business record is not readable by the user."""
        for rec in self:
            if rec.res_model and rec.res_id and rec.res_model in self.env:
                target = self.env[rec.res_model].browse(rec.res_id)
                if not target.exists() or not target.has_access('read'):
                    raise AccessError(_("You no longer have access to the record this "
                                        "document belongs to."))
                target.check_access('read')

    def _accessible(self):
        """Documents the user may use: ACL + rules (via ORM) + source record."""
        out = self.browse()
        for rec in self:
            try:
                rec.check_access('read')
                rec._check_source_access()
            except AccessError:
                continue
            out |= rec
        return out

    # -- audit ----------------------------------------------------------------

    def _log(self, action, detail=''):
        Log = self.env['cyllo.ai.document.log'].sudo()
        for rec in self:
            Log.create({'document_id': rec.id, 'document_name': rec.name, 'user_id': self.env.user.id,
                        'action': action, 'detail': (detail or '')[:2000]})

    # -- upload / dedupe / versioning -----------------------------------------

    @api.model
    def create_from_upload(self, filename, data, res_model=None, res_id=None):
        """Store an upload and queue it. Returns the document record.

        Same bytes by the same user in the same company reuse the existing
        document (no re-processing). Same file name with different bytes
        becomes version N+1 and invalidates the previous version."""
        if not data:
            raise UserError(_("The file is empty."))
        kind = extract.detect_kind(filename, data[:16])
        if not kind:
            raise UserError(_("Unsupported file type. Use PDF, image, Excel or CSV."))
        if len(data) > extract.MAX_FILE_BYTES:
            raise UserError(_("The file is larger than %s MB.", extract.MAX_FILE_BYTES // 1048576))
        if res_model and res_id:
            if res_model not in self.env or not self.env[res_model].browse(res_id).exists():
                raise UserError(_("The linked record does not exist."))
            self.env[res_model].browse(res_id).check_access('read')
        digest = hashlib.sha256(data).hexdigest()
        scope = [('user_id', '=', self.env.uid), ('company_id', '=', self.env.company.id),
                 ('res_model', '=', res_model or False), ('res_id', '=', res_id or False)]
        same = self.search(scope + [('file_hash', '=', digest), ('is_current', '=', True)], limit=1)
        if same:
            if same.state == 'failed':
                # A failed result is not worth reusing: the cause (e.g. the LLM
                # was not configured yet) may be fixed, so run it again.
                same._log('retry', 'Identical file re-uploaded after a failure.')
                same.sudo().write({'retry_count': 0})
                same.action_enqueue()
            else:
                same._log('duplicate', 'Identical file re-uploaded; existing result reused.')
            return same
        previous = self.search(scope + [('name', '=', filename), ('is_current', '=', True)],
                               order='version desc', limit=1)
        attachment = self.env['ir.attachment'].sudo().create({
            'name': filename, 'raw': data, 'res_model': self._name,
            'res_id': 0, 'type': 'binary'})
        # Users hold read-only ACLs on these models (they must not edit
        # summaries or fields); the service writes on their behalf, with the
        # owner and company pinned to the caller.
        rec = self.sudo().create({
            'user_id': self.env.uid, 'company_id': self.env.company.id,
            'name': filename, 'attachment_id': attachment.id, 'file_hash': digest,
            'file_size': len(data), 'mimetype': attachment.mimetype,
            'version': previous.version + 1 if previous else 1,
            'res_model': res_model or False, 'res_id': res_id or False,
        })
        attachment.write({'res_id': rec.id})
        if previous:
            previous._invalidate_version(rec)
        rec._log('upload', 'v%s sha256=%s' % (rec.version, digest[:12]))
        rec.action_enqueue()
        return self.browse(rec.id)

    def _invalidate_version(self, newer):
        """A newer upload supersedes this one: drop its searchable content so
        stale text can never be retrieved, but keep the record for audit."""
        for rec in self.sudo():
            rec.chunk_ids.unlink()
            rec.write({'is_current': False})
            rec._log('superseded', 'Replaced by version %s.' % newer.version)

    # -- queue ----------------------------------------------------------------

    def action_enqueue(self):
        self.sudo().write({'state': 'queued', 'error_message': False})
        cron = self.env.ref('cyllo_ai.ir_cron_process_documents', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    def action_retry(self):
        for rec in self:
            rec.check_access('read')   # record rule: owner (or admin) only
            if rec.state != 'failed':
                continue
            rec.sudo().write({'retry_count': 0})
            rec._log('retry', 'Manual retry.')
            rec.action_enqueue()

    @api.model
    def _cron_process_queue(self):
        queued = self.sudo().search([('state', '=', 'queued'), ('is_current', '=', True)],
                                    order='id', limit=BATCH_PER_CRON)
        for rec in queued:
            try:
                rec.write({'state': 'processing'})
                self.env.cr.commit()   # lets the UI show "Reading…" while we work
                rec._process()
            except Exception:   # noqa: BLE001 - one bad file must not stall the queue
                _logger.exception("[cyllo_ai] document %s failed", rec.id)
            self.env.cr.commit()
        if self.sudo().search_count([('state', '=', 'queued'), ('is_current', '=', True)]):
            self.env.ref('cyllo_ai.ir_cron_process_documents')._trigger()

    # -- processing -----------------------------------------------------------

    def _process(self):
        """Extract → chunk → classify/summarise → embed, with status + audit."""
        self.ensure_one()
        started = time.monotonic()
        rec = self.sudo()
        rec.write({'state': 'processing'})
        try:
            with self.env.cr.savepoint():   # a failure leaves no half-written pages
                raw = rec.attachment_id.raw
                result = extract.extract(rec.name, raw.content if raw else b'')
                rec._store_pages(result)
                rec._store_chunks()
                rec._summarise(result)
                rec._embed_chunks()
                rec.write({'state': 'done', 'processed_date': fields.Datetime.now(),
                           'error_message': False,
                           'processing_ms': int((time.monotonic() - started) * 1000)})
            rec._log('processed', 'type=%s pages=%s ocr=%s ms=%s' % (
                rec.doc_type, rec.page_count, rec.ocr_page_count, rec.processing_ms))
        except Exception as exc:   # noqa: BLE001
            self.env.invalidate_all()
            retries = rec.retry_count + 1
            transient = not isinstance(exc, (extract.ExtractionError, extract.ExtractionUnavailable))
            rec = self.sudo().browse(self.id)
            rec.write({'state': 'queued' if (transient and retries < MAX_RETRIES) else 'failed',
                       'retry_count': retries, 'error_message': str(exc)[:1000]})
            rec._log('error', str(exc))
            if rec.state == 'queued':
                self.env.ref('cyllo_ai.ir_cron_process_documents')._trigger()

    def _store_pages(self, result):
        self.page_ids.unlink()
        self.field_ids.unlink()
        self.env['cyllo.ai.document.page'].create([{
            'document_id': self.id, 'page_no': p.page_no, 'label': p.label,
            'text': p.text, 'method': p.method,
            'ocr_confidence': p.confidence or 0.0,
        } for p in result.pages])
        meta = dict(result.metadata)
        self.write({
            'doc_type': result.doc_type, 'page_count': len(result.pages),
            'ocr_page_count': result.ocr_pages,
            'metadata_json': json.dumps(meta, default=str),
        })
        if not any((p.text or '').strip() for p in result.pages):
            raise extract.ExtractionError("No readable text was found in the document.")

    def _store_chunks(self):
        self.chunk_ids.unlink()
        pages = {p.page_no: p for p in self.page_ids}
        rows = chunking.chunk_pages(self.page_ids.sorted('page_no'))
        self.env['cyllo.ai.document.chunk'].create([{
            'document_id': self.id, 'page_no': c['page_no'], 'heading': c['heading'],
            'text': c['text'], 'from_ocr': pages[c['page_no']].method == 'ocr',
            'sequence': i,
        } for i, c in enumerate(rows)])

    def _summarise(self, result):
        """One LLM call: classify + summary + grounded structured fields."""
        text, truncated = schema.build_prompt(result.pages)
        sink = {'prompt': 0, 'completion': 0, 'total': 0}
        llm = LLMClient(self.with_context(cyllo_ai_usage=sink).env)
        if not llm.is_configured():
            raise UserError(_("Cyllo AI is not configured. Add an LLM provider first."))
        messages = [{'role': 'user', 'content': schema.SYSTEM_RULES + '\n\n' + text}]
        data, last = None, None
        for attempt in range(2):   # one repair attempt for malformed output
            raw = llm.complete(messages, timeout=120)
            try:
                data = schema.validate(schema.parse_json(raw), result.pages)
                break
            except ValueError as exc:
                last = exc
                messages = messages + [
                    {'role': 'assistant', 'content': raw or ''},
                    {'role': 'user', 'content': "That was not valid. Return ONLY the JSON "
                                                 "object in the required shape. Problem: %s" % exc}]
        if data is None:
            raise UserError(_("The model returned an unusable result (%s).", last))
        self.write({
            'category': data['document_type'], 'title': data['title'],
            'summary': data['summary'], 'key_points': json.dumps(data['key_points']),
            'gaps': json.dumps(data['gaps']), 'truncated': truncated,
            'prompt_tokens': sink['prompt'], 'completion_tokens': sink['completion'],
        })
        self.env['cyllo.ai.document.field'].create([dict(
            document_id=self.id, key=f['key'], value=f['value'], category=f['category'],
            page_no=f['page_no'], quote=f['quote'], confidence=f['confidence'],
            from_ocr=f['from_ocr'], needs_review=f['needs_review'],
            verification='pending' if f['needs_review'] else 'not_required',
        ) for f in data['fields']])

    def _embed_chunks(self):
        """Embed once per version, in one batched call. Skipped (full-text
        search still works) when no embedding service or pgvector exists."""
        service = self.env.get('cyllo.ai.embedding')
        if service is None or not service._embedding_model() or not self.env['cyllo.ai.document.chunk']._has_vector():
            return
        chunks = self.chunk_ids.sorted('sequence')
        try:
            vectors = service._embed([c.text for c in chunks])
        except UserError as exc:   # semantic search is optional; keep the document usable
            self._log('embed_skipped', str(exc))
            return
        cr = self.env.cr
        for chunk, vec in zip(chunks, vectors):
            cr.execute("UPDATE cyllo_ai_document_chunk SET embedding = %s::vector WHERE id = %s",
                       (vector_literal(vec), chunk.id))
        self.write({'embedded': True})

    # -- views for the AI / UI ------------------------------------------------

    def _public_status(self):
        return {'id': self.id, 'name': self.name, 'state': self.state, 'version': self.version,
                'error': self.error_message or '', 'retry_count': self.retry_count,
                'category': self.category or '', 'pages': self.page_count,
                'ocr_pages': self.ocr_page_count}

    def _summary_payload(self):
        """Cached, citable overview for the model. Never raw OCR-as-verified."""
        self.ensure_one()
        fields_ = [{
            'key': f.key, 'value': f.value, 'page': f.page_no, 'confidence': f.confidence,
            'verification': f.verification, 'from_ocr': f.from_ocr,
        } for f in self.field_ids]
        warnings = []
        if self.ocr_page_count:
            warnings.append("%d page(s) were read by OCR and may contain errors." % self.ocr_page_count)
        if self.truncated:
            warnings.append("The document was long; the summary covers a sample of every page.")
        if any(f['verification'] == 'pending' for f in fields_):
            warnings.append("Financial/legal/climate values below are NOT yet verified by a "
                            "person: say so when you quote them.")
        return {
            'document_id': self.id, 'name': self.name, 'version': self.version,
            'status': self.state, 'type': self.doc_type, 'classified_as': self.category,
            'pages': self.page_count, 'summary': self.summary or '',
            'key_points': json.loads(self.key_points or '[]'),
            'missing_or_conflicting': json.loads(self.gaps or '[]'),
            'fields': fields_, 'warnings': warnings,
            'cite_as': '%s, page N' % self.name,
        }

    # -- retrieval ------------------------------------------------------------

    @api.model
    def search_excerpts(self, query, document_ids=None, limit=5):
        """Hybrid (full-text + vector, reciprocal-rank fused) retrieval over the
        documents the user may read. Returns the smallest useful excerpts."""
        domain = [('state', '=', 'done'), ('is_current', '=', True)]
        if document_ids:
            domain.append(('id', 'in', list(document_ids)))
        docs = self.search(domain)._accessible()   # ACL FIRST; ranking only inside this set
        if not docs or not (query or '').strip():
            return []
        Chunk = self.env['cyllo.ai.document.chunk']
        limit = max(1, min(int(limit or 5), 8))
        ranked = Chunk._rank(docs.ids, query, limit * 3)
        out = []
        for chunk in Chunk.browse([cid for cid, _s in ranked][:limit]):
            out.append({
                'document_id': chunk.document_id.id, 'document': chunk.document_id.name,
                'version': chunk.document_id.version, 'page': chunk.page_no,
                'section': chunk.heading or '', 'from_ocr': chunk.from_ocr,
                'text': chunk.text[:1500],
            })
        return out


class CylloAiDocumentPage(models.Model):
    _name = 'cyllo.ai.document.page'
    _description = 'Cyllo AI Document Page'
    _order = 'document_id, page_no'

    document_id = fields.Many2one('cyllo.ai.document', required=True, ondelete='cascade', index=True)
    page_no = fields.Integer(required=True)
    label = fields.Char(help='Sheet name for spreadsheets.')
    text = fields.Text()
    method = fields.Selection([('text', 'Text layer'), ('ocr', 'OCR'), ('table', 'Table')],
                              default='text')
    ocr_confidence = fields.Float()
    user_id = fields.Many2one(related='document_id.user_id', store=True, index=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)


class CylloAiDocumentField(models.Model):
    _name = 'cyllo.ai.document.field'
    _description = 'Cyllo AI Document Field'
    _order = 'document_id, page_no, id'

    document_id = fields.Many2one('cyllo.ai.document', required=True, ondelete='cascade', index=True)
    key = fields.Char(required=True)
    value = fields.Char(required=True)
    category = fields.Selection([(c, c.title()) for c in schema.FIELD_CATEGORIES])
    page_no = fields.Integer()
    quote = fields.Char()
    confidence = fields.Selection([('high', 'High'), ('medium', 'Medium'), ('low', 'Low')])
    from_ocr = fields.Boolean()
    needs_review = fields.Boolean(help='Financial, legal, climate or OCR-derived.')
    verification = fields.Selection(
        [('not_required', 'Not required'), ('pending', 'Needs verification'),
         ('verified', 'Verified'), ('rejected', 'Rejected')], default='pending')
    verified_by = fields.Many2one('res.users', readonly=True)
    verified_date = fields.Datetime(readonly=True)
    user_id = fields.Many2one(related='document_id.user_id', store=True, index=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)

    def action_verify(self):
        self._set_verification('verified')

    def action_reject(self):
        self._set_verification('rejected')

    def _set_verification(self, state):
        for rec in self:
            rec.document_id.check_access('read')   # record rule: owner (or admin) only
            rec.sudo().write({'verification': state, 'verified_by': self.env.uid,
                              'verified_date': fields.Datetime.now()})
            rec.document_id._log('verify', '%s %s=%s p%s' % (state, rec.key, rec.value, rec.page_no))


class CylloAiDocumentChunk(models.Model):
    _name = 'cyllo.ai.document.chunk'
    _description = 'Cyllo AI Document Chunk'
    _order = 'document_id, sequence'

    document_id = fields.Many2one('cyllo.ai.document', required=True, ondelete='cascade', index=True)
    page_no = fields.Integer()
    heading = fields.Char()
    text = fields.Text(required=True)
    sequence = fields.Integer()
    from_ocr = fields.Boolean()
    user_id = fields.Many2one(related='document_id.user_id', store=True, index=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)
    res_model = fields.Char(related='document_id.res_model', store=True)
    res_id = fields.Many2oneReference(model_field='res_model', related='document_id.res_id', store=True)

    def init(self):
        """Full-text column + index always; pgvector column when available."""
        cr = self.env.cr
        cr.execute("""
            ALTER TABLE cyllo_ai_document_chunk ADD COLUMN IF NOT EXISTS fts tsvector
            GENERATED ALWAYS AS (to_tsvector('simple', coalesce(text, ''))) STORED""")
        cr.execute("CREATE INDEX IF NOT EXISTS cyllo_ai_document_chunk_fts_idx "
                   "ON cyllo_ai_document_chunk USING gin (fts)")
        cr.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        if cr.fetchone():
            # Same size the shared cyllo.ai.embedding service produces.
            dims = 768
            cr.execute("ALTER TABLE cyllo_ai_document_chunk ADD COLUMN IF NOT EXISTS "
                       "embedding vector(%d)" % int(dims))
            cr.execute("CREATE INDEX IF NOT EXISTS cyllo_ai_document_chunk_emb_idx "
                       "ON cyllo_ai_document_chunk USING hnsw (embedding vector_cosine_ops)")

    @api.model
    def _has_vector(self):
        self.env.cr.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'cyllo_ai_document_chunk' AND column_name = 'embedding'""")
        return bool(self.env.cr.fetchone())

    @api.model
    def _rank(self, document_ids, query, limit):
        """Reciprocal-rank fusion of full-text and vector ranks, restricted to
        ``document_ids`` (already access-checked by the caller)."""
        cr = self.env.cr
        scores = {}
        words = [w for w in ''.join(c if c.isalnum() else ' ' for c in query).split() if len(w) > 1]
        if words:
            cr.execute("""
                SELECT id FROM cyllo_ai_document_chunk
                WHERE document_id = ANY(%s) AND fts @@ to_tsquery('simple', %s)
                ORDER BY ts_rank(fts, to_tsquery('simple', %s)) DESC LIMIT %s""",
                       (list(document_ids), ' | '.join(words[:12]), ' | '.join(words[:12]), limit))
            for rank, (cid,) in enumerate(cr.fetchall()):
                scores[cid] = scores.get(cid, 0) + 1.0 / (RRF_K + rank)
        service = self.env.get('cyllo.ai.embedding')
        if service is not None and self._has_vector() and service._embedding_model():
            try:
                vec = service._embed([query])[0]
            except UserError:
                vec = None
            if vec:
                cr.execute("""
                    SELECT id FROM cyllo_ai_document_chunk
                    WHERE document_id = ANY(%s) AND embedding IS NOT NULL
                    ORDER BY embedding <=> %s::vector LIMIT %s""",
                           (list(document_ids), vector_literal(vec), limit))
                for rank, (cid,) in enumerate(cr.fetchall()):
                    scores[cid] = scores.get(cid, 0) + 1.0 / (RRF_K + rank)
        return sorted(scores.items(), key=lambda kv: -kv[1])[:limit]


class CylloAiDocumentLog(models.Model):
    _name = 'cyllo.ai.document.log'
    _description = 'Cyllo AI Document Audit Log'
    _order = 'create_date desc, id desc'

    document_id = fields.Many2one('cyllo.ai.document', ondelete='set null', index=True)
    document_name = fields.Char(readonly=True)
    user_id = fields.Many2one('res.users', readonly=True)
    action = fields.Char(readonly=True, index=True)
    detail = fields.Text(readonly=True)
