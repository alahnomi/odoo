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
"""Cyllo AI inside Discuss.

Each internal user gets direct conversations with a dedicated ``Cyllo AI``
partner (created in ``data/cyllo_ai_discuss_data.xml``).  The partner is not a
user and has no mailbox; it is only an author/member of those conversations.

One conversation is one *session*: starting a new chat creates a new
``discuss.channel``, while the previous ones stay pinned in the Discuss
sidebar with their messages, which is the session history.  The first human
message names the session.

When the human posts a comment in one of those conversations, the message is
handed to the regular :mod:`chatbot.agent` after the request transaction
commits.  The agent runs in its own cursor so the user's ``message_post``
never waits for the LLM, and the answer is posted back from the AI partner.
The working state (including pending write confirmations) is kept in
``chatbot.session`` under a session id derived from the channel, so each
channel keeps its own agent context and "yes" / "no" / "change that" work the
same way as in the chat widget.
"""
import logging
import threading
from datetime import timedelta

from markupsafe import Markup

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.modules.registry import Registry
from odoo.tools.mail import html2plaintext
from odoo.tools.misc import format_datetime

from odoo.addons.cyllo_ai.core.markdown import markdown_to_html
from odoo.addons.cyllo_ai.core.session import SessionStore

_logger = logging.getLogger(__name__)

AI_PARTNER_XMLID = 'cyllo_ai.partner_cyllo_ai'
AI_SESSION_CHANNEL_TYPES = ('chat', 'group')
AI_SESSION_CHANNEL_TYPE = 'group'


def _is_ai_session_channel(channel, partner):
    """Whether *channel* is an AI session: the chat (or two-member group)
    of one user with the Cyllo AI partner."""
    members = channel.channel_member_ids.partner_id
    return bool(
        partner
        and channel.channel_type in AI_SESSION_CHANNEL_TYPES
        and partner in members
        and (channel.channel_type == 'chat' or len(channel.channel_member_ids) == 2)
    )
AI_SESSION_PREFIX = 'discuss-'
AI_SESSION_TITLE_PREFIX = 'Cyllo AI'
# Arbitrary but stable namespace for pg_advisory_xact_lock.  Serialising turns
# per channel keeps two quick messages from racing on the same session state,
# even when they are handled by different Odoo workers.
AI_LOCK_NAMESPACE = 0x43594C4C  # "CYLL"


def _get_ai_partner(env):
    """Return the Cyllo AI partner, or an empty recordset if unavailable."""
    return env.ref(AI_PARTNER_XMLID, raise_if_not_found=False) or env['res.partner']


def _session_title(env, when=None):
    """Default name of a new Discuss session, unique enough to tell apart."""
    date = format_datetime(
        env,
        when or fields.Datetime.now(),
        tz=env.user.tz or False,
        lang_code=env.user.lang,
        dt_format='short',
    )
    return f'{AI_SESSION_TITLE_PREFIX} — {date}'


def _post_ai_message(channel, partner, body):
    """Post *body* in *channel* as the AI partner.

    ``body`` may be a Markup instance (already safe HTML) or plain text /
    Markdown, in which case it is rendered by :func:`markdown_to_html`.
    """
    if not isinstance(body, Markup):
        body = markdown_to_html(body)
    channel.sudo().message_post(
        author_id=partner.id,
        body=body,
        message_type='comment',
        subtype_xmlid='mail.mt_comment',
        silent=True,
    )


def _answer_text(result):
    """Raw answer text of a ``chatbot.agent.process_query`` result."""
    message = result.get('last_message') or ''
    if not isinstance(message, str):
        message = str(message)
    response = result.get('response')
    if response and response != 'none':
        if not message:
            message = response
        elif response not in message:
            message = f'{message}\n\n{response}'
    if not message.strip():
        message = _('I could not produce an answer. Please try rephrasing your question.')
    return message


def _answer_body(result):
    """Build the HTML body for a ``chatbot.agent.process_query`` result."""
    message = _answer_text(result)
    if result.get('chart_config'):
        message += (
            '\n\n_Charts are not displayed in Discuss yet. '
            'Open the Cyllo AI chat to view them._'
        )
    return markdown_to_html(message)


