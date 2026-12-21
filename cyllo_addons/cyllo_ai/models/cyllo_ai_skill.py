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
Cyllo AI Skill — a reusable instruction pack a user attaches to one message
from the chat composer's "/" picker (see ``core/context/fragments.py``'s
``SkillContextFragment``), on top of the default assistant behavior.

Visibility is governed by ``ir.rule`` (own skills, company-shared skills,
built-ins), not by code here. ``tool_mode`` and sharing company-wide are
administrator-only — enforced in :meth:`_check_admin_fields` so the
restriction holds even over direct RPC, not just in the form view.
"""
import functools
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import file_path

from odoo.addons.cyllo_ai.core.llm_client import LLMClient

DEFAULT_SKILL_ICON = 'ri-flashlight-line'

# Used when a skill has no icon: the first keyword found in its name or
# category picks the icon, otherwise DEFAULT_SKILL_ICON.
_ICON_KEYWORDS = (
    (('collect', 'dunning', 'payment', 'invoice', 'receivable'), 'ri-money-dollar-circle-line'),
    (('pipeline', 'sales', 'crm', 'lead'), 'ri-line-chart-line'),
    (('close', 'checklist', 'task'), 'ri-list-check-3'),
    (('brief', 'digest', 'news', 'executive'), 'ri-newspaper-line'),
    (('inventory', 'stock', 'warehouse', 'reorder'), 'ri-box-3-line'),
    (('customer', 'partner', 'client'), 'ri-user-heart-line'),
    (('report', 'narrat', 'analytic'), 'ri-bar-chart-box-line'),
    (('quality', 'audit', 'data'), 'ri-search-eye-line'),
    (('hr', 'employee', 'leave', 'attendance'), 'ri-team-line'),
    (('language', 'arabic', 'japanese', 'hindi', 'translate'), 'ri-translate-2'),
    (('support', 'helpdesk', 'ticket'), 'ri-customer-service-2-line'),
)


@functools.lru_cache(maxsize=1)
def _remix_icon_names():
    """Every icon class (``ri-bank-line``…) of the Remix Icon font that
    Cyllo ships, read once from its stylesheet. Empty when the file cannot
    be read, in which case only the name's shape is checked."""
    try:
        path = file_path('cyllo_web/static/src/libs/remixicon/remixicon.css')
        with open(path, encoding='utf-8') as css:
            return frozenset(re.findall(r'\.(ri-[a-z0-9-]+):before', css.read()))
    except (OSError, ValueError):
        return frozenset()


def normalize_skill_icon(icon, hint=''):
    """A usable Remix Icon class for a skill.

    Accepts ``ri-bank-line``, ``bank-line`` or ``bank``. An empty value, an
    emoji, or a name that is not an icon of the font falls back to a default
    picked from ``hint`` (the skill's name/category)."""
    value = (icon or '').strip().lower()
    if value.startswith('ri '):
        value = value[3:].strip()
    if value and re.fullmatch(r'(ri-)?[a-z0-9]+(-[a-z0-9]+)*', value):
        value = value if value.startswith('ri-') else 'ri-' + value
        known = _remix_icon_names()
        for candidate in (value, value + '-line'):
            if candidate in known:
                return candidate
        if not known:
            return value if value.endswith(('-line', '-fill')) else value + '-line'
    hint = (hint or '').lower()
    for words, candidate in _ICON_KEYWORDS:
        if any(word in hint for word in words):
            return candidate
    return DEFAULT_SKILL_ICON


DRAFT_SYSTEM_PROMPT = (
    "Write a skill for an ERP assistant from the description below. Reply with "
    "exactly these three lines, nothing else:\n"
    "NAME: 2-5 words\n"
    "SUMMARY: one sentence\n"
    "INSTRUCTIONS: 2-6 imperative sentences ('Always...', 'When asked X, ...'), "
    "no markdown. Use the listed tools and related skills where they fit."
)


