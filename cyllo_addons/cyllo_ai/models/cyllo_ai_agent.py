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
"""
Cyllo AI Agent Registry — a configured assistant: identity, instructions,
model, and which skills and tools it may use.

The chat engine (``chatbot.agent`` / ``core/orchestrator.py``) is unchanged;
an agent only narrows what that engine loads for a session. Visibility to
users is governed by ``ir.rule`` (groups + company).
"""
from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError


class CylloAiAgent(models.Model):
    _name = 'cyllo.ai.agent'
    _description = 'Cyllo AI Agent'
    _order = 'is_default desc, sequence, name'

    name = fields.Char(required=True)
    description = fields.Char(help='One line shown in the chat agent picker.')
    image_128 = fields.Image(max_width=128, max_height=128)
    instructions = fields.Text(
        help="Agent-wide rules, identity and boundaries, added to the "
             "assistant's system prompt for every message in this agent's "
             "chats.")
    response_style = fields.Selection([
        ('balanced', 'Balanced'),
        ('concise', 'Concise'),
        ('detailed', 'Detailed'),
    ], default='balanced', required=True)
    llm_model_id = fields.Many2one(
        'cyllo.llm', string='Model',
        help='Overrides the configured model for this agent. Only applied '
             'when it belongs to the active provider; otherwise the '
             'configured model is used.')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
    ], default='draft', required=True,
        help='Only active agents are offered in the chat.')
    is_default = fields.Boolean(
        help='Used for new chats when the user has not picked an agent.')
    skill_access = fields.Selection([
        ('all', 'All Approved Skills'),
        ('selected', 'Selected Skills Only'),
    ], default='selected', required=True)
    skill_ids = fields.Many2many(
        'cyllo.ai.skill', 'cyllo_ai_agent_skill_rel', 'agent_id', 'skill_id',
        string='Skills', domain="[('state', '=', 'approved')]")
    tool_access = fields.Selection([
        ('all', 'All Tools'),
        ('selected', 'Selected Tools Only'),
    ], default='selected', required=True,
        help='With "Selected Tools Only", the agent can use the tools listed '
             'here plus the tools required by the skills turned on in a chat.')
    tool_ids = fields.Many2many(
        'cyllo.ai.tool', 'cyllo_ai_agent_tool_rel', 'agent_id', 'tool_id',
        string='Tools')
    sub_agent_ids = fields.Many2many(
        'cyllo.ai.agent', 'cyllo_ai_agent_sub_rel', 'agent_id', 'sub_agent_id',
        string='Sub-Agents', domain="[('id', '!=', id), ('state', '=', 'active')]",
        help="Chats with this agent also use these agents' instructions, "
             "skills and tools. One level only: a sub-agent's own "
             "sub-agents are not pulled in.")
    group_ids = fields.Many2many(
        'res.groups', 'cyllo_ai_agent_group_rel', 'agent_id', 'group_id',
        string='Allowed Groups',
        help='Only members of these groups can chat with this agent. Empty '
             'means every Cyllo AI user.')
    company_id = fields.Many2one(
        'res.company', help='Leave empty to offer the agent in every company.')
    session_ids = fields.One2many('chatbot.session', 'agent_id')
    skill_count = fields.Integer(compute='_compute_counts')
    tool_count = fields.Integer(compute='_compute_counts')
    session_count = fields.Integer(compute='_compute_counts')
    config_status = fields.Char(compute='_compute_config_status')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    @api.depends('skill_access', 'skill_ids', 'tool_access', 'tool_ids', 'session_ids',
                 'sub_agent_ids')
    def _compute_counts(self):
        all_skills = self.env['cyllo.ai.skill'].search_count([('state', '=', 'approved')])
        all_tools = self.env['cyllo.ai.tool'].search_count([('is_available', '=', True)])
        for rec in self:
            team = rec._team()
            rec.skill_count = all_skills if 'all' in team.mapped('skill_access') else len(team.skill_ids)
            rec.tool_count = all_tools if 'all' in team.mapped('tool_access') \
                else len(team.tool_ids | team.skill_ids.tool_ids)
            rec.session_count = len(rec.session_ids)

    @api.depends('state', 'tool_access', 'tool_ids', 'skill_ids', 'instructions', 'sub_agent_ids')
    def _compute_config_status(self):
        for rec in self:
            team = rec._team()
            if 'all' not in team.mapped('tool_access') and not (team.tool_ids or team.skill_ids.tool_ids):
                rec.config_status = _('No tools assigned')
            elif rec.state != 'active':
                rec.config_status = _('Draft — not offered in chat')
            else:
                rec.config_status = _('Ready')

    @api.constrains('is_default', 'company_id', 'active')
    def _check_single_default(self):
        for rec in self.filtered(lambda a: a.is_default and a.active):
            clash = self.search_count([
                ('id', '!=', rec.id), ('is_default', '=', True),
                ('company_id', '=', rec.company_id.id),
            ])
            if clash:
                raise ValidationError(_('Only one default agent is allowed per company.'))

    @api.constrains('sub_agent_ids')
    def _check_sub_agents(self):
        if self._has_cycle('sub_agent_ids'):
            raise ValidationError(_('An agent cannot be its own sub-agent, directly or through another agent.'))

    @api.model
    def _data_set_tools(self, agent_id, tool_names):
        """Assign registry tools to an agent by technical name, from data
        files: tool rows are synced from code and carry no XML ids."""
        tools = self.env['cyllo.ai.tool'].search([('name', 'in', tool_names)])
        self.browse(agent_id).write({'tool_ids': [Command.set(tools.ids)]})

    def _team(self):
        """This agent plus the active sub-agents the current user may chat
        with; ``ir.rule`` drops any sub-agent outside the user's groups or
        company, so a sub-agent never widens what the user can reach."""
        subs = self.sub_agent_ids._origin.ids
        if not subs:
            return self
        return self | self.search(self._chat_domain() + [('id', 'in', subs)])

    def action_activate(self):
        self.write({'state': 'active'})

    def action_set_draft(self):
        self.write({'state': 'draft'})

    def action_open_sessions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sessions'),
            'res_model': 'chatbot.session',
            'view_mode': 'list',
            'domain': [('agent_id', '=', self.id)],
        }

    @api.model
    def _chat_domain(self):
        """Agents the current user may chat with (ir.rule adds groups/company)."""
        return [('state', '=', 'active')]

    @api.model
    def get_chat_agents(self):
        """Agents offered in the chat picker, default first."""
        agents = self.search(self._chat_domain())
        return [{
            'id': a.id,
            'name': a.name,
            'description': a.description or '',
            'is_default': a.is_default,
            'has_image': bool(a.image_128),
        } for a in agents]

    @api.model
    def _default_for_user(self):
        """The agent a new chat uses when none was picked."""
        domain = self._chat_domain()
        return (self.search(domain + [('is_default', '=', True)], limit=1)
                or self.search(domain, limit=1))

    @api.model
    def _resolve_for_session(self, session_id, requested_id=None):
        """The agent that drives ``session_id``. A session keeps the agent it
        started with, so a chat never switches agent (or leaks context)
        mid-conversation; ``requested_id`` (an untrusted client hint) only
        chooses the agent of a brand-new session."""
        Session = self.env['chatbot.session']
        session = Session.search([
            ('session_id', '=', session_id), ('user_id', '=', self.env.uid),
        ], limit=1) if session_id else Session
        if session.agent_id:
            bound = self.search(self._chat_domain() + [('id', '=', session.agent_id.id)])
            if bound:
                return bound
        agent = self.browse()
        if isinstance(requested_id, int):
            agent = self.search(self._chat_domain() + [('id', '=', requested_id)])
        agent = agent or self._default_for_user()
        if session_id and agent:
            session = session or Session.get_or_create(session_id)
            if not session.agent_id:
                session.agent_id = agent
        return agent

    def _allowed_tool_names(self, tools, skills):
        """Names of the code ``tools`` this agent may expose this turn for the
        current user: registry row active, user in its groups, and — for an
        agent limited to selected tools — assigned to the agent or required
        by one of the turned-on ``skills``."""
        Tool = self.env['cyllo.ai.tool']
        Tool._ensure_registered(tools)
        records = Tool.search([('name', 'in', [t.name for t in tools])])._user_may_use()
        team = self._team()
        if team and 'all' not in team.mapped('tool_access'):
            records &= (team.tool_ids | skills.tool_ids)
        return set(records.mapped('name'))

    # -- access check of what the user picked for a turn --------------------

    @api.model
    def _selection_problems(self, ui_context, session_id=None):
        """What the user picked for this turn (agent, skills, tools) but may
        not use, as a list of readable sentences — empty when all is fine.

        The ids come from the client, so each one is re-checked here against
        the real access rules (record rules, allowed groups and users, the
        agent's own skill/tool list) instead of being dropped silently."""
        ui = ui_context if isinstance(ui_context, dict) else {}
        problems = []

        def ids_of(key):
            values = ui.get(key)
            return [i for i in values if isinstance(i, int) and i][:10] if isinstance(values, list) else []

        # Agent: a session keeps the agent it started with.
        session = self.env['chatbot.session'].search([
            ('session_id', '=', session_id), ('user_id', '=', self.env.uid),
        ], limit=1) if session_id else self.env['chatbot.session']
        wanted = session.agent_id.id or (ui.get('agent_id') if isinstance(ui.get('agent_id'), int) else None)
        agent = self.browse()
        if wanted:
            record = self.sudo().browse(wanted).exists()
            visible = self.search(self._chat_domain() + [('id', '=', wanted)]) if record else self.browse()
            if record and not visible:
                if record.state != 'active':
                    problems.append(_('The **%s** agent is not available right now.', record.name))
                else:
                    problems.append(_("You don't have access to the **%s** agent.", record.name))
            agent = visible
        agent = agent or self._default_for_user()

        Skill = self.env['cyllo.ai.skill']
        usable = Skill.search(Skill._chat_domain(agent or False)).ids
        picked_ids = ids_of('skill_ids')
        for skill in Skill.sudo().browse(picked_ids).exists():
            own = skill.owner_id == self.env.user
            if skill.id in usable:
                # Allowed to turn on; but it may rely on tools the user's own
                # Odoo access rights do not cover.
                for tool in skill.tool_ids:
                    gaps = tool._access_gaps()
                    if gaps:
                        problems.append(_(
                            "The **%(skill)s** skill needs the **%(tool)s** tool, but you don't "
                            "have permission to %(gaps)s.",
                            skill=skill.name, tool=tool.label or tool.name, gaps=', '.join(gaps)))
            elif not own and not Skill.search([('id', '=', skill.id)]):
                problems.append(_("You don't have access to the **%s** skill.", skill.name))
            elif skill.state != 'approved' and not skill.is_builtin:
                problems.append(_('The **%s** skill is not approved yet.', skill.name))
            else:
                problems.append(_('The **%(skill)s** skill is not enabled for the **%(agent)s** agent.',
                                  skill=skill.name, agent=agent.name or _('current')))

        picked_skills = Skill.browse([i for i in picked_ids if i in usable])
        Tool = self.env['cyllo.ai.tool']
        team = agent._team() if agent else agent
        user_groups = self.env.user.all_group_ids
        for tool in Tool.sudo().with_context(active_test=False).browse(ids_of('tool_ids')).exists():
            label = tool.label or tool.name
            gaps = tool._access_gaps()
            if not tool.active or not tool.is_available:
                problems.append(_('The **%s** tool is not available.', label))
            elif tool.group_ids and not (tool.group_ids & user_groups):
                problems.append(_("You don't have access to the **%s** tool.", label))
            elif gaps:
                problems.append(_("You don't have permission to %(gaps)s, which the **%(tool)s** tool needs.",
                                  gaps=', '.join(gaps), tool=label))
            elif team and 'all' not in team.mapped('tool_access') \
                    and tool not in (team.tool_ids | picked_skills.sudo().tool_ids):
                problems.append(_('The **%(tool)s** tool is not enabled for the **%(agent)s** agent.',
                                  tool=label, agent=agent.name))
        return problems

    @api.model
    def _selection_problems_message(self, ui_context, session_id=None):
        """User-facing reply when the picked agent/skills/tools are not
        allowed, or ``False``. The turn is not run in that case."""
        problems = self._selection_problems(ui_context, session_id)
        if not problems:
            return False
        return "\n".join([
            _('**Access restricted**'), '',
            *[f'- {line}' for line in problems], '',
            _('Your request was not run. Remove the restricted item from the chat, '
              'or ask a Cyllo AI administrator to grant you access, then try again.'),
        ])