def _generate_discuss_title(env, channel, user, question, answer, auto_title):
    """Upgrade the provisional first-message title to an LLM summary.

    This is the same title generation the AI screen uses when it saves the
    first turn, so a session has one title in both Discuss and Cyllo AI.
    ``auto_title`` is the provisional title applied when the first message was
    posted; if the user renamed the session meanwhile, their title is kept.
    """
    history = env['chatbot.history'].sudo()
    title = history.generate_title(question, answer)
    if not title:
        return False
    member = channel.sudo().channel_member_ids.filtered(
        lambda m: m.partner_id == user.partner_id)[:1]
    current = (member.custom_channel_name or '').strip()
    if current and current not in (auto_title, channel.name):
        return False
    channel.with_user(user).channel_set_custom_name(title)
    session_id = history._cyllo_ai_session_id_for_channel(channel, user)
    history.search([
        ('session_id', '=', session_id),
        ('user_id', '=', user.id),
    ]).write({'title': title})
    return True


def _process_discuss_answer(
    env, channel_id, text, session_id, company_id, auto_title=None,
):
    """Run one agent turn and post the answer (called from the worker thread)."""
    # Blocking transaction-level lock: a second message posted before the
    # first answer completes waits here instead of corrupting the session.
    env.cr.execute(
        'SELECT pg_advisory_xact_lock(%s, %s)',
        (AI_LOCK_NAMESPACE, channel_id),
    )
    channel = env['discuss.channel'].browse(channel_id)
    partner = _get_ai_partner(env)
    if not channel.exists() or not partner:
        return
    config = env['cyllo.ai.config'].sudo()._get()
    if not config.is_configured:
        notice = _(
            '**Cyllo AI is not configured.**\n\n'
            'An administrator can set up an LLM provider in '
            '**Cyllo AI → Configuration**.'
        )
        _post_ai_message(channel, partner, notice)
        try:
            env['chatbot.history'].sudo()._cyllo_ai_record_discuss_turn(
                channel,
                env.user,
                text,
                notice,
                company_id=company_id,
            )
        except Exception:
            _logger.exception(
                '[cyllo_ai] could not record the unconfigured Discuss turn')
        return
    # A pending write turns the next message into a confirmation / revision.
    interrupted = bool(SessionStore(env).load(session_id).pending)
    try:
        result = env['chatbot.agent'].process_query(
            text,
            session_id,
            company_ids=[company_id] if company_id else None,
            interrupted=interrupted,
            ui_context={},
        )
    except Exception:
        _logger.exception(
            '[cyllo_ai] Discuss turn failed channel=%s session=%s',
            channel_id, session_id,
        )
        result = {
            'last_message': _('Sorry, I could not process that message. '
                              'Please try again in a moment.'),
            'response': 'none',
        }
    answer_text = _answer_text(result)
    _post_ai_message(channel, partner, _answer_body(result))
    try:
        # The AI screen reads the same session: keep its transcript in sync
        # with what was just answered in Discuss.
        env['chatbot.history'].sudo()._cyllo_ai_record_discuss_turn(
            channel,
            env.user,
            text,
            answer_text,
            chart_config=result.get('chart_config'),
            company_id=company_id,
            interrupted=interrupted,
        )
    except Exception:
        _logger.exception(
            '[cyllo_ai] could not record the Discuss turn in the AI history')
    if auto_title:
        try:
            _generate_discuss_title(
                env, channel, env.user, text, answer_text, auto_title)
        except Exception:
            # Naming is cosmetic: the answer is already posted.
            _logger.exception(
                '[cyllo_ai] could not generate the Discuss session title')


