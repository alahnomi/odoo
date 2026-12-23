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
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Keys kept per variable. Anything else the dialog carries (the monetary
# currency-conversion expression, for one) is derived again on apply, so it
# is not frozen into the template.
VARIABLE_CONFIG_KEYS = (
    'name', 'column', 'aggregate', 'filter_domain', 'filter_domain_py',
    'filter_name')


class CalculationPresetTemplate(models.Model):
    """A preset with its variables already mapped to fields.

    A calculation.preset is only a formula with placeholders; every time it is
    applied the user picks a field (and aggregate / filter) per placeholder.
    A template stores those picks, so dropping it on a sheet opens the Apply
    Preset dialog with "Configure Variables" already filled in.
    """
    _name = 'calculation.preset.template'
    _description = 'Calculation Preset Template'
    _order = 'name asc, id desc'

    name = fields.Char(string='Template Name', required=True, copy=True)
    preset_id = fields.Many2one(
        'calculation.preset', string='Preset', ondelete='set null',
        help='Preset the template was made from. Empty for a custom formula.')
    formula = fields.Text(string='Formula', required=True)
    calculation_type = fields.Selection([
        ('row', 'Row-level'),
        ('aggregate', 'Aggregated'),
    ], string='Calculation Type', default='aggregate', required=True)
    field_name = fields.Char(
        string='Field Name',
        help='Name proposed for the measure when the template is applied.')
    variables = fields.Text(
        string='Variables (JSON)', default='[]',
        help='JSON list of variables: [{"name": "qty", "label": "qty"}]')
    variable_configs = fields.Text(
        string='Variable Configuration (JSON)', default='[]',
        help='JSON list of the field, aggregate and filter chosen for each '
             'variable.')
    user_id = fields.Many2one(
        'res.users', string='Created By', default=lambda self: self.env.user,
        readonly=True, ondelete='set null')
    active = fields.Boolean(default=True)

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _load_json_list(value):
        """Accept a JSON string or an already-decoded list."""
        if not value:
            return []
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError as exc:
                raise UserError(_('Invalid template data.')) from exc
        if not isinstance(value, list):
            raise UserError(_('Invalid template data.'))
        return value

    @api.model
    def _clean_variable_configs(self, configs):
        cleaned = []
        for cfg in self._load_json_list(configs):
            if not isinstance(cfg, dict) or not cfg.get('name'):
                continue
            item = {key: cfg.get(key) for key in VARIABLE_CONFIG_KEYS}
            # The dialog may hold the converted SQL in "column" and the plain
            # table.field in "original_column"; only the latter is portable.
            item['column'] = cfg.get('original_column') or cfg.get('column') or ''
            item['aggregate'] = item['aggregate'] or ''
            item['filter_domain'] = item['filter_domain'] or ''
            item['filter_domain_py'] = item['filter_domain_py'] or []
            item['filter_name'] = item['filter_name'] or ''
            cleaned.append(item)
        return cleaned

    def _can_edit(self):
        self.ensure_one()
        return (self.user_id == self.env.user
                or self.env.user.has_group(
                    'cyllo_analytics.group_cyllo_analytics_admin'))

    # -----------------------------------------------------------------------
    # Public API (called from the sheet editor)
    # -----------------------------------------------------------------------

    @api.model
    def get_templates(self):
        """All active templates, with whether the current user may edit each."""
        templates = self.search([('active', '=', True)])
        return [{
            'id': template.id,
            'name': template.name,
            'preset_id': template.preset_id.id or False,
            'preset_name': template.preset_id.name or '',
            'formula': template.formula or '',
            'calculation_type': template.calculation_type,
            'field_name': template.field_name or '',
            'variables': template.variables or '[]',
            'variable_configs': template.variable_configs or '[]',
            'can_edit': template._can_edit(),
        } for template in templates]

    @api.model
    def save_template(self, vals):
        """Create the template, or update it when ``vals`` carries an id.

        Returns the template id.
        """
        name = (vals.get('name') or '').strip()
        formula = (vals.get('formula') or '').strip()
        if not name:
            raise UserError(_('Template name is required.'))
        if not formula:
            raise UserError(_('Formula is required.'))
        calculation_type = vals.get('calculation_type') or 'aggregate'
        if calculation_type not in ('row', 'aggregate'):
            raise UserError(_('Invalid calculation type.'))

        preset_id = vals.get('preset_id')
        try:
            preset_id = int(preset_id) if preset_id else False
        except (TypeError, ValueError):
            preset_id = False
        if preset_id and not self.env['calculation.preset'].browse(
                preset_id).exists():
            preset_id = False

        variables = [
            {'name': var.get('name'), 'label': var.get('label') or var.get('name')}
            for var in self._load_json_list(vals.get('variables'))
            if isinstance(var, dict) and var.get('name')
        ]
        data = {
            'name': name,
            'formula': formula,
            'calculation_type': calculation_type,
            'field_name': (vals.get('field_name') or '').strip(),
            'preset_id': preset_id,
            'variables': json.dumps(variables),
            'variable_configs': json.dumps(
                self._clean_variable_configs(vals.get('variable_configs'))),
        }

        template_id = vals.get('id')
        if template_id:
            template = self.browse(int(template_id)).exists()
            if not template:
                raise UserError(_('This template no longer exists.'))
            template.write(data)
            return template.id
        return self.create(data).id

    @api.model
    def delete_template(self, template_id):
        """Delete a template. Record rules decide who may."""
        self.browse(int(template_id)).exists().unlink()
        return True
