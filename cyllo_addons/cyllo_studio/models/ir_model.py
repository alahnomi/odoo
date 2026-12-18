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
import logging
from odoo import api, Command, models, fields

_logger = logging.getLogger(__name__)


class IrModel(models.Model):
    _inherit = 'ir.model'

    cy_display_field = fields.Char("Cyllo Display Field")

    def create_access_right(self, access_rights):
        """Create access rights for the model."""
        if access_rights:
            self.access_ids = [
                Command.create({
                    'name': access['name'],
                    'group_id': access['groupId'],
                    'for_read': access['permRead'],
                    'for_write': access['permWrite'],
                    'for_create': access['permCreate'],
                    'for_unlink': access['permDelete']}) for access in
                access_rights]

    def create_record_rule(self, record_rules):
        """Create record rules (ir.access restrictions) for the model."""
        if record_rules:
            self.access_ids = [
                Command.create({
                    'name': record['name'],
                    'group_id': record['groups'][0] if record.get('groups') else False,
                    'domain': record.get('domain_force', record.get('domain', False)),
                    'for_read': record['permRead'],
                    'for_write': record['permWrite'],
                    'for_create': record['permCreate'],
                    'for_unlink': record['permDelete']}) for record in
                record_rules]

    @api.model
    def create_new_model(self, appname, modulename):
        """Create a new custom model with default views, menus, and access rights."""
        ir_model = self.create({
            'name': appname,
            'model': 'x_cyllo_' + '_'.join(modulename.lower().split(' ')),
            'field_id': [
                Command.create({'name': 'x_cyllo_name', 'ttype': 'char',
                                'field_description': 'Name'}),
            ]
        })
        ir_model_access_user = self.env['ir.access'].create({
            'name': "user_access_" + '_'.join(modulename.lower().split(' ')),
            'model_id': ir_model.id,
            'group_id': self.env.ref('base.group_user').id,
            'for_read': True,
            'for_write': True,
            'for_create': True,
            'for_unlink': False,
        })
        ir_model_access_administrator = self.env['ir.access'].create({
            'name': "admin_access_" + '_'.join(modulename.lower().split(' ')),
            'model_id': ir_model.id,
            'group_id': self.env.ref('base.group_system').id,
            'for_read': True,
            'for_write': True,
            'for_create': True,
            'for_unlink': True,
        })
        form_view = self.env['ir.ui.view'].create({
            'name': 'Default_Form_' + '_'.join(modulename.lower().split(' ')),
            'type': 'form',
            'model': ir_model.model,
            'model_id': ir_model.id,
            'arch': f"""
                <form>
                    <header/>
                    <sheet string="{ir_model.name}"> <div class="oe_title"> 
                    <h1> <field name="x_cyllo_name" required="1" 
                    placeholder="Name..."/> </h1> </div> <group></group> </sheet> </form>"""
        })
        list_view = self.env['ir.ui.view'].create({
            'name': 'Default_List_' + '_'.join(modulename.lower().split(' ')),
            'type': 'list',
            'model': ir_model.model,
            'model_id': ir_model.id,
            'arch': """
                <list>
                    <field name="x_cyllo_name"/>
                </list>
            """
        })
        search_view = self.env['ir.ui.view'].create({
            'name': 'Default_Search_' + '_'.join(modulename.lower().split(' ')),
            'type': 'search',
            'model': ir_model.model,
            'model_id': ir_model.id,
            'arch': """
                <search>
                    <field name="x_cyllo_name"/>
                </search>
            """
        })
        menu_action = self.env['ir.actions.act_window'].create({
            'name': ir_model.name,
            'res_model': ir_model.model,
            'view_mode': 'list,form',
        })
        menu_item = self.env['ir.ui.menu'].create({
            'name': appname,
            'action': 'ir.actions.act_window,%d' % menu_action.id,
            'is_studio': True,
            # 'parent_id': '',
        })
        return (
            ir_model.name, ir_model.model, ir_model.id, ir_model_access_user,
            ir_model_access_administrator, form_view, list_view,
            search_view, menu_action, menu_item)

    @api.model
    def _ensure_email_template_views(self):
        """Ensure cyllo_email_template_kanban and cyllo_email_template_form views exist in ir.ui.view and ir.model.data."""
        kanban_view = self.env.ref('cyllo_studio.cyllo_email_template_kanban', raise_if_not_found=False)
        form_view = self.env.ref('cyllo_studio.cyllo_email_template_form', raise_if_not_found=False)
        if kanban_view and form_view:
            return kanban_view, form_view

        # Check by name if views already exist in DB
        if not kanban_view:
            kanban_view = self.env['ir.ui.view'].search([
                ('model', '=', 'mail.template'),
                ('name', '=', 'mail.template.kanban.studio')
            ], limit=1)
            if kanban_view:
                data_rec = self.env['ir.model.data'].search([
                    ('module', '=', 'cyllo_studio'),
                    ('name', '=', 'cyllo_email_template_kanban')
                ], limit=1)
                if not data_rec:
                    self.env['ir.model.data'].create({
                        'module': 'cyllo_studio',
                        'name': 'cyllo_email_template_kanban',
                        'model': 'ir.ui.view',
                        'res_id': kanban_view.id,
                        'noupdate': True,
                    })

        if not form_view:
            form_view = self.env['ir.ui.view'].search([
                ('model', '=', 'mail.template'),
                ('name', '=', 'mail.template.form.studio')
            ], limit=1)
            if form_view:
                data_rec = self.env['ir.model.data'].search([
                    ('module', '=', 'cyllo_studio'),
                    ('name', '=', 'cyllo_email_template_form')
                ], limit=1)
                if not data_rec:
                    self.env['ir.model.data'].create({
                        'module': 'cyllo_studio',
                        'name': 'cyllo_email_template_form',
                        'model': 'ir.ui.view',
                        'res_id': form_view.id,
                        'noupdate': True,
                    })

        if kanban_view and form_view:
            return kanban_view, form_view

        # Parse email_template_views.xml and create/update records directly
        import os
        from lxml import etree
        file_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'views', 'email_template_views.xml'
        )
        if os.path.exists(file_path):
            try:
                tree = etree.parse(file_path)
                for record_elem in tree.findall('.//record'):
                    rec_id = record_elem.get('id')
                    rec_model = record_elem.get('model')
                    if rec_model != 'ir.ui.view':
                        continue
                    v_name = record_elem.findtext('field[@name="name"]')
                    v_model = record_elem.findtext('field[@name="model"]')
                    arch_elem = record_elem.find('field[@name="arch"]')
                    if arch_elem is not None and len(arch_elem):
                        v_arch = etree.tostring(arch_elem[0], encoding='unicode')
                        view_type = 'kanban' if 'kanban' in rec_id else 'form'
                        existing_view = self.env['ir.ui.view'].search([
                            ('model', '=', v_model),
                            ('name', '=', v_name)
                        ], limit=1)
                        if not existing_view:
                            existing_view = self.env['ir.ui.view'].create({
                                'name': v_name,
                                'model': v_model,
                                'type': view_type,
                                'arch': v_arch,
                            })
                        else:
                            existing_view.write({'arch': v_arch})

                        data_rec = self.env['ir.model.data'].search([
                            ('module', '=', 'cyllo_studio'),
                            ('name', '=', rec_id)
                        ], limit=1)
                        if not data_rec:
                            self.env['ir.model.data'].create({
                                'module': 'cyllo_studio',
                                'name': rec_id,
                                'model': 'ir.ui.view',
                                'res_id': existing_view.id,
                                'noupdate': True,
                            })
                        if rec_id == 'cyllo_email_template_kanban':
                            kanban_view = existing_view
                        elif rec_id == 'cyllo_email_template_form':
                            form_view = existing_view
            except Exception as e:
                _logger.error("Failed to load email_template_views.xml: %s", e)

        return kanban_view, form_view

    @api.model
    def cyllo_get_studio_action_acl(self, model, current_model):
        """Return studio action views for ACL and related records."""
        model_view = self.search([('model', '=', model)], limit=1) if model else self.env['ir.model']

        if current_model == 'mail.template':
            n_list, n_form = self._ensure_email_template_views()
            return (
                model_view.id if model_view else None,
                n_list.id if n_list else None,
                n_form.id if n_form else None,
            )

        view_refs = {
            'ir.access': 'cyllo_studio.view_ir_model_access_tree',
            'ir.actions.report': 'cyllo_studio.view_ir_actions_report_kanban',
        }

        xml_id = view_refs.get(current_model)
        n_list = self.env.ref(xml_id, raise_if_not_found=False) if xml_id else None

        return model_view.id if model_view else None, n_list.id if n_list else None

    @api.model
    def get_model_actions(self, model_name):
        """
        Get all action methods available for a given model
        """
        try:
            model_obj = self.env[model_name]
            actions = []

            # Get all methods that could be button actions
            for attr_name in dir(model_obj):
                if attr_name.startswith('_'):
                    continue

                try:
                    attr = getattr(model_obj, attr_name)
                    if callable(attr) and (
                            attr_name.startswith('action_') or
                            attr_name.startswith('button_') or
                            attr_name in ['write', 'create', 'unlink']  # Common actions
                    ):
                        actions.append(attr_name)
                except:
                    continue

            return actions
        except KeyError:
            return []

    @api.model
    def validate_model_action(self, model_name, action_name):
        """
        Validate if an action exists on a model
        """
        try:
            model_obj = self.env[model_name]
            return hasattr(model_obj, action_name) and callable(getattr(model_obj, action_name))
        except KeyError:
            return False

class IrModelFields(models.Model):
    _inherit = 'ir.model.fields'

    @api.model
    def field_types(self):
        """Return grouped field types and available user groups."""
        groups = {
            'char': ['char', 'text', 'html', 'json'],
            'integer': ['integer', 'float', 'monetary'],
            'date': ['date', 'datetime'],
            'binary': ['binary', 'image'],
            'selection': ['selection'],
            'boolean': ['boolean'],
            'relationship': ['many2one', 'one2many', 'many2many'],
            'other': ['json', 'reference', 'many2one_reference']
        }
        grouped_types = {}
        for group, types in groups.items():
            grouped_types[group] = types
        groups = [{'id': i.id, 'full_name': i.full_name} for i in
                  self.env['res.groups'].search([])]
        return grouped_types, groups

    @api.model
    def get_field(self, modelValue):
        """Return fields of a given model."""
        field_value = [{'id': i.id, 'full_name': i.name} for i in
                       self.search([('model', '=', modelValue)])]
        return field_value
