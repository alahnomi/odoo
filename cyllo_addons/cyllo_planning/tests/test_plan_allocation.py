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

from odoo import Command
from odoo.addons.cyllo_planning.tests.common import TestCyPlanning
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class TestPlanAllocation(TestCyPlanning):

    def test_compute_name(self):
        plan = self.plan_allocation

        # Normal case
        plan._compute_name()
        expected_name = (
            (plan.employee_id.name + ' ' if plan.employee_id else '') +
            (plan.allocation_type_id.name if plan.allocation_type_id else '')
        ).strip() or 'New'
        self.assertEqual(plan.name, expected_name, msg='Error in _compute_name')

        # No employee
        plan.employee_id = False
        plan._compute_name()
        expected_name = plan.allocation_type_id.name if plan.allocation_type_id else 'New'
        self.assertEqual(plan.name, expected_name, msg='Error in _compute_name')

        # No allocation type
        plan.allocation_type_id = False
        plan._compute_name()
        self.assertEqual(plan.name, 'New', msg='Error in _compute_name')

        _logger.info('Ends test_compute_name')

    def test_get_duration(self):
        plan = self.plan_allocation

        # No start date
        plan.start_datetime = False
        result = plan._get_duration(plan.start_datetime, plan.end_datetime)
        self.assertEqual(result, 0)

        # No end date
        plan.start_datetime = '2025-01-01 09:33:43'
        plan.end_datetime = False
        result = plan._get_duration(plan.start_datetime, plan.end_datetime)
        self.assertEqual(result, 0)

        # Valid range
        plan.end_datetime = '2025-01-01 12:33:43'
        result = plan._get_duration(plan.start_datetime, plan.end_datetime)

        from odoo.fields import Datetime
        start = Datetime.to_datetime(plan.start_datetime)
        end = Datetime.to_datetime(plan.end_datetime)

        expected = round((end - start).total_seconds() / 3600, 2)
        self.assertEqual(result, expected)

    def test_compute_duration(self):
        plan = self.plan_allocation
        plan._compute_duration()
        expected = plan._get_duration(plan.start_datetime, plan.end_datetime)
        self.assertEqual(plan.duration, expected, msg='Error in _compute_duration')
        _logger.info('Ends test_compute_duration')

    def test_role_filters_employees_and_onchange(self):
        """Role restricts role_employee_ids to its resources and updates employee on change."""
        other_emp = self.env['hr.employee'].create({'name': 'Other Worker'})
        role = self.env['plan.role'].create({
            'name': 'Field Technician',
            'resource_ids': [Command.set([self.hr_employee.id])],
        })
        shift = self.env['plan.allocation'].new({
            'start_datetime': '2025-01-02 09:00:00',
            'end_datetime': '2025-01-02 12:00:00',
            'employee_id': other_emp.id,
            'role_id': role.id,
        })
        shift._compute_role_employee_ids()
        self.assertEqual(shift.role_employee_ids.ids, [self.hr_employee.id])
        shift._onchange_role_id()
        self.assertEqual(shift.employee_id.id, self.hr_employee.id)

    def test_field_service_module_setting_field(self):
        """Planning Settings exposes module_cyllo_field_service and blocks standalone UI install."""
        settings = self.env['res.config.settings'].new({})
        self.assertIn('module_cyllo_field_service', settings._fields)
        self.assertEqual(settings._fields['module_cyllo_field_service'].type, 'boolean')

        fs_mod = self.env['ir.module.module'].search([('name', '=', 'cyllo_field_service')], limit=1)
        if fs_mod:
            self.assertFalse(fs_mod.application)
            self.assertEqual(fs_mod.category_id, self.env.ref('base.module_category_hidden'))
            with self.assertRaises(UserError):
                fs_mod.button_immediate_install()

    def test_product_create_plan_validation_and_sale_order_confirm(self):
        """Confirming SO creates open shifts only for Service products with Create plans enabled."""
        role = self.env['plan.role'].create({
            'name': 'HVAC Technician',
            'resource_ids': [Command.link(self.hr_employee.id)],
        })
        partner = self.env['res.partner'].create({
            'name': 'SO Planning Customer',
        })

        goods_product = self.env['product.product'].create({
            'name': 'Air Filter Part',
            'type': 'consu',
        })
        with self.assertRaises(ValidationError):
            goods_product.product_tmpl_id.write({'create_plan': True, 'plan_role_id': role.id})

        plain_service = self.env['product.product'].create({
            'name': 'Basic Consultancy',
            'type': 'service',
            'create_plan': False,
        })
        with self.assertRaises(ValidationError):
            self.env['product.product'].create({
                'name': 'Missing Role Service',
                'type': 'service',
                'create_plan': True,
            })

        hour_uom = self.env.ref('uom.product_uom_hour')
        planned_service = self.env['product.product'].create({
            'name': 'On-Site Service',
            'type': 'service',
            'uom_id': hour_uom.id,
            'create_plan': True,
            'plan_role_id': role.id,
            'list_price': 200.0,
        })

        sale_order = self.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [
                Command.create({
                    'product_id': goods_product.id,
                    'product_uom_qty': 2.0,
                }),
                Command.create({
                    'product_id': plain_service.id,
                    'product_uom_qty': 1.0,
                }),
                Command.create({
                    'product_id': planned_service.id,
                    'product_uom_id': hour_uom.id,
                    'product_uom_qty': 3.0,
                    'price_unit': 200.0,
                }),
            ],
        })
        self.assertTrue(sale_order.has_planning_services)
        self.assertEqual(sale_order.plan_allocation_count, 0)

        sale_order.action_confirm()

        self.assertEqual(sale_order.plan_allocation_count, 1)
        shift = sale_order.plan_allocation_ids
        self.assertFalse(shift.employee_id)
        self.assertEqual(shift.state, 'draft')
        self.assertEqual(shift.role_id, role)
        self.assertAlmostEqual(shift.duration, 3.0, places=2)

        plan_action = sale_order.action_view_plan_allocations()
        self.assertEqual(plan_action['res_model'], 'plan.allocation')
        self.assertEqual(plan_action['res_id'], shift.id)

        sale_order._create_plan_allocations()
        self.assertEqual(sale_order.plan_allocation_count, 1)

        with self.assertRaises(UserError):
            shift.action_start()

        shift.write({'employee_id': self.hr_employee.id})
        self.assertEqual(shift.state, 'assigned')
