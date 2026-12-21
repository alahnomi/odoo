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
"""A turn is checked against the asking user's own Odoo access rights: what
the picked agent, skills and tools need, and what the prompt asks to do."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.cyllo_ai.core.context.fragments import AccessNoticeFragment

AI = 'base.group_user,cyllo_ai.group_cyllo_ai_user'


class TestAccessRights(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Neither can read journal entries; the accountant can.
        cls.plain = new_test_user(cls.env, login='cy_acc_plain', groups=AI)
        cls.other = new_test_user(cls.env, login='cy_acc_other', groups=AI)
        cls.accountant = new_test_user(
            cls.env, login='cy_acc_accountant', groups=AI + ',account.group_account_invoice')
        cls.Tool = cls.env['cyllo.ai.tool']
        cls.metric = cls.Tool.sudo().search([('name', '=', 'financial_metric')])
        cls.search_tool = cls.Tool.sudo().search([('name', '=', 'search_records')])
        cls.skill = cls.env['cyllo.ai.skill'].sudo().create({
            'name': 'Books Review', 'instructions': 'x', 'state': 'approved',
            'visibility': 'company', 'tool_ids': [(6, 0, cls.metric.ids)]})
        Agent = cls.env['cyllo.ai.agent'].sudo()
        common = {'state': 'active', 'skill_access': 'all', 'tool_access': 'all'}
        cls.open_agent = Agent.create(dict(common, name='Open Agent'))
        cls.locked_agent = Agent.create(dict(
            common, name='Locked Agent',
            group_ids=[(6, 0, cls.env.ref('base.group_system').ids)]))

    def _problems(self, user, session_id=None, **ui):
        return self.env['cyllo.ai.agent'].with_user(user)._selection_problems(ui, session_id)

    # -- what a tool needs ---------------------------------------------------

    def test_tool_declares_the_access_it_needs(self):
        self.assertEqual(self.metric.required_access, 'account.move:read')
        self.assertFalse(self.search_tool.required_access)

    def test_user_without_the_odoo_right_has_a_gap(self):
        gaps = self.metric.with_user(self.plain)._access_gaps()
        self.assertEqual(len(gaps), 1)
        self.assertIn('read', gaps[0])
        self.assertEqual(self.metric.with_user(self.accountant)._access_gaps(), [])

    def test_tool_menu_and_assistant_only_get_tools_the_user_can_use(self):
        names = lambda user: {t['name'] for t in self.Tool.with_user(user).get_chat_tools()}
        self.assertNotIn('financial_metric', names(self.plain))
        self.assertIn('financial_metric', names(self.accountant))
        self.assertIn('search_records', names(self.plain))

        class Fake:
            def __init__(self, name, required_access=()):
                self.name, self.label, self.description = name, name, ''
                self.is_read_only, self.input_schema = True, {}
                self.required_access = required_access
        agent = self.open_agent.with_user(self.plain)
        allowed = agent._allowed_tool_names(
            [Fake('financial_metric', (('account.move', 'read'),)), Fake('search_records')],
            self.env['cyllo.ai.skill'])
        self.assertEqual(allowed, {'search_records'})

    # -- picks the user may not use -------------------------------------------

    def test_nothing_is_reported_when_the_user_has_the_rights(self):
        self.assertEqual(self._problems(
            self.accountant, agent_id=self.open_agent.id,
            skill_ids=[self.skill.id], tool_ids=[self.metric.id]), [])
        self.assertEqual(self._problems(self.plain, tool_ids=[self.search_tool.id]), [])

    def test_tool_the_user_lacks_rights_for_is_explained(self):
        text = "\n".join(self._problems(self.plain, tool_ids=[self.metric.id]))
        self.assertIn("don't have permission to read", text)
        self.assertIn('needs', text)

    def test_skill_whose_tool_needs_rights_the_user_lacks_is_explained(self):
        text = "\n".join(self._problems(self.plain, skill_ids=[self.skill.id]))
        self.assertIn('**Books Review** skill needs', text)
        self.assertIn("don't have permission to read", text)

    def test_agent_restricted_by_group_is_reported(self):
        text = "\n".join(self._problems(self.plain, agent_id=self.locked_agent.id))
        self.assertIn("don't have access to the **Locked Agent** agent", text)

    def test_other_users_private_skill_is_reported(self):
        private = self.env['cyllo.ai.skill'].with_user(self.other).create(
            {'name': 'Private Skill', 'instructions': 'x'})
        private.sudo().state = 'approved'
        text = "\n".join(self._problems(self.plain, skill_ids=[private.id]))
        self.assertIn("don't have access to the **Private Skill** skill", text)

    def test_tool_outside_a_limited_agent_is_reported(self):
        agent = self.env['cyllo.ai.agent'].sudo().create({
            'name': 'Narrow Agent', 'state': 'active', 'skill_access': 'selected',
            'tool_access': 'selected'})
        text = "\n".join(self._problems(self.plain, agent_id=agent.id, tool_ids=[self.search_tool.id]))
        self.assertIn('not enabled for the **Narrow Agent** agent', text)

    def test_session_bound_agent_the_user_lost_access_to_is_reported(self):
        self.env['chatbot.session'].sudo().create({
            'session_id': 'sess-access-2', 'user_id': self.plain.id,
            'agent_id': self.locked_agent.id})
        text = "\n".join(self._problems(self.plain, session_id='sess-access-2'))
        self.assertIn('Locked Agent', text)

    def test_unknown_or_malformed_ids_are_ignored(self):
        self.assertEqual(self._problems(self.plain, agent_id='x', skill_ids='bad',
                                        tool_ids=[0, None, 'a']), [])

    def test_blocked_turn_replies_without_running_the_assistant(self):
        agent = self.env['chatbot.agent'].with_user(self.plain)
        ui = {'tool_ids': [self.metric.id]}
        with patch.object(type(agent), '_orchestrator', side_effect=AssertionError('must not run')):
            result = agent.process_query('revenue?', 'sess-access-1', ui_context=ui)
            events = list(agent.process_query_stream('revenue?', 'sess-access-1', ui_context=ui))
        self.assertEqual(result['response'], 'none')
        self.assertIn('Access restricted', result['last_message'])
        self.assertIn("don't have permission to read", result['last_message'])
        self.assertEqual([e['type'] for e in events], ['delta', 'done'])

    # -- what the prompt asks to do ---------------------------------------------

    def test_assistant_is_told_which_tools_the_user_may_not_use(self):
        blocked = AccessNoticeFragment(self.Tool.with_user(self.plain).env).body()
        self.assertIn('financial_metric', blocked)
        self.assertIn('do not have access', blocked)
        self.assertNotIn('financial_metric',
                         AccessNoticeFragment(self.Tool.with_user(self.accountant).env).body())

    def test_a_call_on_a_model_the_user_cannot_touch_is_refused(self):
        orchestrator = self.env['chatbot.agent'].with_user(self.plain)._orchestrator({})
        refused = orchestrator._permission_error(
            orchestrator.registry.get('search_records'),
            {'model': 'ir.config_parameter', 'action': 'read'})
        self.assertIn("not permitted to read", refused or '')
        refused = orchestrator._permission_error(
            orchestrator.registry.get('write_records'),
            {'model': 'res.users', 'action': 'delete'})
        self.assertIn("not permitted to delete", refused or '')
        self.assertIsNone(orchestrator._permission_error(
            orchestrator.registry.get('search_records'), {'model': 'res.partner', 'action': 'read'}))

    def test_catch_me_up_is_checked_on_its_res_model(self):
        orchestrator = self.env['chatbot.agent'].with_user(self.plain)._orchestrator({})
        refused = orchestrator._permission_error(
            orchestrator.registry.get('catch_me_up'), {'res_model': 'account.move'})
        self.assertIn("not permitted to read", refused or '')

    def test_tool_model_access_lines_still_limit_an_operation(self):
        partner_model = self.env['ir.model']._get('res.partner')
        tool = self.Tool.sudo().create({'name': 'model_test_tool'})
        self.env['cyllo.ai.tool.access'].sudo().create({
            'tool_id': tool.id, 'model_id': partner_model.id, 'perm_read': True})
        check = lambda op: self.Tool.with_user(self.plain)._check_model_permission(
            'model_test_tool', 'res.partner', op)
        self.assertIsNone(check('read'))
        self.assertIn("not permitted to change", check('write') or '')
