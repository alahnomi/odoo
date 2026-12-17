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
from odoo.tests.common import TransactionCase
from unittest.mock import patch


class TestIrModuleModule(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Module = cls.env['ir.module.module']
        cls.Category = cls.env['ir.module.category']

        cls.parent_category = cls.Category.create({
            'name': 'Test Category',
        })

        cls.test_module = cls.Module.create({
            'name': 'test_onboarding_module',
            'shortdesc': 'Test Module',
            'application': True,
            'state': 'uninstalled',
            'category_id': cls.parent_category.id,
        })

    def test_01_app_install_calls_install(self):
        with patch.object(
            type(self.test_module),
            'button_immediate_install',
            return_value=True
        ) as mocked_install:
            self.Module.app_install([self.test_module.id])
            self.assertTrue(mocked_install.called)

    def test_02_get_child_app(self):
        module_ids = []
        children_ids = [self.parent_category.id]

        result = self.Module.get_child_app(
            module_ids,
            children_ids
        )

        self.assertIn(self.test_module.id, result)

    def test_03_custom_data_structure(self):
        categories_with_app, categories_without_app, all_apps_pool = self.Module.custom_data()

        self.assertIsInstance(all_apps_pool, list)

        self.assertIsInstance(categories_with_app, list)
        self.assertIsInstance(categories_without_app, list)

        if categories_with_app:
            categ = categories_with_app[0]
            self.assertIn('id', categ)
            self.assertIn('name', categ)
            self.assertIn('child_apps', categ)

        if categories_without_app:
            categ = categories_without_app[0]
            self.assertIn('id', categ)
            self.assertIn('name', categ)
            self.assertIn('child_apps', categ)

    def test_04_custom_data_content(self):
        """Apps are listed once, in their top level category, and what is
        installed (or cannot be installed) is not offered."""
        installed = self.Module.create({
            'name': 'test_onboarding_installed',
            'shortdesc': 'Installed',
            'application': True,
            'state': 'installed',
            'category_id': self.parent_category.id,
        })
        uninstallable = self.Module.create({
            'name': 'test_onboarding_uninstallable',
            'shortdesc': 'Uninstallable',
            'application': True,
            'state': 'uninstallable',
            'category_id': self.parent_category.id,
        })
        to_buy = self.Module.create({
            'name': 'test_onboarding_to_buy',
            'shortdesc': 'To buy',
            'application': True,
            'to_buy': True,
            'state': 'uninstalled',
            'category_id': self.parent_category.id,
        })
        technical = self.Module.create({
            'name': 'test_onboarding_technical',
            'shortdesc': 'Technical',
            'application': False,
            'state': 'uninstalled',
            'category_id': self.parent_category.id,
        })
        with_app, without_app, pool = self.Module.custom_data()

        def ids_of(categories):
            category = next(c for c in categories if c['id'] == self.parent_category.id)
            self.assertEqual(
                set(category['child_apps'][0]), {'id', 'name', 'icon', 'shortdesc'})
            return [app['id'] for app in category['child_apps']]

        self.assertEqual(ids_of(with_app), [self.test_module.id])
        self.assertCountEqual(
            ids_of(without_app), [self.test_module.id, to_buy.id, technical.id])
        self.assertCountEqual(
            ids_of(pool),
            [self.test_module.id, installed.id, to_buy.id, technical.id])
        self.assertNotIn(uninstallable.id, ids_of(pool))
        for categories in (with_app, without_app, pool):
            for categ in categories:
                app_ids = [app['id'] for app in categ['child_apps']]
                self.assertEqual(len(app_ids), len(set(app_ids)),
                                 "an app must not be listed twice in %s" % categ['name'])

    def test_05_custom_data_includes_sub_categories(self):
        child_category = self.Category.create({
            'name': 'Test Child Category',
            'parent_id': self.parent_category.id,
        })
        child_module = self.Module.create({
            'name': 'test_onboarding_child_module',
            'shortdesc': 'Child',
            'application': True,
            'state': 'uninstalled',
            'category_id': child_category.id,
        })
        with_app, _without_app, pool = self.Module.custom_data()

        self.assertNotIn(child_category.id, [c['id'] for c in with_app],
                         "only top level categories are listed")
        top = next(c for c in with_app if c['id'] == self.parent_category.id)
        self.assertCountEqual(
            [app['id'] for app in top['child_apps']],
            [self.test_module.id, child_module.id])
        pool_top = next(c for c in pool if c['id'] == self.parent_category.id)
        self.assertEqual(
            [app['id'] for app in pool_top['child_apps']],
            [self.test_module.id, child_module.id],
            "own modules come first, then those of the sub categories")

    def test_06_custom_data_query_count_is_constant(self):
        self.Module.custom_data()  # warm the caches
        with self.assertQueryCount(__system__=6):
            self.Module.custom_data()

