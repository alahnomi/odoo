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
from odoo import api, fields, models
from odoo.addons.cyllo_studio.tools import clear_orm_caches

#: Action models that can carry a binding to a business model.
BINDING_ACTION_MODELS = (
    'ir.actions.report',
    'ir.actions.server',
    'ir.actions.act_window',
)


class CylloStudioCogOverride(models.Model):
    """Record of every gear-menu entry Studio hid, and how to re-apply it.

    Bindings and group restrictions live on the ``ir.actions.*`` records
    themselves, which a module update rewrites from its XML data. Without this
    journal a Studio customisation would silently come back on the next upgrade
    of the module owning the action. Each row stores what Studio changed and
    what the value was before, so ``_reapply_for_model()`` can put the
    customisation back (and ``action_restore()`` can undo it for good).
    """

    _name = 'cyllo.studio.cog.override'
    _description = 'Studio Gear Menu Override'
    _rec_name = 'action_xml_id'

    action_model = fields.Char(
        string='Action Model', required=True,
        help="Model of the hidden action record, e.g. ir.actions.report.")
    action_res_id = fields.Integer(string='Action ID', required=True)
    action_xml_id = fields.Char(
        string='Action External ID',
        help="Kept so the override survives an action being re-created by a "
             "module update, which gives it a new database id.")
    model_name = fields.Char(
        string='Bound Model', required=True, index=True,
        help="Business model the entry was hidden on.")
    hide_mode = fields.Selection(
        [('groups', 'Restricted to groups'),
         ('binding', 'Unbound from the model')],
        string='How', required=True)
    original_binding_view_types = fields.Char(string='Previous View Types')
    original_group_xml_ids = fields.Char(
        string='Previous Groups',
        help="Comma-separated external ids of the groups the action carried "
             "before Studio touched it.")
    group_xml_ids = fields.Char(
        string='Studio Groups',
        help="Comma-separated external ids Studio applied, for hide_mode=groups.")
    active = fields.Boolean(default=True)

    _action_uniq = models.Constraint(
        'unique(action_model, action_res_id, active)',
        'This action already has an active Studio gear-menu override.',
    )

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _action_record(self):
        """Resolve the action this override points at.

        The database id is tried first; the external id is the fallback for an
        action a module update dropped and re-created.
        """
        self.ensure_one()
        if self.action_model not in BINDING_ACTION_MODELS:
            return self.env['ir.actions.actions'].browse()
        record = self.env[self.action_model].sudo().browse(self.action_res_id)
        if record.exists():
            return record
        if self.action_xml_id:
            record = self.env.ref(self.action_xml_id, raise_if_not_found=False)
            if record and record._name == self.action_model:
                self.action_res_id = record.id
                return record.sudo()
        return self.env[self.action_model].sudo().browse()

    @api.model
    def _reapply_for_model(self, model_name):
        """Re-apply every stored override of ``model_name``.

        Called when the Studio gear editor loads a model, which is the moment
        the user would otherwise notice an entry they hid is back.
        """
        reapplied = []
        for override in self.sudo().search([('model_name', '=', model_name)]):
            action = override._action_record()
            if not action:
                continue
            if override.hide_mode == 'binding':
                if action.binding_model_id:
                    action.write({'binding_model_id': False})
                    reapplied.append(override.id)
            elif override.hide_mode == 'groups':
                wanted = override._studio_groups()
                if wanted and set(action.group_ids.ids) != set(wanted.ids):
                    action.write({'group_ids': [fields.Command.set(wanted.ids)]})
                    reapplied.append(override.id)
        return reapplied

    def _studio_groups(self):
        """res.groups recordset for the external ids Studio applied."""
        self.ensure_one()
        return self._groups_from_xml_ids(self.group_xml_ids)

    def _groups_from_xml_ids(self, xml_ids):
        groups = self.env['res.groups'].sudo().browse()
        for xml_id in (xml_ids or '').split(','):
            xml_id = xml_id.strip()
            if not xml_id:
                continue
            group = self.env.ref(xml_id, raise_if_not_found=False)
            if group and group._name == 'res.groups':
                groups |= group
        return groups

    @api.model
    def _snapshot(self, action):
        """Values to store before Studio changes ``action``."""
        return {
            'original_binding_view_types': action.binding_view_types or '',
            'original_group_xml_ids': ','.join(
                action.group_ids.get_external_id().values()) if action.group_ids else '',
        }

    def action_restore(self):
        """Put the action back the way it was and drop the override."""
        for override in self:
            action = override._action_record()
            if action:
                values = {}
                if override.hide_mode == 'binding':
                    model = override.env['ir.model']._get(override.model_name)
                    values['binding_model_id'] = model.id
                    values['binding_view_types'] = (
                        override.original_binding_view_types or 'list,form')
                else:
                    groups = override._groups_from_xml_ids(
                        override.original_group_xml_ids)
                    values['group_ids'] = [fields.Command.set(groups.ids)]
                action.write(values)
        self.unlink()
        clear_orm_caches(self.env)
        return True