def _run_discuss_answer(
    dbname, channel_id, uid, text, session_id, company_id, auto_title=None,
):
    """Thread entry point: own registry/cursor, then one agent turn."""
    registry = Registry(dbname)
    with registry.cursor() as cr:
        # Run as the user that wrote the message, not as the superuser:
        # access rights and record rules must apply to them.
        env = api.Environment(cr, uid, {})
        try:
            _process_discuss_answer(
                env, channel_id, text, session_id, company_id, auto_title)
            cr.commit()
        except Exception:
            _logger.exception(
                '[cyllo_ai] Discuss worker crashed channel=%s', channel_id,
            )
            cr.rollback()


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _store_init_global_fields(self, res):
        super()._store_init_global_fields(res)
        partner = _get_ai_partner(self.env)
        if partner:
            res.one('cyllo_ai_partner', '_store_partner_fields', value=partner.sudo())

    cyllo_ai_discuss_channel_id = fields.Many2one(
        'discuss.channel',
        string='Cyllo AI Discuss Chat',
        copy=False,
        ondelete='set null',
        help='Most recent Cyllo AI session of this user in Discuss.',
    )

    def _on_webclient_bootstrap(self):
        result = super()._on_webclient_bootstrap()
        # Do not create an AI session here: a session only starts when the
        # user sends the first message. Existing sessions are still migrated
        # below so old history stays visible in the Discuss AI tab.
        try:
            # Sessions created before the Discuss bridge only exist as
            # chatbot.history rows. Migrating them on bootstrap makes them
            # visible in the Discuss AI tab even for users who never open the
            # AI screen.
            self.env['chatbot.history']._cyllo_ai_migrate_legacy_sessions(self)
        except Exception:
            _logger.exception('[cyllo_ai] could not migrate AI sessions to Discuss')
        try:
            # Older builds created an empty session (with only the assistant
            # welcome) on every bootstrap. Those conversations have no user
            # content: unpin them so the history only lists real chats.
            self._cyllo_ai_unpin_empty_sessions()
        except Exception:
            _logger.exception('[cyllo_ai] could not hide the empty AI sessions')
        return result

    def _cyllo_ai_unpin_empty_sessions(self):
        """Unpin AI chats that never received a human message."""
        partner = _get_ai_partner(self.env)
        if not partner:
            return
        channels = self.env['discuss.channel'].sudo().search([
            ('channel_type', 'in', AI_SESSION_CHANNEL_TYPES),
            ('channel_member_ids.partner_id', 'in', partner.ids),
            ('channel_member_ids.partner_id', 'in', self.partner_id.ids),
        ])
        if not channels:
            return
        self.env.cr.execute(
            """
            SELECT DISTINCT res_id
              FROM mail_message
             WHERE model = 'discuss.channel'
               AND res_id IN %s
               AND message_type = 'comment'
               AND author_id != %s
            """,
            [tuple(channels.ids), partner.id],
        )
        channels_with_user_messages = {row[0] for row in self.env.cr.fetchall()}
        empty_channels = channels.filtered(
            lambda channel: channel.id not in channels_with_user_messages)
        members = empty_channels.channel_member_ids.filtered(
            lambda member: member.partner_id == self.partner_id
            and member.is_pinned
        )
        if members:
            members.write({'unpin_dt': fields.Datetime.now()})

    def _cyllo_ai_session_domain(self, partner):
        """Domain matching the chats between this user and the AI partner."""
        self.ensure_one()
        return [
            ('channel_type', 'in', AI_SESSION_CHANNEL_TYPES),
            ('channel_member_ids.partner_id', 'in', partner.ids),
            ('channel_member_ids.partner_id', 'in', self.partner_id.ids),
        ]

    def _cyllo_ai_create_discuss_chat(
        self, title=None, set_as_current=True,
    ):
        """Create a new Discuss chat, i.e. a fresh chatbot session.

        No message is posted here: the conversation starts with the user's
        first turn, so an unused chat never shows up in the session history.
        ``set_as_current`` is disabled when the channel is only being restored
        in the background (the user's current chat must not move).
        """
        self.ensure_one()
        partner = _get_ai_partner(self.env)
        if not partner:
            return self.env['discuss.channel']
        now = fields.Datetime.now()
        title = title or _session_title(self.env, now)
        channel = self.env['discuss.channel'].with_user(self).create({
            'channel_type': AI_SESSION_CHANNEL_TYPE,
            'name': title,
            'last_interest_dt': now - timedelta(seconds=1),
            'channel_member_ids': [
                Command.create({
                    'partner_id': self.partner_id.id,
                    'last_interest_dt': now - timedelta(seconds=1),
                    'unpin_dt': False,
                }),
                Command.create({
                    'partner_id': partner.id,
                    'last_interest_dt': now - timedelta(seconds=1),
                    # The assistant has no mailbox: never pin the chat for it.
                    'unpin_dt': now,
                }),
            ],
        })
        # The visible name of a chat lives on the user's own member row, so
        # each participant may name its own sessions.
        channel.with_user(self).channel_set_custom_name(title)
        if set_as_current:
            self.sudo().write({'cyllo_ai_discuss_channel_id': channel.id})
        return channel

    def _cyllo_ai_ensure_discuss_chat(self):
        """Return the user's current AI session, creating one if needed."""
        self.ensure_one()
        empty = self.env['discuss.channel']
        if not self._is_internal() or not self.has_group('cyllo_ai.group_cyllo_ai_user'):
            return empty
        config = self.env['cyllo.ai.config'].sudo()._get()
        if not config.is_configured:
            return empty
        partner = _get_ai_partner(self.env)
        if not partner:
            return empty

        channel = self.sudo().cyllo_ai_discuss_channel_id
        if channel.exists():
            channel_partners = channel.channel_member_ids.partner_id
            if partner in channel_partners and self.partner_id in channel_partners:
                return channel

        # Adopt the most recent existing session (including the single chat
        # created by older versions of this bridge) before starting a new one.
        channel = self.env['discuss.channel'].search(
            self._cyllo_ai_session_domain(partner),
            order='id desc',
            limit=1,
        )
        if channel:
            self.sudo().write({'cyllo_ai_discuss_channel_id': channel.id})
            return channel

        return self._cyllo_ai_create_discuss_chat()

    def cyllo_ai_discuss_start_chat(self, message):
        """Start a session with the user's first message.

        The channel is only created now, so opening the "Chat" action without
        writing anything does not add an empty conversation to the history.
        """
        self.ensure_one()
        if not self._is_internal() or not self.has_group('cyllo_ai.group_cyllo_ai_user'):
            raise UserError(_('You do not have access to Cyllo AI.'))
        config = self.env['cyllo.ai.config'].sudo()._get()
        if not config.is_configured:
            raise UserError(_(
                'Cyllo AI is not ready yet.\n\n'
                'An administrator can set up an LLM provider in '
                'Cyllo AI → Configuration.'
            ))
        text = (message or '').strip()
        if not text:
            raise UserError(_(
                'Type your first message to start the conversation.'))
        channel = self._cyllo_ai_create_discuss_chat()
        if not channel:
            raise UserError(_('Cyllo AI is not ready yet.'))
        channel.with_user(self).message_post(
            body=text,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        return {'id': channel.id, 'name': channel.display_name}

    def action_open_cyllo_ai_discuss(self):
        """Server-action helper: open the AI conversation in Discuss."""
        self.ensure_one()
        channel = self._cyllo_ai_ensure_discuss_chat()
        if not channel:
            raise UserError(_(
                'Cyllo AI is not ready yet.\n\n'
                'An administrator can set up an LLM provider in '
                'Cyllo AI → Configuration.'
            ))
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'name': _('Discuss'),
            'context': {'active_id': channel.id},
        }




