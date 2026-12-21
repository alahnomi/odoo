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
"""Tests for sub-agents (cyllo.ai.agent.sub_agent_ids): a chat with an agent
also gets its sub-agents' tools, skills and instructions, but never a
sub-agent the user is not allowed to chat with."""
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.cyllo_ai.core.context.fragments import AgentContextFragment, ToolContextFragment


class TestAgentTeam(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='cy_team_user',
                                 groups='base.group_user,cyllo_ai.group_cyllo_ai_user')
        Tool = cls.env['cyllo.ai.tool'].sudo()
        cls.t_main, cls.t_sub, cls.t_secret = (
            Tool.create({'name': f'team_test_{n}'}) for n in ('main', 'sub', 'secret'))
        Agent = cls.env['cyllo.ai.agent'].sudo()
        base = {'state': 'active', 'skill_access': 'selected', 'tool_access': 'selected'}
        cls.sub = Agent.create(dict(base, name='Finance Sub', instructions='Quote amounts in AED.',
                                    tool_ids=[(6, 0, cls.t_sub.ids)]))
        cls.secret = Agent.create(dict(base, name='HR Secret', instructions='Payroll rules.',
                                       tool_ids=[(6, 0, cls.t_secret.ids)],
                                       group_ids=[(6, 0, cls.env.ref('base.group_system').ids)]))
        cls.main = Agent.create(dict(base, name='Sales Lead', tool_ids=[(6, 0, cls.t_main.ids)],
                                     sub_agent_ids=[(6, 0, (cls.sub | cls.secret).ids)]))

    def _as_user(self, record):
        return record.with_user(self.user)

    def test_team_skips_sub_agents_the_user_cannot_use(self):
        team = self._as_user(self.main)._team()
        self.assertEqual(set(team.ids), {self.main.id, self.sub.id})

    def test_tools_are_the_union_of_the_visible_team(self):
        class Fake:
            def __init__(self, name):
                self.name, self.label, self.description = name, name, ''
                self.is_read_only, self.input_schema = True, {}
        tools = [Fake(t.name) for t in (self.t_main, self.t_sub, self.t_secret)]
        allowed = self._as_user(self.main)._allowed_tool_names(tools, self.env['cyllo.ai.skill'])
        self.assertEqual(allowed, {self.t_main.name, self.t_sub.name})

    def test_prompt_lists_visible_sub_agents_only(self):
        env = self._as_user(self.main).with_context(cyllo_ai_agent_id=self.main.id).env
        body = AgentContextFragment(env).body()
        self.assertIn('Finance Sub', body)
        self.assertIn('Quote amounts in AED.', body)
        self.assertNotIn('HR Secret', body)

    def test_sub_agent_cycle_is_refused(self):
        with self.assertRaises(ValidationError):
            self.sub.sudo().write({'sub_agent_ids': [(4, self.main.id)]})

    def test_skills_follow_the_team(self):
        Skill = self.env['cyllo.ai.skill'].sudo()
        skill = Skill.create({'name': 'Sub Skill', 'instructions': 'x', 'state': 'approved', 'visibility': 'company',
                              'agent_ids': [(6, 0, self.sub.ids)]})
        ids = [s['id'] for s in self._as_user(Skill).get_chat_skills(self.main.id)]
        self.assertIn(skill.id, ids)

    def test_regular_user_cannot_assign_agents_to_a_skill(self):
        with self.assertRaises(AccessError):
            self._as_user(self.env['cyllo.ai.skill']).create({
                'name': 'Mine', 'instructions': 'x', 'agent_ids': [(6, 0, self.sub.ids)]})

    def test_draft_context_is_compact_and_access_filtered(self):
        ctx = self._as_user(self.env['cyllo.ai.skill'])._draft_context(
            [self.sub.id, self.secret.id, 'bad'], [], [self.t_sub.id])
        self.assertEqual(ctx, f'Agents: Finance Sub\nTools: {self.t_sub.name}')

    def test_chat_tool_menu_lists_the_visible_team_tools(self):
        names = {t['name'] for t in self._as_user(self.env['cyllo.ai.tool']).get_chat_tools(self.main.id)}
        self.assertEqual(names, {self.t_main.name, self.t_sub.name})

    def test_picked_tools_hint_only_names_allowed_tools(self):
        ui = {'tool_ids': [self.t_sub.id, self.t_secret.id, 'x']}
        body = ToolContextFragment(self.env, ui, {self.t_main.name, self.t_sub.name}).body()
        self.assertIn(self.t_sub.name, body)
        self.assertNotIn(self.t_secret.name, body)
        self.assertEqual(ToolContextFragment(self.env, {}, {self.t_sub.name}).body(), '')

    def test_tool_refuses_operations_the_user_has_no_rights_for(self):
        Tool = self._as_user(self.env['cyllo.ai.tool'])
        self.assertIsNone(Tool._check_model_permission('write_records', 'res.partner', 'read'))
        msg = Tool._check_model_permission('write_records', 'res.users', 'create')
        self.assertIn("You're not permitted", msg)

    def test_tool_model_access_lines_limit_models_and_operations(self):
        self.t_main.sudo().write({'access_ids': [(0, 0, {
            'model_id': self.env['ir.model']._get_id('res.partner'), 'perm_read': True})]})
        Tool = self._as_user(self.env['cyllo.ai.tool'])
        self.assertIsNone(Tool._check_model_permission(self.t_main.name, 'res.partner', 'read'))
        self.assertTrue(Tool._check_model_permission(self.t_main.name, 'res.partner', 'create'))
        self.assertTrue(Tool._check_model_permission(self.t_main.name, 'res.country', 'read'))
        self.assertIsNone(Tool._check_model_permission(self.t_sub.name, 'res.country', 'read'))

    def test_orchestrator_maps_write_actions_before_running(self):
        from types import SimpleNamespace
        from odoo.addons.cyllo_ai.core.orchestrator import Orchestrator
        fake = SimpleNamespace(env=self.env(user=self.user))
        tool = SimpleNamespace(name='write_records', input_schema={'properties': {'model': {}}})
        self.assertIn("not permitted", Orchestrator._permission_error(
            fake, tool, {'model': 'res.users', 'action': 'delete'}))
        self.assertIsNone(Orchestrator._permission_error(
            fake, tool, {'model': 'res.partner', 'action': 'read'}))
