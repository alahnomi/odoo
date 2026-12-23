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
import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


# post_install: creating users needs every module's partner columns in the
# registry (e.g. purchase_stock's required res.partner.group_rfq).
@tagged('post_install', '-at_install')
class TestCalculationPresetTemplate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Template = cls.env['calculation.preset.template']
        cls.preset = cls.env['calculation.preset'].create({
            'name': 'Discounted Price',
            'formula': '{unit_price} * (1 - ({discount_rate} / 100))',
            'calculation_type': 'row',
        })
        cls.user_a = new_test_user(
            cls.env, login='tpl_user_a',
            groups='base.group_user,cyllo_analytics.group_cyllo_analytics_user')
        cls.user_b = new_test_user(
            cls.env, login='tpl_user_b',
            groups='base.group_user,cyllo_analytics.group_cyllo_analytics_user')

    def _vals(self, **extra):
        vals = {
            'name': 'Discounted Sales',
            'formula': self.preset.formula,
            'calculation_type': 'row',
            'field_name': 'Discounted Price',
            'preset_id': self.preset.id,
            'variables': json.dumps([{'name': 'unit_price'}, {'name': 'discount_rate'}]),
            'variable_configs': json.dumps([
                {'name': 'unit_price', 'column': 'ROUND(x)',
                 'original_column': 'sale_order.amount_total',
                 'aggregate': '', 'filter_name': 'Confirmed',
                 'filter_domain': "sale_order.state = 'sale'",
                 'filter_domain_py': [], 'unexpected': 'dropped'},
                {'name': 'discount_rate', 'column': 'sale_order.amount_tax'},
            ]),
        }
        vals.update(extra)
        return vals

    def test_save_and_get(self):
        template_id = self.Template.save_template(self._vals())
        data = next(t for t in self.Template.get_templates() if t['id'] == template_id)
        self.assertEqual(data['preset_id'], self.preset.id)
        self.assertEqual(data['field_name'], 'Discounted Price')
        self.assertTrue(data['can_edit'])
        configs = json.loads(data['variable_configs'])
        # The portable table.field is kept, not the converted SQL.
        self.assertEqual(configs[0]['column'], 'sale_order.amount_total')
        self.assertEqual(configs[0]['filter_name'], 'Confirmed')
        self.assertNotIn('unexpected', configs[0])
        self.assertEqual(configs[1]['column'], 'sale_order.amount_tax')
        self.assertEqual(configs[1]['filter_domain_py'], [])

    def test_update_and_delete(self):
        template_id = self.Template.save_template(self._vals())
        same_id = self.Template.save_template(self._vals(id=template_id, name='Renamed'))
        self.assertEqual(same_id, template_id)
        self.assertEqual(self.Template.browse(template_id).name, 'Renamed')
        self.Template.delete_template(template_id)
        self.assertFalse(self.Template.browse(template_id).exists())

    def test_validation(self):
        with self.assertRaises(UserError):
            self.Template.save_template(self._vals(name='  '))
        with self.assertRaises(UserError):
            self.Template.save_template(self._vals(formula=''))
        # A preset that no longer exists is dropped instead of failing.
        template_id = self.Template.save_template(self._vals(preset_id=999999999))
        self.assertFalse(self.Template.browse(template_id).preset_id)

    def test_only_owner_can_modify(self):
        Template_a = self.Template.with_user(self.user_a)
        Template_b = self.Template.with_user(self.user_b)
        template_id = Template_a.save_template(self._vals())

        # Everyone sees it; only the owner may change it.
        data_b = next(t for t in Template_b.get_templates() if t['id'] == template_id)
        self.assertFalse(data_b['can_edit'])
        with self.assertRaises(AccessError):
            Template_b.save_template(self._vals(id=template_id, name='Hijacked'))
        with self.assertRaises(AccessError):
            Template_b.delete_template(template_id)

        # The admin group may manage any template.
        self.assertTrue(next(
            t for t in self.Template.get_templates() if t['id'] == template_id)['can_edit'])