class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    cyllo_ai_session = fields.Boolean(
        string='Cyllo AI Session',
        compute='_compute_cyllo_ai_session',
        help='True for the direct chats between a user and the Cyllo AI partner.',
    )

    @api.depends('channel_type', 'channel_member_ids.partner_id')
    def _compute_cyllo_ai_session(self):
        partner = _get_ai_partner(self.env)
        for channel in self:
            channel.cyllo_ai_session = _is_ai_session_channel(channel, partner)

    def _store_channel_fields(self, res):
        super()._store_channel_fields(res)
        # Let the Discuss client show the "New chat" action only in AI chats.
        res.attr('cyllo_ai_session')
        if res.is_for_current_user():
            # Session title of the current user (see channel_set_custom_name).
            res.one(
                'self_member_id',
                lambda member_res: member_res.attr('custom_channel_name'),
                only_data=True,
                predicate=lambda channel: channel.cyllo_ai_session,
            )

    def _store_thread_fields(self, res, *, request_list, **kwargs):
        # `mail.thread` fetches only send the requested fields, so make sure
        # the flag reaches the client when a session is opened directly.
        super()._store_thread_fields(res, request_list=request_list, **kwargs)
        res.attr('cyllo_ai_session')

    def channel_set_custom_name(self, name):
        """Per-user name of a chat (the user's own member row). Cyllo AI keeps one
        chat per session and titles each session for its user, so the field
        and this method are kept here. The write is pushed to the user's
        clients by the member's bus sync (see ``_sync_field_names``)."""
        self.ensure_one()
        self.self_member_id.custom_channel_name = name

    def _cyllo_ai_title_session(self, text, message, partner, user):
        """Name the session after its first human message.

        The name is stored on the user's own member row: chats keep the same
        channel name for every participant, while each user sees the session
        list with titles that describe their own conversation.

        Returns the automatic title that was applied, or ``False`` when the
        session already has a user-chosen title or is not on its first turn.
        """
        self.ensure_one()
        if any(
            other.message_type == 'comment'
            and other.author_id
            and other.author_id != partner
            for other in self.message_ids
            if other.id != message.id
        ):
            return False
        history_model = self.env['chatbot.history']
        title = history_model._cyllo_ai_clean_title(text)
        if not title:
            return False
        member = self.channel_member_ids.filtered(
            lambda m: m.partner_id == user.partner_id
        )[:1]
        current = (member.custom_channel_name or '').strip()
        if current and current != self.name:
            # The user renamed the session: keep their title.
            return False
        self.with_user(user).channel_set_custom_name(title)
        return title

    def _message_post_after_hook(self, message):
        result = super()._message_post_after_hook(message)
        try:
            self._cyllo_ai_maybe_answer(message, {})
        except Exception:
            # A failure in the AI bridge must never roll back the user's
            # message or another channel's notification flow.
            _logger.exception('[cyllo_ai] could not schedule the Discuss answer')
        return result

    def _cyllo_ai_maybe_answer(self, message, msg_vals):
        """Schedule an AI answer when a human posts in the AI direct chat."""
        self.ensure_one()
        if self.channel_type not in AI_SESSION_CHANNEL_TYPES:
            return
        if self.env.context.get('cyllo_ai_discuss_no_answer'):
            # A message mirrored from the AI screen transcript: it was already
            # answered there, so answering it again here would duplicate it.
            return
        if message.message_type != 'comment':
            return
        partner = _get_ai_partner(self.env)
        if not partner:
            return
        author_id = msg_vals.get('author_id') or message.author_id.id
        if not author_id or author_id == partner.id:
            return
        author = self.env['res.partner'].browse(author_id)
        user = author.user_ids.filtered(lambda u: u._is_internal())[:1]
        if not user:
            return
        if partner not in self.sudo().channel_member_ids.partner_id:
            return

        text = html2plaintext(message.body or '').strip()
        if not text:
            if message.attachment_ids:
                _post_ai_message(
                    self, partner,
                    _("I can't read attachments in Discuss yet. "
                      'Please type your question as text.'),
                )
            return

        auto_title = False
        try:
            auto_title = self._cyllo_ai_title_session(text, message, partner, user)
        except Exception:
            # Naming is cosmetic: never lose the answer because of it.
            _logger.exception('[cyllo_ai] could not title the Discuss session')

        session_id = f'{AI_SESSION_PREFIX}{self.id}-{user.id}'
        company_id = self.env.company.id
        if self.env.context.get('cyllo_ai_discuss_sync'):
            _process_discuss_answer(
                self.env, self.id, text, session_id, company_id,
                auto_title=auto_title,
            )
            return

        dbname = self.env.cr.dbname
        channel_id = self.id
        uid = user.id

        def _launch_thread():
            threading.Thread(
                target=_run_discuss_answer,
                args=(dbname, channel_id, uid, text, session_id, company_id,
                      auto_title),
                name=f'cyllo-ai-discuss-{channel_id}',
                daemon=True,
            ).start()

        # Only start once the user's message is actually visible to other
        # cursors; a rollback must not produce a phantom AI answer.
        self.env.cr.postcommit.add(_launch_thread)


class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    custom_channel_name = fields.Char('Custom channel name')

    def _sync_field_names(self, res):
        super()._sync_field_names(res)
        # Private to the member: synced on the member's own bus target only.
        res[None].attr('custom_channel_name')
