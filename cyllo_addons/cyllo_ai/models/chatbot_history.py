# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cyllo(<https://www.cyllo.com>)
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
"""Chat transcript + the single source of truth for Cyllo AI sessions.

A Cyllo AI session is a direct Discuss chat between a user and the Cyllo AI
partner.  ``chatbot.history`` keeps the rich transcript used by the AI screen
(charts, widgets, token usage, ...), while the linked ``discuss.channel`` is
what the Discuss AI tab shows.  Both point at the same session, so renaming,
deleting and listing a conversation stays in sync in both places.

Older sessions created before the Discuss bridge only have ``chatbot.history``
rows.  They are migrated lazily: a Discuss chat is created and the transcript
is replayed into it the first time the session list is read.
"""
import json
import logging

from odoo import api, fields, models

from odoo.tools.mail import html2plaintext

from odoo.addons.cyllo_ai.core.markdown import markdown_to_html
from odoo.addons.cyllo_ai.core.llm_client import LLMClient
from odoo.addons.cyllo_ai.models.cyllo_ai_discuss import (
    AI_SESSION_CHANNEL_TYPES, _is_ai_session_channel,
)

_logger = logging.getLogger(__name__)

AI_PARTNER_XMLID = 'cyllo_ai.partner_cyllo_ai'
AI_SESSION_PREFIX = 'discuss-'
# Arbitrary but stable namespace for pg_advisory_xact_lock: serialises the
# one-time history -> Discuss migration per user.
HISTORY_LOCK_NAMESPACE = 0x43594849  # "CYHI"


