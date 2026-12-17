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
from odoo import api, models


class Module(models.Model):

    _inherit = 'ir.module.module'

    @api.model
    def app_install(self, app_ids):
        # Apps already installed (e.g. by an earlier attempt that failed on a
        # later app) need no work; each install triggers a full registry reload.
        apps = self.browse(app_ids).filtered(lambda app: app.state != 'installed')
        for app in apps:
            app.sudo().button_immediate_install()

    def get_child_app(self, module_ids, children_ids):
        for categ in self.env['ir.module.category'].browse(
                children_ids).read(['id', 'child_ids', 'module_ids', 'name']):
            module_ids += categ.get('module_ids')
            if categ.get('child_ids'):
                self.get_child_app(module_ids, categ.get('child_ids'))
        return module_ids

    @api.model
    def custom_data(self):
        """Apps catalogue of the onboarding, grouped by top level category.

        Returns ``(with_app, without_app, all_apps_pool)``: the installable apps,
        every installable module that is not installed yet, and every installable
        module, each as a list of ``{id, name, child_apps}`` sorted (stably) by
        number of apps for the first two.

        Modules and categories are read once and grouped here; this used to
        search the modules again for every top level category.
        """
        fields_read = ['id', 'name', 'icon', 'shortdesc']
        # Model order of the modules is kept: it is the order the apps are shown in.
        modules = self.search_read(
            [('state', '!=', 'uninstallable')],
            ['name', 'icon', 'shortdesc', 'state', 'application', 'to_buy', 'category_id'],
        )
        position = {module['id']: index for index, module in enumerate(modules)}
        modules_by_category = {}
        for module in modules:
            if module['category_id']:
                modules_by_category.setdefault(module['category_id'][0], []).append(module)

        categories = self.env['ir.module.category'].search_read(
            [], ['name', 'parent_id'])
        children = {}
        for categ in categories:
            parent_id = categ['parent_id'][0] if categ['parent_id'] else False
            children.setdefault(parent_id, []).append(categ['id'])

        def subtree_modules(categ_id):
            # own modules first, then those of the sub categories (depth first)
            found = list(modules_by_category.get(categ_id, []))
            for child_id in children.get(categ_id, []):
                found += subtree_modules(child_id)
            return found

        def child_apps(subset):
            return [{key: module[key] for key in fields_read} for module in subset]

        categories_with_app = []
        categories_without_app = []
        all_apps_pool = []
        for categ in categories:
            if categ['parent_id']:
                continue
            in_categ = subtree_modules(categ['id'])
            installable_apps = sorted(
                (m for m in in_categ
                 if m['application'] and not m['to_buy'] and m['state'] != 'installed'),
                key=lambda m: position[m['id']],
            )
            not_installed = [m for m in in_categ if m['state'] != 'installed']
            categories_with_app.append({
                'id': categ['id'],
                'name': categ['name'],
                'child_apps': child_apps(installable_apps),
            })
            categories_without_app.append({
                'id': categ['id'],
                'name': categ['name'],
                'child_apps': child_apps(not_installed),
            })
            all_apps_pool.append({
                'id': categ['id'],
                'name': categ['name'],
                'child_apps': child_apps(in_categ),
            })
        categories_with_app.sort(key=lambda x: len(x['child_apps']), reverse=True)
        categories_without_app.sort(key=lambda x: len(x['child_apps']), reverse=True)
        return categories_with_app, categories_without_app, all_apps_pool
