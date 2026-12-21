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
"""Tests for the Discuss bridge."""
import base64
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.exceptions import UserError

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.cyllo_ai.core.markdown import markdown_to_html
from odoo.addons.cyllo_ai.models import cyllo_ai_discuss


@tagged('post_install', '-at_install')
class TestCylloAiDiscuss(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['cyllo.ai.config'].search([]).write({'is_active': False})
        cls.config = cls.env['cyllo.ai.config'].create({
            'name': 'Discuss Test Configuration',
            'provider': 'OpenRouter',
            'api_key': 'test-key',
            'openrouter_model': 'test/model',
            'is_active': True,
        })
        cls.user = new_test_user(
            cls.env,
            login='cyllo_ai_discuss_user',
            groups='base.group_user,cyllo_ai.group_cyllo_ai_user',
        )
        cls.partner = cls.user.partner_id
        cls.ai_partner = cls.env.ref(cyllo_ai_discuss.AI_PARTNER_XMLID)

    def setUp(self):
        super().setUp()
        # Title generation calls the LLM; tests must stay offline. Individual
        # tests can override the return value to exercise the rename.
        patcher = patch.object(
            type(self.env['chatbot.history']),
            'generate_title',
            return_value=False,
        )
        self.generate_title_mock = patcher.start()
        self.addCleanup(patcher.stop)

    def test_ai_partner_identity(self):
        image = self.ai_partner.image_1920.content
        self.assertIn(b'<svg', image[:600], 'the bundled owl SVG should be used')
        store_data = Store().add_global_values(
            self.user._store_init_global_fields).as_dict()
        self.assertEqual(store_data['Store']['cyllo_ai_partner'], self.ai_partner.id)

    def test_ensure_creates_pinned_chat_without_messages(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        self.assertTrue(channel, 'the AI conversation should be created')
        self.assertEqual(channel.channel_type, 'group')
        self.assertTrue(channel.cyllo_ai_session)
        self.assertIn(self.ai_partner, channel.channel_member_ids.partner_id)
        self.assertIn(self.partner, channel.channel_member_ids.partner_id)
        self.assertEqual(self.user.cyllo_ai_discuss_channel_id, channel)
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertTrue(member.is_pinned)
        self.assertFalse(
            channel.message_ids,
            'a new session stays empty until the user sends the first message',
        )

    def test_ensure_is_idempotent(self):
        first = self.user._cyllo_ai_ensure_discuss_chat()
        second = self.user._cyllo_ai_ensure_discuss_chat()
        self.assertEqual(first, second)

    def test_bootstrap_does_not_create_a_session(self):
        self.user._on_webclient_bootstrap()
        self.assertFalse(self.user.cyllo_ai_discuss_channel_id)

    def test_empty_sessions_are_hidden_from_history(self):
        empty = self.user._cyllo_ai_create_discuss_chat(title='Empty')
        self.user._cyllo_ai_unpin_empty_sessions()
        member = empty.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertFalse(member.is_pinned)
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        self.assertNotIn(
            f'discuss-{empty.id}-{self.user.id}',
            [session['session_id'] for session in sessions],
        )

    def test_sessions_with_a_user_message_stay_in_history(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='Real chat')
        channel.with_user(self.user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            body='A real question',
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        self.user._cyllo_ai_unpin_empty_sessions()
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertTrue(member.is_pinned)
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        self.assertIn(
            f'discuss-{channel.id}-{self.user.id}',
            [session['session_id'] for session in sessions],
        )

    def test_ensure_adopts_the_latest_existing_session(self):
        """Users upgrading from the single-chat version keep their history."""
        self.user._cyllo_ai_create_discuss_chat(title='First session')
        latest = self.user._cyllo_ai_create_discuss_chat(title='Second session')
        self.user.sudo().write({'cyllo_ai_discuss_channel_id': False})
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        self.assertEqual(channel, latest)
        self.assertEqual(self.user.cyllo_ai_discuss_channel_id, latest)
        self.assertEqual(latest.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner,
        ).custom_channel_name, 'Second session')

    def test_start_chat_creates_the_session_on_the_first_message(self):
        first = self.user._cyllo_ai_ensure_discuss_chat()
        with patch.object(
            type(self.env['chatbot.agent']),
            'process_query',
            return_value={'response': 'none', 'last_message': 'Three.'},
        ):
            result = self.user.with_context(
                cyllo_ai_discuss_sync=True,
            ).cyllo_ai_discuss_start_chat('How many sale orders?')
        second = self.env['discuss.channel'].browse(result['id'])
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists(), 'previous sessions stay as history')
        self.assertTrue(second.cyllo_ai_session)
        self.assertEqual(second.channel_type, 'group')
        self.assertIn(self.ai_partner, second.channel_member_ids.partner_id)
        self.assertIn(self.partner, second.channel_member_ids.partner_id)
        self.assertEqual(self.user.cyllo_ai_discuss_channel_id, second)
        member = second.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertTrue(member.is_pinned)
        self.assertEqual(member.custom_channel_name, 'How many sale orders?')
        self.assertNotIn(
            'your ERP assistant',
            ' '.join(second.message_ids.mapped('body')),
            'the assistant must not post a welcome message',
        )
        user_messages = second.message_ids.filtered(
            lambda m: m.author_id == self.partner)
        self.assertEqual(len(user_messages), 1)
        self.assertIn('How many sale orders?', user_messages.body)
        # The ensure helper keeps returning the current session.
        self.assertEqual(self.user._cyllo_ai_ensure_discuss_chat(), second)

    def test_start_chat_requires_a_first_message(self):
        with self.assertRaises(UserError):
            self.user.cyllo_ai_discuss_start_chat('   ')
        self.assertFalse(
            self.env['discuss.channel'].search([
                ('channel_type', 'in', ('chat', 'group')),
                ('channel_member_ids.partner_id', 'in', self.ai_partner.ids),
                ('channel_member_ids.partner_id', 'in', self.partner.ids),
            ]),
            'an empty message must not create a session',
        )

    def test_human_message_triggers_agent_reply(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        result = {
            'response': 'none',
            'last_message': 'You have **3** sale orders.',
            'chart_config': None,
        }
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query', return_value=result,
        ) as process_query:
            channel.with_user(self.user).with_context(
                cyllo_ai_discuss_sync=True,
            ).message_post(
                body='How many sale orders?',
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        process_query.assert_called_once()
        replies = channel.message_ids.filtered(
            lambda m: m.author_id == self.ai_partner)
        self.assertTrue(replies, 'the AI partner should answer')
        # message_ids is ordered newest first: the answer is the latest one.
        answer = max(replies, key=lambda message: message.id)
        self.assertIn('<strong>3</strong>', answer.body)
        # The first human message names the session in the Discuss sidebar.
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertEqual(member.custom_channel_name, 'How many sale orders?')

    def test_discuss_first_turn_gets_a_generated_title(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        self.generate_title_mock.return_value = 'Sales Order Overview'
        result = {
            'response': 'none',
            'last_message': 'You have **3** sale orders.',
            'chart_config': None,
        }
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query', return_value=result,
        ):
            channel.with_user(self.user).with_context(
                cyllo_ai_discuss_sync=True,
            ).message_post(
                body='How many sale orders?',
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertEqual(member.custom_channel_name, 'Sales Order Overview')
        rows = self.env['chatbot.history'].search([
            ('session_id', '=', f'discuss-{channel.id}-{self.user.id}'),
            ('user_id', '=', self.user.id),
        ])
        self.assertTrue(rows)
        self.assertEqual(set(rows.mapped('title')), {'Sales Order Overview'})
        self.generate_title_mock.assert_called_once()

    def test_manual_discuss_title_is_not_replaced_by_the_generated_one(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        channel.with_user(self.user).channel_set_custom_name('My reports')
        result = {
            'response': 'none',
            'last_message': 'Here you go.',
            'chart_config': None,
        }
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query', return_value=result,
        ):
            channel.with_user(self.user).with_context(
                cyllo_ai_discuss_sync=True,
            ).message_post(
                body='Show me the numbers.',
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertEqual(member.custom_channel_name, 'My reports')
        self.generate_title_mock.assert_not_called()

    def test_manual_session_title_is_kept(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        channel.with_user(self.user).channel_set_custom_name('My reports')
        result = {
            'response': 'none',
            'last_message': 'Here you go.',
            'chart_config': None,
        }
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query', return_value=result,
        ):
            channel.with_user(self.user).with_context(
                cyllo_ai_discuss_sync=True,
            ).message_post(
                body='Show me the numbers.',
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertEqual(member.custom_channel_name, 'My reports')

    def test_ai_message_does_not_loop(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        before = channel.message_ids.filtered(
            lambda m: m.author_id == self.ai_partner)
        channel.sudo().message_post(
            author_id=self.ai_partner.id,
            body='A message posted by the AI itself.',
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        after = channel.message_ids.filtered(
            lambda m: m.author_id == self.ai_partner)
        self.assertEqual(len(after), len(before) + 1)

    def test_open_discuss_action(self):
        action = self.user.action_open_cyllo_ai_discuss()
        self.assertEqual(action['tag'], 'mail.action_discuss')
        self.assertEqual(
            action['context']['active_id'],
            self.user.cyllo_ai_discuss_channel_id.id,
        )

    def test_open_discuss_action_requires_configuration(self):
        self.config.is_active = False
        with self.assertRaises(UserError):
            self.user.action_open_cyllo_ai_discuss()

    def test_start_chat_requires_configuration(self):
        self.config.is_active = False
        with self.assertRaises(UserError):
            self.user.cyllo_ai_discuss_start_chat('Hello')

    def test_session_flag_is_sent_to_the_client(self):
        """The Discuss header relies on this flag to show "New Chat"."""
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        store = Store()
        store.add(channel, '_store_channel_fields')
        channel_data = store.as_dict()['discuss.channel'][0]
        self.assertTrue(channel_data['cyllo_ai_session'])

        # Opening a session only requests a few thread fields, so the flag
        # must be added even when it was not part of the request list.
        thread_store = Store()
        thread_store.add(channel, '_store_thread_fields', as_thread=True,
                         fields_params={'request_list': []})
        thread_data = thread_store.as_dict()['mail.thread'][0]
        self.assertTrue(thread_data['cyllo_ai_session'])

        # A regular chat must not be flagged as an AI session.
        partner = self.env['res.partner'].create({'name': 'Regular Chat Partner'})
        chat = self.env['discuss.channel'].with_user(
            self.user
        )._get_or_create_chat([partner.id])
        self.assertFalse(chat.cyllo_ai_session)
        other_store = Store()
        other_store.add(chat, '_store_channel_fields')
        other_data = other_store.as_dict()['discuss.channel'][0]
        self.assertFalse(other_data['cyllo_ai_session'])

    def test_markdown_tables_and_escaping(self):
        html = str(markdown_to_html(
            '| A | B |\n|---|---:|\n| 1 | <script>x</script> |'))
        self.assertIn('<table', html)
        self.assertIn('<th>A</th>', html)
        self.assertIn('&lt;script&gt;x&lt;/script&gt;', html)
        self.assertNotIn('<script>', html)

    def test_markdown_matches_chat_screen_markup(self):
        """The Discuss answer uses the chat screen's table wrapper and CTAs."""
        html = str(markdown_to_html(
            '| Account | Balance |\n|---|---:|\n| **Expenses** | 42 |\n\n'
            'Install [[install:Cyllo Analytics|cyllo_analytics]] and mention '
            '@[Expenses → account.account].'))
        self.assertIn('<div class="cy_ai_table_scroll"><table>', html)
        self.assertIn('<strong>Expenses</strong>', html)
        self.assertIn('class="btn btn-primary btn-sm cy_ai_install_btn"', html)
        self.assertIn('value="cyllo_analytics"', html)
        self.assertIn('cy_ai_inline_mention_pill', html)
        self.assertIn('cy_ai_chip_sep', html)
        # Inline code must keep its literal markers untouched.
        self.assertIn(
            '<code>[[install:Code|code]]</code>',
            str(markdown_to_html('`[[install:Code|code]]`')),
        )

    def test_markdown_blockquote_is_not_collapsed_as_a_reply(self):
        """Discuss collapses <blockquote> as a quote; AI answers keep theirs."""
        html = str(markdown_to_html('> Margins improved by **8%**.'))
        self.assertIn('<div class="cy_ai_quote">', html)
        self.assertIn('<strong>8%</strong>', html)
        self.assertNotIn('<blockquote', html)

    def test_markdown_install_button_survives_message_sanitizing(self):
        """The install CTA must remain clickable in the stored message body."""
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        body = markdown_to_html(
            'Install [[install:Cyllo Analytics|cyllo_analytics]]')
        message = channel.with_user(self.user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            author_id=self.ai_partner.id,
            body=body,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            silent=True,
        )
        self.assertIn('cy_ai_install_btn', message.body)
        self.assertIn('value="cyllo_analytics"', message.body)

    # ------------------------------------------------------------------
    # Unified AI session history (AI screen <-> Discuss)
    # ------------------------------------------------------------------

    def test_discuss_turn_is_recorded_in_ai_history(self):
        channel = self.user._cyllo_ai_ensure_discuss_chat()
        result = {
            'response': 'none',
            'last_message': 'You have **3** sale orders.',
            'chart_config': None,
        }
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query', return_value=result,
        ):
            channel.with_user(self.user).with_context(
                cyllo_ai_discuss_sync=True,
            ).message_post(
                body='How many sale orders?',
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        session_id = f'discuss-{channel.id}-{self.user.id}'
        turn = self.env['chatbot.history'].search([
            ('session_id', '=', session_id),
            ('user_id', '=', self.user.id),
        ])
        self.assertEqual(len(turn), 1)
        self.assertEqual(turn.user_message, 'How many sale orders?')
        self.assertIn('sale orders', turn.response_message)
        self.assertEqual(turn.discuss_channel_id, channel)

    def test_get_user_sessions_lists_discuss_sessions(self):
        channel = self.user._cyllo_ai_create_discuss_chat(
            title='Discuss-native session')
        channel.with_user(self.user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            body='A real question',
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        # Posting names the chat after its first message; this test is about
        # the listed title, so restore the explicit one.
        channel.with_user(self.user).channel_set_custom_name(
            'Discuss-native session')
        session_id = f'discuss-{channel.id}-{self.user.id}'
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        session = next(
            (s for s in sessions if s['session_id'] == session_id), None)
        self.assertTrue(session, 'the Discuss AI session should be listed')
        self.assertEqual(session['title'], 'Discuss-native session')
        self.assertEqual(session['discuss_channel_id'], channel.id)

    def test_ai_screen_first_turn_creates_the_discuss_session(self):
        history = self.env['chatbot.history'].create({
            'user_id': self.user.id,
            'session_id': 'ai-screen-new-session',
            'title': 'AI screen session',
            'company_ids': [(6, 0, [self.env.company.id])],
        })
        self.assertFalse(history.discuss_channel_id)
        history._cyllo_ai_sync_to_discuss('A question', 'An answer')
        channel = history.discuss_channel_id
        self.assertTrue(channel.exists())
        self.assertIn(self.partner, channel.channel_member_ids.partner_id)
        self.assertIn(self.ai_partner, channel.channel_member_ids.partner_id)
        comments = channel.message_ids.filtered(
            lambda m: m.message_type == 'comment').sorted('id')
        self.assertEqual(len(comments), 2)
        self.assertIn('A question', comments[0].body)
        self.assertIn('An answer', comments[1].body)
        self.assertNotIn(
            'your ERP assistant',
            ' '.join(channel.message_ids.mapped('body')),
            'the assistant must not post a welcome message',
        )
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        session = next(
            (s for s in sessions if s['session_id'] == 'ai-screen-new-session'),
            None,
        )
        self.assertTrue(session)
        self.assertEqual(session['discuss_channel_id'], channel.id)

    def test_discuss_rename_is_reflected_in_ai_sessions(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='Old name')
        channel.with_user(self.user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            body='A real question',
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        channel.with_user(self.user).channel_set_custom_name('Old name')
        channel.with_user(self.user).channel_set_custom_name('New name')
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        session = next(
            (s for s in sessions if s['discuss_channel_id'] == channel.id),
            None,
        )
        self.assertTrue(session)
        self.assertEqual(session['title'], 'New name')
        self.assertEqual(
            self.env['chatbot.history'].with_user(
                self.user,
            ).get_session_title(session['session_id']),
            'New name',
        )

    def test_deleting_the_discuss_chat_removes_the_ai_session(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='Gone')
        session_id = f'discuss-{channel.id}-{self.user.id}'
        row = self.env['chatbot.history'].create({
            'user_id': self.user.id,
            'session_id': session_id,
            'title': 'Gone',
            'discuss_channel_id': channel.id,
            'company_ids': [(6, 0, [self.env.company.id])],
        })
        channel.sudo().unlink()
        self.assertFalse(row.exists(), 'the transcript should cascade')
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        self.assertNotIn(
            session_id, [s['session_id'] for s in sessions])

    def test_legacy_history_is_migrated_into_discuss(self):
        history = self.env['chatbot.history'].create({
            'user_id': self.user.id,
            'session_id': 'legacy-ai-session',
            'title': 'Legacy chat',
            'user_message': 'An old AI screen question',
            'response_message': 'An old AI screen answer',
            'company_ids': [(6, 0, [self.env.company.id])],
        })
        sessions = self.env['chatbot.history'].with_user(
            self.user,
        ).get_user_sessions([self.env.company.id])
        session = next(
            (s for s in sessions if s['session_id'] == 'legacy-ai-session'),
            None,
        )
        self.assertTrue(session, 'the legacy session should still be listed')
        channel = self.env['discuss.channel'].browse(
            session['discuss_channel_id'])
        self.assertEqual(history.discuss_channel_id, channel)
        self.assertIn(
            'An old AI screen question',
            ' '.join(channel.message_ids.mapped('body')),
            'the legacy transcript should be replayed into Discuss',
        )
        self.assertIn(
            'An old AI screen answer',
            ' '.join(channel.message_ids.mapped('body')),
        )

    def test_renaming_a_session_renames_the_discuss_chat(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='Before')
        session_id = f'discuss-{channel.id}-{self.user.id}'
        self.env['chatbot.history'].with_user(self.user).rename_session(
            session_id, 'After')
        member = channel.channel_member_ids.filtered(
            lambda m: m.partner_id == self.partner)
        self.assertEqual(member.custom_channel_name, 'After')

    def test_deleting_a_session_deletes_the_discuss_chat(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='To delete')
        session_id = f'discuss-{channel.id}-{self.user.id}'
        deleted = self.env['chatbot.history'].with_user(
            self.user,
        ).delete_session(session_id, [self.env.company.id])
        self.assertTrue(deleted)
        self.assertFalse(channel.exists())

    def test_ai_screen_turn_is_mirrored_without_a_second_answer(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='AI screen')
        history = self.env['chatbot.history'].create({
            'user_id': self.user.id,
            'session_id': f'discuss-{channel.id}-{self.user.id}',
            'title': 'AI screen',
            'discuss_channel_id': channel.id,
            'company_ids': [(6, 0, [self.env.company.id])],
        })
        with patch.object(
            type(self.env['chatbot.agent']), 'process_query',
        ) as process_query:
            before = channel.message_ids
            history._cyllo_ai_sync_to_discuss(
                'Question from the AI screen', 'Answer from the AI screen')
        process_query.assert_not_called()
        comments = (channel.message_ids - before).filtered(
            lambda m: m.message_type == 'comment').sorted('id')
        self.assertEqual(
            [m.author_id for m in comments],
            [self.partner, self.ai_partner],
            'the user turn and the answer are mirrored once, in order',
        )
        self.assertIn('Question from the AI screen', comments[0].body)
        self.assertIn('Answer from the AI screen', comments[1].body)

    def test_channel_messages_are_imported_for_the_ai_screen(self):
        channel = self.user._cyllo_ai_create_discuss_chat(title='Imported')
        channel.with_user(self.user).with_context(
            cyllo_ai_discuss_no_answer=True,
        ).message_post(
            body='An older question',
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        rows = self.env['chatbot.history'].with_user(
            self.user,
        )._cyllo_ai_import_channel_messages(channel, self.user)
        self.assertTrue(rows, 'the Discuss transcript should be importable')
        self.assertIn(
            'An older question',
            ' '.join(rows.filtered('user_message').mapped('user_message')),
        )