class CylloAiSkill(models.Model):
    _name = 'cyllo.ai.skill'
    _description = 'Cyllo AI Skill'
    _order = 'sequence, name'

    _REAPPROVAL_FIELDS = {'name', 'instructions', 'tool_ids', 'expected_output', 'input_description'}

    name = fields.Char(required=True)
    icon = fields.Char(
        default=DEFAULT_SKILL_ICON,
        help='Remix Icon name shown on the skill chip, e.g. "ri-bank-line" '
             '(or just "bank-line"). Leave empty and a default is chosen.')
    short_description = fields.Char(help='One line shown in the skill picker.')
    instructions = fields.Text(
        required=True,
        help="Appended to the assistant's system prompt, for this message "
             "only, whenever the user turns this skill on.")
    category = fields.Selection([
        ('sales', 'Sales'),
        ('accounting', 'Accounting'),
        ('inventory', 'Inventory'),
        ('hr', 'HR'),
        ('support', 'Support'),
        ('general', 'General'),
        ('custom', 'Custom'),
    ], default='custom', required=True)
    visibility = fields.Selection([
        ('private', 'Only Me'),
        ('company', 'Shared With Company'),
    ], default='private', required=True,
        help='Only a Cyllo AI administrator can share a skill company-wide.')
    tool_mode = fields.Selection([
        ('all', 'All Tools'),
        ('read_only', 'Read-Only Tools Only'),
    ], default='all', required=True,
        help='Administrator setting. Read-only means the assistant cannot '
             'create, update, delete, email or text anything while this '
             'skill is turned on.')
    is_builtin = fields.Boolean(
        default=False, readonly=True,
        help='Ships with Cyllo AI; visible to every user, editable only by '
             'an administrator.')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], default='draft', required=True, copy=False,
        help='A skill a regular user creates must be approved by a Cyllo AI '
             'administrator before it is offered in the chat composer\'s "/" '
             'picker. Built-in skills and anything an administrator creates '
             'are approved automatically.')
    is_ai_admin = fields.Boolean(
        compute='_compute_is_ai_admin',
        help='Technical: whether the current user may edit admin-only '
             'fields (tool_mode, company sharing).')
    owner_id = fields.Many2one(
        'res.users', string='Created By', default=lambda self: self.env.user)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    tool_ids = fields.Many2many(
        'cyllo.ai.tool', 'cyllo_ai_skill_tool_rel', 'skill_id', 'tool_id',
        string='Required Tools', domain="[('is_available', '=', True)]",
        help='Registered tools this skill relies on. An agent limited to '
             'selected tools still gets these while the skill is turned on.')
    agent_ids = fields.Many2many(
        'cyllo.ai.agent', 'cyllo_ai_agent_skill_rel', 'skill_id', 'agent_id',
        string='Agents', domain="[('state', '=', 'active')]")
    related_skill_ids = fields.Many2many(
        'cyllo.ai.skill', 'cyllo_ai_skill_related_rel', 'skill_id', 'related_id',
        string='Related Skills',
        domain="[('id', '!=', id), '|', ('state', '=', 'approved'), ('is_builtin', '=', True)]",
        help='Skills this one builds on. Used as context by "Draft With AI" '
             'only, so they add no tokens to chat messages.')
    input_description = fields.Text(
        string='Expected Input',
        help='What the user should provide when using this skill, e.g. '
             '"a customer name" or "a date range".')
    expected_output = fields.Text(
        help='What a good answer looks like: format, sections, length.')
    example_prompts = fields.Text(
        help='One example request per line. Used for testing the skill.')
    version = fields.Integer(
        default=0, readonly=True, copy=False,
        help='Number of the currently approved version (0 = never approved).')
    approved_by_id = fields.Many2one('res.users', readonly=True, copy=False)
    approved_date = fields.Datetime(readonly=True, copy=False)
    version_ids = fields.One2many('cyllo.ai.skill.version', 'skill_id', string='Version History', readonly=True)
    draft_description = fields.Text(
        store=False,
        help='Describe in plain language what you want this skill to '
             'always do, then click "Draft With AI" to fill in the name, '
             'summary and instructions below. Not saved.')

    def _compute_is_ai_admin(self):
        is_admin = self.env.user.has_group('cyllo_ai.group_cyllo_ai_admin')
        for rec in self:
            rec.is_ai_admin = is_admin

    def _is_admin_context(self):
        return self.env.su or self.env.user.has_group('cyllo_ai.group_cyllo_ai_admin')

    def _check_admin_fields(self, vals):
        """Tool restriction, company-wide sharing, and approving/rejecting a
        skill are administrator decisions — enforced here so they hold over
        RPC too, not just in the form view's readonly/invisible attrs.
        Superuser (data loading, built-ins) is exempt."""
        if self._is_admin_context():
            return
        if vals.get('visibility') == 'company':
            raise AccessError(_('Only a Cyllo AI administrator can share a skill company-wide.'))
        if vals.get('tool_mode', 'all') != 'all':
            raise AccessError(_("Only a Cyllo AI administrator can restrict a skill's tools."))
        if vals.get('state') in ('approved', 'rejected'):
            raise AccessError(_('Only a Cyllo AI administrator can approve or reject a skill.'))
        if vals.get('agent_ids'):
            raise AccessError(_('Only a Cyllo AI administrator can assign a skill to agents.'))
        for key in ('version', 'approved_by_id', 'approved_date'):
            vals.pop(key, None)
        vals.pop('is_builtin', None)

    @api.model_create_multi
    def create(self, vals_list):
        is_admin = self._is_admin_context()
        for vals in vals_list:
            self._check_admin_fields(vals)
            vals['icon'] = normalize_skill_icon(
                vals.get('icon'), '%s %s' % (vals.get('name') or '', vals.get('category') or ''))
            # An administrator's own skills (and built-ins, loaded as
            # superuser) need no self-approval; a regular user's skill
            # starts in 'draft' (the field default) until submitted.
            if is_admin and 'state' not in vals:
                vals['state'] = 'approved'
        return super().create(vals_list)

    def write(self, vals):
        self._check_admin_fields(vals)
        if 'icon' in vals:
            if len(self) == 1:
                hint = '%s %s' % (vals.get('name') or self.name or '', self.category or '')
                vals = dict(vals, icon=normalize_skill_icon(vals['icon'], hint))
            else:
                vals = dict(vals, icon=normalize_skill_icon(vals['icon']))
        if (not self._is_admin_context() and 'state' not in vals
                and set(vals) & self._REAPPROVAL_FIELDS
                and any(s.state == 'approved' for s in self)):
            vals = dict(vals, state='draft')
        return super().write(vals)

    # -- approval workflow -------------------------------------------------

    def action_submit_for_approval(self):
        self.filtered(lambda s: s.state in ('draft', 'rejected')).write({'state': 'pending'})

    def action_approve(self):
        if not self._is_admin_context():
            raise AccessError(_('Only a Cyllo AI administrator can approve a skill.'))
        now = fields.Datetime.now()
        for skill in self:
            version = skill.version + 1
            skill.write({'state': 'approved', 'version': version,
                         'approved_by_id': self.env.uid, 'approved_date': now})
            self.env['cyllo.ai.skill.version'].sudo().create(skill._version_snapshot(version))

    def _version_snapshot(self, version):
        """Values for an immutable copy of this skill as it was approved."""
        self.ensure_one()
        return {
            'skill_id': self.id,
            'version': version,
            'name': self.name,
            'instructions': self.instructions,
            'expected_output': self.expected_output,
            'tool_names': ', '.join(self.tool_ids.mapped('name')),
            'approved_by_id': self.env.uid,
        }

    def action_view_versions(self):
        """Open the version history so an administrator can restore one."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Versions'),
            'res_model': 'cyllo.ai.skill.version',
            'view_mode': 'list,form',
            'domain': [('skill_id', '=', self.id)],
        }

    def action_reject(self):
        if not self._is_admin_context():
            raise AccessError(_('Only a Cyllo AI administrator can reject a skill.'))
        self.write({'state': 'rejected'})

    # -- turn resolution -------------------------------------------------

    @api.model
    def _selectable_for_turn(self, skill_ids, max_skills=2):
        """Resolve the client's (untrusted) ``skill_ids`` hint to accessible,
        usable skills. ``search`` applies ``ir.rule`` itself, so an id the
        user cannot see is silently dropped rather than raising. Built-in
        skills are always usable regardless of ``state`` — the approval gate
        exists for user-submitted skills, not for ones Cyllo AI ships with."""
        ids = [i for i in (skill_ids or []) if isinstance(i, int)][:max_skills]
        if not ids:
            return self.browse()
        return self.search([('id', 'in', ids)] + self._chat_domain())

    @api.model
    def _chat_domain(self, agent=None):
        """Usable skills, narrowed to ``agent`` (or the agent of the current
        turn, from context) when it is limited to selected skills."""
        domain = ['|', ('state', '=', 'approved'), ('is_builtin', '=', True)]
        if agent is None:
            agent = self.env['cyllo.ai.agent'].browse(
                self.env.context.get('cyllo_ai_agent_id') or [])
        team = agent._team() if agent else agent
        if team and 'all' not in team.mapped('skill_access'):
            domain = [('id', 'in', team.skill_ids.ids)] + domain
        return domain

    @api.model
    def get_chat_skills(self, agent_id=None):
        """Skills offered in the chat picker for ``agent_id`` (an untrusted
        hint, re-checked against the agents this user may use)."""
        Agent = self.env['cyllo.ai.agent']
        agent = Agent.search(Agent._chat_domain() + [('id', '=', agent_id)]) \
            if isinstance(agent_id, int) else Agent._default_for_user()
        skills = self.search(self._chat_domain(agent or False))
        return skills.read(['name', 'icon', 'short_description'])

    # -- AI-assisted drafting ---------------------------------------------

    def action_draft_with_ai(self):
        """One-shot LLM call (not the agent tool loop) that turns
        ``draft_description`` into a candidate name/summary/instructions for
        the user to review and adjust before saving."""
        self.ensure_one()
        description = (self.env.context.get('draft_description') or self.draft_description or '').strip()
        if not description:
            raise UserError(_('Describe what you want the skill to do first.'))
        draft = self._draft_skill_text(description)
        vals = {k: v for k, v in draft.items() if v}
        if isinstance(self.id, int):
            self.write(vals)
        else:
            self.update(vals)
        return True

    @api.model
    def draft_skill_values(self, description, agent_ids=None, skill_ids=None, tool_ids=None):
        """Draft name/summary/instructions from a plain-language description
        without touching any record, so the form can fill itself in before
        its required fields have ever been saved. The picked agents, related
        skills and tools (untrusted ids, re-read through ``ir.rule``) are
        sent as one compact context block."""
        description = (description or '').strip()
        if not description:
            raise UserError(_('Describe what you want the skill to do first.'))
        context = self._draft_context(agent_ids, skill_ids, tool_ids)
        draft = self._draft_skill_text(f'{context}\n\n{description}' if context else description)
        return {k: v for k, v in draft.items() if v}

    @api.model
    def _draft_context(self, agent_ids, skill_ids, tool_ids):
        """Names only (plus a skill's one-line summary), capped, so the
        drafting call stays a few dozen tokens whatever is picked."""
        def ids(values):
            return [i for i in (values or []) if isinstance(i, int)][:10]

        agents = self.env['cyllo.ai.agent'].search([('id', 'in', ids(agent_ids))])
        skills = self.search([('id', 'in', ids(skill_ids))])
        tools = self.env['cyllo.ai.tool'].search([('id', 'in', ids(tool_ids))])
        lines = []
        if agents:
            lines.append('Agents: ' + ', '.join(agents.mapped('name')))
        if skills:
            lines.append('Related skills: ' + '; '.join(
                f'{s.name} ({s.short_description})' if s.short_description else s.name
                for s in skills))
        if tools:
            lines.append('Tools: ' + ', '.join(tools.mapped('name')))
        return '\n'.join(lines)

    @api.model
    def _draft_skill_text(self, description):
        raw = LLMClient(self.env).complete([
            {'role': 'user', 'content': f'{DRAFT_SYSTEM_PROMPT}\n\n{description}'},
        ])
        return self._parse_draft(raw)

    @staticmethod
    def _parse_draft(raw):
        name, summary, instructions, mode = '', '', '', None
        for line in (raw or '').splitlines():
            upper = line.upper()
            if upper.startswith('NAME:'):
                name, mode = line.split(':', 1)[1].strip(), None
            elif upper.startswith('SUMMARY:'):
                summary, mode = line.split(':', 1)[1].strip(), None
            elif upper.startswith('INSTRUCTIONS:'):
                mode = 'instructions'
                rest = line.split(':', 1)[1].strip()
                instructions = rest
            elif mode == 'instructions':
                instructions = (instructions + '\n' + line).strip()
        return {
            'name': name or 'Custom Skill',
            'short_description': summary,
            'instructions': instructions or (raw or '').strip(),
        }


class CylloAiSkillVersion(models.Model):
    _name = 'cyllo.ai.skill.version'
    _description = 'Cyllo AI Skill Version'
    _order = 'skill_id, version desc'
    _rec_name = 'version'

    skill_id = fields.Many2one('cyllo.ai.skill', required=True, ondelete='cascade', index=True)
    version = fields.Integer(required=True)
    name = fields.Char()
    instructions = fields.Text()
    expected_output = fields.Text()
    tool_names = fields.Char(string='Tools')
    approved_by_id = fields.Many2one('res.users')

    def action_restore(self):
        """Copy this version back onto its skill as a new draft that needs
        approval again."""
        self.ensure_one()
        skill = self.skill_id
        if not skill._is_admin_context():
            raise AccessError(_('Only a Cyllo AI administrator can restore a version.'))
        tools = self.env['cyllo.ai.tool'].search(
            [('name', 'in', [t.strip() for t in (self.tool_names or '').split(',') if t.strip()])])
        skill.write({
            'name': self.name,
            'instructions': self.instructions,
            'expected_output': self.expected_output,
            'tool_ids': [(6, 0, tools.ids)],
            'state': 'pending',
        })
        return {'type': 'ir.actions.act_window', 'res_model': 'cyllo.ai.skill',
                'res_id': skill.id, 'view_mode': 'form', 'target': 'current'}
