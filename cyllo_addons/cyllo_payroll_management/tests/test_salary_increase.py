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
from datetime import date

from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)
from odoo.exceptions import ValidationError


class TestEmployeeSalaryIncrease(TestPayrollManagementBase):
    """Tests for the employee salary increase wizard."""

    def test_full_wage_increase_updates_wage_and_posts_chatter(self):
        wizard = self.env['hr.employee.salary.increase'].with_context(
            active_model='hr.employee',
            active_id=self.employee_01.id,
        ).create({
            'date_of_increase': date(2026, 12, 11),
            'increase_rate': 50.0,
            'applies_on': 'full',
            'extra_amount': 250.0,
        })
        result = wizard.action_confirm()
        self.assertEqual(result.get('type'), 'ir.actions.act_window_close')
        # 5000 + (5000 * 50%) + 250 = 7750
        self.assertEqual(self.employee_01.wage, 7750.0)
        self.assertEqual(self.employee_01.version_id.wage, 7750.0)
        self.assertEqual(self.employee_01.version_id.yearly_wage, 93000.0)

        latest_message = self.employee_01.message_ids.sorted('id', reverse=True)[:1]
        self.assertTrue(latest_message)
        self.assertIn('50%', latest_message.body)
        self.assertIn('Full Wage', latest_message.body)
        self.assertIn('250.00', latest_message.body)
        self.assertIn('7,750.00', latest_message.body)

    def test_capped_wage_increase(self):
        wizard = self.env['hr.employee.salary.increase'].create({
            'employee_id': self.employee_01.id,
            'date_of_increase': date(2026, 12, 11),
            'increase_rate': 10.0,
            'applies_on': 'capped',
            'capped_wage': 3000.0,
            'extra_amount': 100.0,
        })
        wizard.action_confirm()
        # 5000 + (min(5000, 3000) * 10%) + 100 = 5000 + 300 + 100 = 5400
        self.assertEqual(self.employee_01.wage, 5400.0)

        latest_message = self.employee_01.message_ids.sorted('id', reverse=True)[:1]
        self.assertIn('Capped Wage', latest_message.body)
        self.assertIn('3,000.00', latest_message.body)

    def test_capped_wage_below_cap(self):
        wizard = self.env['hr.employee.salary.increase'].create({
            'employee_id': self.employee_01.id,
            'date_of_increase': date(2026, 12, 11),
            'increase_rate': 10.0,
            'applies_on': 'capped',
            'capped_wage': 8000.0,
            'extra_amount': 0.0,
        })
        wizard.action_confirm()
        # 5000 + (min(5000, 8000) * 10%) = 5500
        self.assertEqual(self.employee_01.wage, 5500.0)

    def test_validation_errors(self):
        wizard_neg_rate = self.env['hr.employee.salary.increase'].create({
            'employee_id': self.employee_01.id,
            'increase_rate': -5.0,
        })
        with self.assertRaises(ValidationError):
            wizard_neg_rate.action_confirm()

        wizard_zero_cap = self.env['hr.employee.salary.increase'].create({
            'employee_id': self.employee_01.id,
            'increase_rate': 10.0,
            'applies_on': 'capped',
            'capped_wage': 0.0,
        })
        with self.assertRaises(ValidationError):
            wizard_zero_cap.action_confirm()

    def test_action_bound_to_employee_form(self):
        action = self.env.ref(
            'cyllo_payroll_management.action_hr_employee_salary_increase'
        )
        self.assertEqual(action.name, 'Salary Increase')
        self.assertEqual(action.binding_model_id.model, 'hr.employee')
        self.assertEqual(action.binding_view_types, 'form')
        self.assertEqual(action.target, 'new')
