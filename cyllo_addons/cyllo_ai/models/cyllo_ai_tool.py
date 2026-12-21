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
Cyllo AI Tool Registry — one record per executable tool class.

The Python ``Tool`` classes (``core/tools``) stay the single source of the
handler, description and input schema; this model mirrors them so tools can
be listed, assigned to agents and skills, and restricted by group. Records
are synced from code, never hand-created.
"""
import json

from odoo import _, api, fields, models


class CylloAiTool(models.Model):
    _name = 'cyllo.ai.tool'
    _description = 'Cyllo AI Tool'
    _order = 'module, name'

    name = fields.Char(required=True, readonly=True, index=True,
                       help='Technical name the model calls the tool by.')
    label = fields.Char(readonly=True)
    description = fields.Text(readonly=True)
    module = fields.Char(readonly=True, help='Addon that provides the tool.')
    required_access = fields.Text(
        readonly=True,
        help='Odoo access the tool always needs, one "model:operation" per '
             'line. Set by the tool itself, not configurable: a user without '
             'it cannot use the tool and is told why.')
    is_read_only = fields.Boolean(
        readonly=True,
        help='Read-only tools run directly. Write/action tools always pause '
             'for the user to confirm before anything is changed or sent.')
    tool_type = fields.Selection(
        [('read', 'Read'), ('write', 'Write / Action')],
        compute='_compute_tool_type', store=True)
    input_schema = fields.Text(readonly=True)
    group_ids = fields.Many2many(
        'res.groups', 'cyllo_ai_tool_group_rel', 'tool_id', 'group_id',
        string='Allowed Groups',
        help='Only users in one of these groups can have this tool used on '
             'their behalf. Empty means every Cyllo AI user.')
    skill_ids = fields.Many2many(
        'cyllo.ai.skill', 'cyllo_ai_skill_tool_rel', 'tool_id', 'skill_id',
        string='Used By Skills')
    agent_ids = fields.Many2many(
        'cyllo.ai.agent', 'cyllo_ai_agent_tool_rel', 'tool_id', 'agent_id',
        string='Assigned To Agents')
    access_ids = fields.One2many(
        'cyllo.ai.tool.access', 'tool_id', string='Model Access',
        help='Empty: the tool may work on any model the user can access. '
             'Filled: only the models and operations listed here, for the '
             'listed groups.')
    takes_model = fields.Boolean(compute='_compute_takes_model')
    skill_count = fields.Integer(compute='_compute_usage')
    agent_count = fields.Integer(compute='_compute_usage')
    is_available = fields.Boolean(
        readonly=True, default=True,
        help='False when the addon that provided this tool is no longer '
             'installed.')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint(
        'unique(name)', 'A tool with this name is already registered.')

    @api.depends('is_read_only')
    def _compute_tool_type(self):
        for rec in self:
            rec.tool_type = 'read' if rec.is_read_only else 'write'

    @api.depends('input_schema')
    def _compute_takes_model(self):
        for rec in self:
            try:
                props = json.loads(rec.input_schema or '{}').get('properties') or {}
            except ValueError:
                props = {}
            rec.takes_model = 'model' in props

    @api.model
    def _check_model_permission(self, tool_name, model, operation):
        """Error text when the current user may not run ``operation`` (read,
        create, write or unlink) on ``model`` through ``tool_name``, else
        ``None``. Checks Odoo's own access rights first, then the tool's
        Model Access lines, if it has any."""
        if not model or model not in self.env or self.env.su:
            return None
        Model = self.env[model]
        label = self.env['ir.model'].sudo()._get(model).name or model
        verb = {'read': 'read', 'create': 'create', 'write': 'change', 'unlink': 'delete'}[operation]
        denied = _("You're not permitted to %(verb)s %(model)s. Tell the user this and do "
                   "not retry; an administrator can grant access.", verb=verb, model=label)
        if not Model.has_access(operation):
            return denied
        tool = self.sudo().search([('name', '=', tool_name)], limit=1)
        if tool.access_ids:
            user_groups = self.env.user.all_group_ids
            lines = tool.access_ids.filtered(
                lambda line: line.model_id.model == model
                and (not line.group_ids or line.group_ids & user_groups))
            if not any(line[f'perm_{operation}'] for line in lines):
                return denied
        return None

    @api.depends('skill_ids', 'agent_ids')
    def _compute_usage(self):
        for rec in self:
            rec.skill_count = len(rec.skill_ids)
            rec.agent_count = len(rec.agent_ids)

    @staticmethod
    def _values_from_tool(tool):
        """Registry values mirrored from a code ``Tool`` instance."""
        module = type(tool).__module__.split('.')
        addon = module[2] if len(module) > 2 and module[:2] == ['odoo', 'addons'] else module[0]
        return {
            'name': tool.name,
            'label': tool.label or tool.name.replace('_', ' ').title(),
            'description': tool.description or '',
            'module': addon,
            'is_read_only': bool(tool.is_read_only),
            'required_access': '\n'.join(
                f'{model}:{operation}' for model, operation in (getattr(tool, 'required_access', None) or ())),
            'input_schema': json.dumps(tool.input_schema or {}, indent=2),
            'is_available': True,
        }

    @api.model
    def _ensure_registered(self, tools):
        """Create or refresh registry rows for the given code tools. Cheap
        when nothing changed: one search, and writes only for drift."""
        Tool = self.sudo().with_context(active_test=False)
        by_name = {t.name: t for t in tools if t.name}
        existing = {r.name: r for r in Tool.search([('name', 'in', list(by_name))])}
        to_create = []
        for name, tool in by_name.items():
            vals = self._values_from_tool(tool)
            rec = existing.get(name)
            if not rec:
                to_create.append(vals)
                continue
            drift = {k: v for k, v in vals.items() if rec[k] != v}
            if drift:
                rec.write(drift)
        if to_create:
            Tool.create(to_create)

    @api.model
    def _sync_from_code(self):
        """Mirror every tool the agent seam currently provides, and flag rows
        whose tool no longer exists. Run on install/update."""
        agent = self.env['chatbot.agent']
        from odoo.addons.cyllo_ai.core.profiles import DEFAULT_PROFILE
        tools = [cls() for cls in agent._ai_tool_classes(DEFAULT_PROFILE)]
        self._ensure_registered(tools)
        names = [t.name for t in tools]
        self.sudo().with_context(active_test=False).search(
            [('name', 'not in', names), ('is_available', '=', True)]
        ).write({'is_available': False})
        return True

    @api.model
    def get_chat_tools(self, agent_id=None):
        """Tools offered in the chat's tool picker for ``agent_id`` (an
        untrusted hint, re-checked against the agents this user may use):
        enabled, allowed for this user and, for an agent limited to selected
        tools, assigned to the agent or one of its sub-agents."""
        Agent = self.env['cyllo.ai.agent']
        agent = Agent.search(Agent._chat_domain() + [('id', '=', agent_id)]) \
            if isinstance(agent_id, int) else Agent._default_for_user()
        tools = self.search([('is_available', '=', True)])._user_may_use()
        team = agent._team()
        if team and 'all' not in team.mapped('tool_access'):
            tools &= team.tool_ids
        return tools.read(['name', 'label', 'is_read_only'])

    def _access_gaps(self):
        """What the current user lacks for this tool: readable sentences, one
        per missing Odoo access right (read, create, write or delete on a
        model the tool always needs). Empty when the tool is usable."""
        self.ensure_one()
        # Always judge as the real user, even when called on a sudo() record.
        env = self.env(su=False)
        verbs = {'read': _('read'), 'create': _('create'), 'write': _('change'),
                 'unlink': _('delete')}
        gaps = []
        for line in (self.sudo().required_access or '').splitlines():
            model, _sep, operation = line.partition(':')
            if model not in env or operation not in verbs:
                continue
            if not env[model].has_access(operation):
                label = env['ir.model'].sudo()._get(model).name or model
                gaps.append(_('%(verb)s %(model)s', verb=verbs[operation], model=label))
        return gaps

    def _user_may_use(self):
        """Subset of ``self`` the current user may have used on their behalf:
        in the tool's allowed groups (if any) and holding the Odoo access
        the tool needs."""
        groups = self.env.user.all_group_ids
        return self.filtered(
            lambda t: (not t.group_ids or (t.group_ids & groups)) and not t._access_gaps())


class CylloAiToolAccess(models.Model):
    _name = 'cyllo.ai.tool.access'
    _description = 'Cyllo AI Tool Model Access'
    _order = 'tool_id, model_id'

    tool_id = fields.Many2one('cyllo.ai.tool', required=True, ondelete='cascade', index=True)
    model_id = fields.Many2one('ir.model', string='Model', required=True, ondelete='cascade')
    group_ids = fields.Many2many(
        'res.groups', 'cyllo_ai_tool_access_group_rel', 'access_id', 'group_id',
        string='Groups', help='Empty means every Cyllo AI user.')
    perm_read = fields.Boolean(string='Read', default=True)
    perm_create = fields.Boolean(string='Create')
    perm_write = fields.Boolean(string='Write')
    perm_unlink = fields.Boolean(string='Delete')