class ChatbotHistory(models.Model):
    _name = 'chatbot.history'
    _description = 'Chatbot Conversation History'

    user_id = fields.Many2one('res.users', required=True)
    session_id = fields.Char()
    # The Discuss chat backing this session.  AI sessions and Discuss AI chats
    # are the same object; older sessions get a channel when first listed.
    discuss_channel_id = fields.Many2one(
        'discuss.channel',
        string='Discuss Channel',
        index=True,
        ondelete='cascade',
        copy=False,
        help='Discuss conversation holding this AI session, when it exists.',
    )
    title = fields.Char()
    user_message = fields.Text()  # store as JSON string
    response_message = fields.Text()
    chart_config = fields.Text()
    # A host chart the user attached to their own turn (e.g. "explain this
    # chart" from a dashboard widget) — distinct from chart_config, which is
    # a chart the BOT generated in its reply.
    user_chart_config = fields.Text()
    interrupted = fields.Boolean(string='interrupted', default=False)
    # Agent trajectory for this answer: how long the tool phase ran, and which
    # tools it used. Persisted (not just held in the live view) because in
    # business software the provenance of a figure is auditable information —
    # "which engine produced this number?" must survive a page reload.
    thinking_ms = fields.Integer(
        default=0, help='Milliseconds spent working before the answer began.')
    thinking_steps = fields.Text(
        help='JSON list of the tools used, as [{"name","label","ok"}, ...].')
    prompt_tokens = fields.Integer(default=0)
    completion_tokens = fields.Integer(default=0)
    total_tokens = fields.Integer(default=0)
    create_date = fields.Datetime(readonly=True, default=fields.Datetime.now())
    company_ids = fields.Many2many('res.company', default=lambda self: self.env.company, index=True)

    # ------------------------------------------------------------------
    # Session <-> Discuss channel helpers
    # ------------------------------------------------------------------

    @api.model
    def _cyllo_ai_partner(self):
        """Return the Cyllo AI partner, or an empty recordset."""
        return self.env.ref(AI_PARTNER_XMLID, raise_if_not_found=False) or self.env['res.partner']

    def _cyllo_ai_user_title(self, channel, user=None):
        """Title the user sees for *channel* (their own member name wins)."""
        user = user or self.env.user
        channel = channel.sudo()
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == user.partner_id)[:1]
        custom_name = (member.custom_channel_name or '').strip()
        return custom_name or channel.name or ''

    def _cyllo_ai_is_ai_channel(self, channel, user=None):
        """Whether *channel* is the direct chat of *user* with Cyllo AI."""
        user = user or self.env.user
        partner = self._cyllo_ai_partner()
        if not channel or not partner or not _is_ai_session_channel(channel.sudo(), partner):
            return False
        partners = channel.sudo().channel_member_ids.partner_id
        return partner in partners and user.partner_id in partners

    def _cyllo_ai_session_id_for_channel(self, channel, user=None):
        """Stable session id for a channel.

        Sessions created in the AI screen keep their local id even after they
        gain a Discuss channel, so the browser and the agent state stay valid.
        Channels created from Discuss use ``discuss-<channel>-<user>``, which
        is also the agent-state key used by the Discuss bridge.
        """
        user = user or self.env.user
        if not channel:
            return False
        row = self.sudo().search(
            [('discuss_channel_id', '=', channel.id)],
            order='id asc',
            limit=1,
        )
        if row and row.session_id:
            return row.session_id
        return f'{AI_SESSION_PREFIX}{channel.id}-{user.id}'

    def _cyllo_ai_channel_for_session(self, session_id, user=None):
        """Discuss channel backing *session_id*, or an empty recordset."""
        user = user or self.env.user
        if not session_id:
            return self.env['discuss.channel']
        if session_id.startswith(AI_SESSION_PREFIX):
            try:
                _prefix, channel_id, _user_id = session_id.split('-', 2)
                channel_id = int(channel_id)
            except (TypeError, ValueError):
                channel_id = 0
            if channel_id:
                channel = self.env['discuss.channel'].sudo().browse(channel_id).exists()
                if channel and self._cyllo_ai_is_ai_channel(channel, user):
                    return channel
        row = self.sudo().search([
            ('session_id', '=', session_id),
            ('user_id', '=', user.id),
            ('discuss_channel_id', '!=', False),
        ], order='id asc', limit=1)
        return row.discuss_channel_id if row else self.env['discuss.channel']

    def _cyllo_ai_legacy_title(self, rows):
        """Title used when migrating pre-Discuss history rows."""
        title = next((row.title for row in rows if row.title), False)
        if title:
            return title
        for row in rows:
            text = self._extract_text(row.user_message).strip()
            if text:
                title = text[:60]
                if len(text) > 60:
                    title += '...'
                return title
        return 'New chat'

    def _cyllo_ai_post_to_channel(self, channel, text, author, user, as_markup=False):
        """Post one transcript message unless it is already the last one."""
        if not text or not channel:
            return
        # ``set_conversation`` can be retried by the client; do not duplicate
        # the same last message in the Discuss transcript in that case.
        for message in channel.sudo().message_ids[:5]:
            if message.author_id != author:
                continue
            if html2plaintext(message.body or '').strip() == text.strip():
                return
        body = markdown_to_html(text) if as_markup else text
        message = channel.with_user(user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            body=body,
            author_id=author.id,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            silent=True,
        )
        return message

    def _cyllo_ai_replay_rows_into_channel(self, channel, rows, user):
        """Copy an existing transcript into its new Discuss channel."""
        partner = self._cyllo_ai_partner()
        if not channel or not partner:
            return
        last_dt = False
        for row in rows.sorted(lambda r: (r.create_date or fields.Datetime.now(), r.id)):
            when = row.create_date or fields.Datetime.now()
            last_dt = when
            user_text = self._extract_text(row.user_message).strip()
            if user_text:
                message = self._cyllo_ai_post_to_channel(
                    channel, user_text, user.partner_id, user)
                if message:
                    message.sudo().write({'date': when})
            response = (row.response_message or '').strip()
            if response:
                message = self._cyllo_ai_post_to_channel(
                    channel, response, partner, user, as_markup=True)
                if message:
                    message.sudo().write({'date': when})
        member = channel.sudo().channel_member_ids.filtered(
            lambda m: m.partner_id == user.partner_id)[:1]
        if member and last_dt:
            member.write({
                'last_interest_dt': last_dt,
                'unpin_dt': False,
            })

    @api.model
    def _cyllo_ai_migrate_legacy_sessions(self, user=None):
        """Give every pre-Discuss session a channel, once.

        Called when the session list is read and when the AI Discuss chat is
        ensured, so either screen makes the old history visible in both.
        """
        user = user or self.env.user
        partner = self._cyllo_ai_partner()
        if (
            not partner
            or not user._is_internal()
            or not user.has_group('cyllo_ai.group_cyllo_ai_user')
        ):
            return
        self.env.cr.execute(
            'SELECT pg_advisory_xact_lock(%s, %s)',
            (HISTORY_LOCK_NAMESPACE, user.id),
        )
        rows = self.sudo().search([
            ('user_id', '=', user.id),
            ('session_id', '!=', False),
            ('session_id', '!=', ''),
            ('discuss_channel_id', '=', False),
        ])
        if not rows:
            return
        sessions = {}
        for row in rows:
            sessions.setdefault(row.session_id, self.browse())
            sessions[row.session_id] |= row
        for session_id, session_rows in sessions.items():
            title = self._cyllo_ai_legacy_title(session_rows)
            try:
                # One savepoint per session: a failure must not leave a
                # half-copied channel behind, and must not stop the others.
                with self.env.cr.savepoint():
                    channel = user._cyllo_ai_create_discuss_chat(
                        title=title,
                        set_as_current=False,
                    )
                    if not channel:
                        continue
                    session_rows.sudo().write(
                        {'discuss_channel_id': channel.id})
                    self._cyllo_ai_replay_rows_into_channel(
                        channel, session_rows, user)
            except Exception:
                _logger.exception(
                    '[cyllo_ai] could not migrate history session %s to Discuss',
                    session_id,
                )

    def _cyllo_ai_import_channel_messages(self, channel, user=None):
        """Build transcript rows from a channel that has none yet.

        This is what makes a session created from Discuss immediately readable
        from the AI screen: the Discuss turns are converted to the same shape
        the AI screen already understands.
        """
        user = user or self.env.user
        partner = self._cyllo_ai_partner()
        if not channel or not partner:
            return self.browse()
        existing = self.sudo().search(
            [('discuss_channel_id', '=', channel.id)])
        if existing:
            return existing
        title = self._cyllo_ai_user_title(channel, user) or 'Cyllo AI'
        turns = []
        current = None
        for message in channel.sudo().message_ids.sorted(
            lambda m: (m.date or m.create_date, m.id)
        ):
            if message.message_type != 'comment' or not message.body:
                continue
            text = html2plaintext(message.body).strip()
            if not text:
                continue
            when = message.date or message.create_date
            if message.author_id == partner:
                if current is None:
                    current = {
                        'user_message': False,
                        'response_message': '',
                        'date': when,
                    }
                    turns.append(current)
                current['response_message'] = (
                    f"{current['response_message']}\n\n{text}"
                    if current['response_message'] else text
                )
                current['date'] = when
            else:
                current = {
                    'user_message': text,
                    'response_message': '',
                    'date': when,
                }
                turns.append(current)
        if not turns:
            return self.browse()
        session_id = self._cyllo_ai_session_id_for_channel(channel, user)
        company_ids = [(6, 0, [self.env.company.id])]
        values = [{
            'user_id': user.id,
            'session_id': session_id,
            'title': title,
            'user_message': turn['user_message'] or False,
            'response_message': turn['response_message'] or False,
            'company_ids': company_ids,
            'create_date': turn['date'] or fields.Datetime.now(),
            'discuss_channel_id': channel.id,
        } for turn in turns]
        return self.sudo().create(values)

    def _cyllo_ai_prepare_session(self, session_id, user=None):
        """Make sure a channel-backed session has transcript rows."""
        user = user or self.env.user
        channel = self._cyllo_ai_channel_for_session(session_id, user)
        if channel and not self.sudo().search_count(
            [('discuss_channel_id', '=', channel.id)]
        ):
            self._cyllo_ai_import_channel_messages(channel, user)
        return channel

    def _cyllo_ai_sync_to_discuss(
        self, user_message, response_message, chart_config=None,
    ):
        """Mirror one AI-screen turn into the session's Discuss channel."""
        self.ensure_one()
        user = self.user_id
        if not user or not self.session_id:
            return
        if (
            not user._is_internal()
            or not user.has_group('cyllo_ai.group_cyllo_ai_user')
        ):
            return
        partner = self._cyllo_ai_partner()
        if not partner:
            return
        channel = self._cyllo_ai_channel_for_session(self.session_id, user)
        if not channel:
            title = (self.title or self._cyllo_ai_legacy_title(self)).strip()
            channel = user._cyllo_ai_create_discuss_chat(
                title=title or 'Cyllo AI',
                set_as_current=True,
            )
            if not channel:
                return
            sessions = self.search([
                ('session_id', '=', self.session_id),
                ('user_id', '=', user.id),
            ]).sudo()
            sessions.write({'discuss_channel_id': channel.id})
            previous = sessions - self
            if previous:
                # A legacy session can be continued from the AI screen before
                # the session list triggered its migration; replay the earlier
                # turns so Discuss gets the whole conversation, not just the
                # new one.
                self._cyllo_ai_replay_rows_into_channel(
                    channel, previous, user)
        if self.discuss_channel_id != channel:
            self.sudo().write({'discuss_channel_id': channel.id})

        # Keep an auto-generated title in sync.  A manual rename is stored on
        # the member row and must never be overwritten by a later turn.
        if self.title:
            member = channel.sudo().channel_member_ids.filtered(
                lambda m: m.partner_id == user.partner_id)[:1]
            current_title = (member.custom_channel_name or '').strip()
            if not current_title or current_title == channel.name:
                channel.with_user(user).channel_set_custom_name(self.title)

        user_text = self._extract_text(user_message).strip()
        if user_text:
            self._cyllo_ai_post_to_channel(
                channel, user_text, user.partner_id, user)
        answer_text = (response_message or '').strip()
        chart = chart_config
        if isinstance(chart, str):
            try:
                chart = json.loads(chart)
            except (TypeError, ValueError):
                chart = None
        if chart and not answer_text:
            answer_text = self.env._(
                'Chart generated — open Cyllo AI to view it.')
        if answer_text:
            self._cyllo_ai_post_to_channel(
                channel, answer_text, partner, user, as_markup=True)

    @api.model
    def _cyllo_ai_record_discuss_turn(
        self, channel, user, user_message, answer_text,
        chart_config=None, company_id=None, interrupted=False,
    ):
        """Persist a Discuss turn in the transcript read by the AI screen."""
        if not channel or not user:
            return self.browse()
        chart_text = False
        if chart_config:
            try:
                chart_text = json.dumps(chart_config)
            except (TypeError, ValueError):
                chart_text = False
        return self.sudo().create({
            'user_id': user.id,
            'session_id': self._cyllo_ai_session_id_for_channel(channel, user),
            'title': self._cyllo_ai_user_title(channel, user) or 'Cyllo AI',
            'user_message': user_message or False,
            'response_message': answer_text or False,
            'chart_config': chart_text,
            'interrupted': interrupted,
            'company_ids': [(6, 0, [company_id or self.env.company.id])],
            'create_date': fields.Datetime.now(),
            'discuss_channel_id': channel.id,
        })

    # ------------------------------------------------------------------
    # Transcript / title helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_text(raw):
        """Pull plain text out of a message that may be a JSON envelope."""
        if not raw:
            return ''
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data.get('content') or data.get('text') or raw
        except (json.JSONDecodeError, TypeError):
            pass
        return raw

    @staticmethod
    def _cyllo_ai_clean_title(text, limit=60):
        """One-line title fallback built from the user's own words."""
        title = ' '.join((text or '').split())
        if not title:
            return False
        if len(title) > limit:
            title = f'{title[:limit - 1].rstrip()}…'
        return title

    def generate_title(self, user_message, response_message):
        """Ask the LLM for a short title summarizing this exchange.

        Uses the assistant's response, not just the user's message, since a
        terse or incomplete question ("Hi") tells you nothing about what the
        chat ended up being about. Returns False on any failure so callers
        fall back to the plain truncation behavior in get_user_sessions.
        """
        question = self._extract_text(user_message).strip()
        answer = self._extract_text(response_message).strip()
        if not question and not answer:
            return False

        prompt = (
            "Summarize this chat exchange as a short title (3-6 words). "
            "Plain text only, no quotes, no trailing punctuation.\n\n"
            f"User: {question[:500]}\n"
            f"Assistant: {answer[:500]}"
        )
        try:
            title = LLMClient(self.env).complete(prompt, timeout=20)
        except Exception:
            _logger.warning('Title generation failed, falling back to truncation', exc_info=True)
            return False

        title = title.strip().strip('"\'').strip()
        return title[:60] or False

    @api.model
    def _cyllo_ai_legacy_sessions(self, company_ids):
        """Sessions that have no Discuss channel yet (pre-migration rows)."""
        user_id = self.env.user.id
        company_ids_sorted = sorted(company_ids)

        # SQL to find records with EXACT company match
        query = """
            WITH record_companies AS (
                SELECT
                    chatbot_history_id,
                    array_agg(res_company_id ORDER BY res_company_id) as company_array
                FROM {rel_table}
                GROUP BY chatbot_history_id
            ),
            session_last_activity AS (
                SELECT session_id, MAX(create_date) AS last_activity
                FROM chatbot_history
                WHERE session_id IS NOT NULL AND session_id != ''
                GROUP BY session_id
            )
            SELECT DISTINCT ON (ch.session_id)
                ch.session_id, ch.user_message, ch.title, ch.id, sla.last_activity
            FROM chatbot_history ch
            INNER JOIN record_companies rc ON rc.chatbot_history_id = ch.id
            INNER JOIN session_last_activity sla ON sla.session_id = ch.session_id
            WHERE ch.user_id = %s
              AND rc.company_array = %s
              AND ch.session_id IS NOT NULL
              AND ch.session_id != ''
              AND ch.discuss_channel_id IS NULL
            -- ch.id breaks the tie. Rows written in the same transaction share
            -- create_date to the microsecond, so DISTINCT ON had no deterministic
            -- winner and could return either row of a session.
            ORDER BY ch.session_id, ch.create_date ASC, ch.id ASC
        """.format(rel_table='chatbot_history_res_company_rel')

        self.env.cr.execute(query, (user_id, company_ids_sorted))
        results = self.env.cr.dictfetchall()

        sessions = []
        for row in results:
            # Parse message if JSON
            if row['title']:
                display_title = row['title']
            else:
                message = row['user_message'] or ''
                try:
                    msg_data = json.loads(message)
                    if isinstance(msg_data, dict):
                        message = msg_data.get('content', '') or msg_data.get('text', '') or message
                except (json.JSONDecodeError, TypeError) as e:
                    _logger.debug('Failed to parse message as JSON, using raw message: %s', str(e), exc_info=True)

                # Generate clean title
                display_title = message.strip()[:60] or 'New chat'
                if len(message) > 60:
                    display_title += '...'
                self.env.cr.execute(
                    "UPDATE chatbot_history SET title = %s WHERE id = %s",
                    (display_title, row['id'])
                )

            sessions.append({
                'session_id': row['session_id'],
                'title': display_title,
                'timestamp': row['last_activity'].isoformat() if row['last_activity'] else None,
                'id': row['id'],
                'discuss_channel_id': False,
            })

        return sessions

    @api.model
    def get_user_sessions(self, company_ids=None):
        """List AI sessions, whether they were started here or in Discuss."""
        user = self.env.user
        if not company_ids:
            company_ids = [self.env.company.id]

        sessions = []
        seen_session_ids = set()
        partner = self._cyllo_ai_partner()
        if partner:
            try:
                self._cyllo_ai_migrate_legacy_sessions(user)
            except Exception:
                _logger.exception(
                    '[cyllo_ai] could not migrate legacy sessions to Discuss')
            channels = self.env['discuss.channel'].sudo().search([
                ('channel_type', 'in', AI_SESSION_CHANNEL_TYPES),
                ('active', '=', True),
                ('channel_member_ids.partner_id', 'in', partner.ids),
            ], order='id desc')
            for channel in channels:
                member = channel.channel_member_ids.filtered(
                    lambda m: m.partner_id == user.partner_id)[:1]
                if not member or not member.is_pinned:
                    continue
                if not self._cyllo_ai_is_ai_channel(channel, user):
                    continue
                if not channel.message_ids.filtered(
                    lambda message: message.message_type == 'comment'
                    and message.author_id
                    and message.author_id != partner
                ):
                    # A session without a human turn (for example an old
                    # welcome-only chat) is not a conversation.
                    continue
                session_id = self._cyllo_ai_session_id_for_channel(channel, user)
                if session_id in seen_session_ids:
                    continue
                seen_session_ids.add(session_id)
                when = channel.cyllo_last_message_dt or channel.create_date
                sessions.append({
                    'session_id': session_id,
                    'title': self._cyllo_ai_user_title(channel, user),
                    'timestamp': when.isoformat() if when else None,
                    'id': channel.id,
                    'discuss_channel_id': channel.id,
                })

        # Fallback for histories that could not be migrated (e.g. the AI
        # partner is missing while the module is being configured).
        for row in self._cyllo_ai_legacy_sessions(company_ids):
            if row['session_id'] in seen_session_ids:
                continue
            seen_session_ids.add(row['session_id'])
            sessions.append(row)

        # Sort by most recent first
        sessions.sort(key=lambda x: x['timestamp'] or '', reverse=True)
        return sessions

    @api.model
    def get_session_title(self, session_id):
        """Title of a session, for the header of a chat restored on mount."""
        if not session_id:
            return False
        channel = self._cyllo_ai_channel_for_session(session_id)
        if channel:
            return self._cyllo_ai_user_title(channel)
        record = self.search([
            ('session_id', '=', session_id),
            ('user_id', '=', self.env.user.id),
            ('title', '!=', False),
        ], limit=1)
        return record.title if record else False

    @api.model
    def rename_session(self, session_id, new_title):
        """Rename the transcript and the Discuss session it belongs to."""
        if not session_id or not new_title:
            return False
        user = self.env.user
        records = self.search([
            ('session_id', '=', session_id),
            ('user_id', '=', user.id),
        ])
        records.write({'title': new_title})
        channel = self._cyllo_ai_channel_for_session(session_id, user)
        member = channel.sudo().channel_member_ids.filtered(
            lambda m: m.partner_id == user.partner_id)[:1] if channel else False
        if member:
            channel.with_user(user).channel_set_custom_name(new_title)
        return bool(records or member)

    @api.model
    def delete_session(self, session_id, companyIds=None):
        """Delete a session from both the AI screen and Discuss."""
        if not session_id:
            return False
        user = self.env.user
        records = self.search([
            ('session_id', '=', session_id),
            ('user_id', '=', user.id),
        ])
        channel = self._cyllo_ai_channel_for_session(session_id, user)
        deleted = False
        if channel:
            member = channel.sudo().channel_member_ids.filtered(
                lambda m: m.partner_id == user.partner_id)
            if member:
                # The channel is personal (one user + the assistant), and the
                # transcript rows cascade with it.
                channel.sudo().unlink()
                deleted = True
        if records.exists():
            records.sudo().unlink()
            deleted = True
        return deleted
