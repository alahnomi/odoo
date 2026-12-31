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
import datetime
import logging
from dateutil.relativedelta import relativedelta

from odoo.exceptions import UserError
from odoo.addons.cyllo_payroll_management.tests.common import \
    TestPayrollManagementBase

_logger = logging.getLogger(__name__)


class TestEmployeePayslipFlow(TestPayrollManagementBase):
    # For employee payslip
    def test_compute_to_date(self):
        _logger.info("Starts tests for Payslip")
        self.employee_payslip._compute_to_date()
        self.assertEqual(self.employee_payslip.to_date,
                         datetime.date(2024, 4, 30))
        _logger.info("End Test for compute to date")

    def test_get_date_from_schedule_pay_daily(self):
        _logger.info("Starts tests for daily schedule pay")
        self.salary_structure.write({
            'schedule_pay': 'daily'
        })
        date_from_schedule = self.employee_payslip.get_date_from_schedule_pay()
        self.assertEqual(date_from_schedule, datetime.timedelta(days=1))
        _logger.info("Schedule Pay daily Success")

    def test_get_date_from_schedule_pay_weekly(self):
        _logger.info("Starts tests for weekly schedule pay")
        self.salary_structure.write({
            'schedule_pay': 'weekly'
        })
        date_from_schedule = self.employee_payslip.get_date_from_schedule_pay()
        self.assertEqual(date_from_schedule, relativedelta(weeks=1, days=-1))
        _logger.info("Schedule Pay weekly Success")

    def test_get_date_from_schedule_pay_monthly(self):
        _logger.info("Starts tests for monthly schedule pay")
        self.salary_structure.write({
            'schedule_pay': 'monthly'
        })
        date_from_schedule = self.employee_payslip.get_date_from_schedule_pay()
        self.assertEqual(date_from_schedule, relativedelta(months=1, days=-1))
        _logger.info("Schedule Pay months Success")

    def test_compute_payslip_name(self):
        _logger.info('Tests for the payslip name')
        self.employee_payslip._compute_payslip_name()
        expected_name = f"Pay Slip - {self.employee_payslip.employee_id.name} - {self.employee_payslip.start_date.strftime('%B %Y')}"
        self.assertEqual(self.employee_payslip.payslip_name, expected_name)
        _logger.info('Tests for the payslip name Success')

    def test_compute_attendance_count(self):
        _logger.info("Testes for attendance count")
        self.employee_payslip._compute_attendance_count()
        self.assertIsNotNone(self.employee_payslip.attendance_count)
        _logger.info("Attendance Count Success")

    def test_compute_entry_count(self):
        _logger.info("Testes for Entry count")
        work_entries = self.employee_payslip.contract_id.generate_work_entries(
            self.employee_payslip.start_date, self.employee_payslip.to_date)
        self.employee_payslip._compute_entry_count()
        self.assertIsNotNone(work_entries)
        _logger.info("Entry Count Success")

    def test_compute_total_amount(self):
        _logger.info('Tests for compute total amount')
        worked_days = self.employee_payslip.get_worked_day_lines(
            self.employee_01, self.employee_payslip.start_date,
            self.employee_payslip.to_date, self.contract_01)
        self.employee_payslip.employee_worked_days_ids = self.env[
            'employee.worked.days'].create({
            'type': worked_days[0].get('type'),
            'days': worked_days[0].get('days'),
            'hour': worked_days[0].get('hour'),
            'work_entry_type_id': worked_days[0].get('work_entry_type_id'),
            'code': worked_days[0].get('code'),
            'contract_id': worked_days[0].get('contract_id'),
            'amount': self.contract_01.wage
        })
        expected_total_amount = sum(
            self.employee_payslip.employee_worked_days_ids.mapped('amount'))
        self.employee_payslip._compute_total_amount()
        self.assertEqual(self.employee_payslip.total_amount,
                         expected_total_amount)
        _logger.info('Compute Total Amount Success')

    def test_compute_total_worked_hours(self):
        _logger.info('Test for total hour')
        worked_days = self.employee_payslip.get_worked_day_lines(
            self.employee_01, self.employee_payslip.start_date,
            self.employee_payslip.to_date, self.contract_01)
        self.employee_payslip.employee_worked_days_ids = self.env[
            'employee.worked.days'].create({
            'type': worked_days[0].get('type'),
            'days': worked_days[0].get('days'),
            'hour': worked_days[0].get('hour'),
            'work_entry_type_id': worked_days[0].get('work_entry_type_id'),
            'code': worked_days[0].get('code'),
            'contract_id': worked_days[0].get('contract_id'),
            'amount': self.contract_01.wage
        })
        self.employee_payslip._compute_total_worked_hours()
        expected_total_hour = sum(
            self.employee_payslip.employee_worked_days_ids.mapped('hour'))
        self.assertEqual(self.employee_payslip.total_worked_hours,
                         expected_total_hour)
        _logger.info('Test for Total Hour Success')

    def test_get_employee_contract(self):
        _logger.info('Test for employee contract')
        contract = self.contract_01.ids
        employee_id = self.employee_01
        start_date = self.employee_payslip.start_date
        to_date = self.employee_payslip.to_date
        contract_ids = self.employee_payslip.get_employee_contract(employee_id,
                                                                   start_date,
                                                                   to_date)
        self.assertEqual(contract_ids, contract)
        _logger.info('Test case for contract success')

    def test_onchange_employee_id(self):
        _logger.info('Tetes for onchange employee function')
        self.employee_payslip._onchange_employee_id()
        self.assertEqual(self.employee_payslip.contract_id, self.contract_01)
        self.assertEqual(self.employee_payslip.structure_id,
                         self.contract_01.employee_salary_structure_id)
        self.assertTrue(self.employee_payslip.employee_worked_days_ids)
        self.assertTrue(self.employee_payslip.employee_payslip_input_ids)
        _logger.info('Test success for onchange employee id')

    def test_action_compute_sheet(self):
        _logger.info('Test for action compute sheet')
        self.employee_payslip.action_compute_sheet()
        self.assertTrue(self.employee_payslip.structure_id)
        _logger.info('Test for action compute sheet success')

    def test_action_cancel(self):
        _logger.info('Test action cancel')
        self.employee_payslip.action_cancel()
        self.assertEqual(self.employee_payslip.state, 'cancel')
        _logger.info('Test action cancel success')

    def test_action_set_draft(self):
        _logger.info('Test for action draft')
        self.employee_payslip.action_set_draft()
        self.assertEqual(self.employee_payslip.state, 'draft')
        _logger.info('Test action draft success')

    def test_action_create_entry(self):
        _logger.info('Test for action entry')
        self.employee_payslip.action_create_entry()
        self.assertEqual(self.employee_payslip.state, 'done')
        _logger.info('Test action entry success')

    def test_action_register_payment_bank_account_validation(self):
        self.employee_payslip.action_create_entry()
        self.employee_01.bank_account_ids = [(5, 0, 0)]
        with self.assertRaises(UserError):
            self.employee_payslip.action_register_payment()

        partner = self.employee_01.work_contact_id or self.env['res.partner'].create({
            'name': self.employee_01.name,
        })
        self.employee_01.work_contact_id = partner
        bank_acc = self.env['res.partner.bank'].create({
            'account_number': '1234567890',
            'partner_id': partner.id,
            'allow_out_payment': False,
        })
        self.employee_01.bank_account_ids = [(4, bank_acc.id)]
        with self.assertRaises(UserError):
            self.employee_payslip.action_register_payment()

        bank_acc.allow_out_payment = True
        action = self.employee_payslip.action_register_payment()
        self.assertEqual(action.get('res_model'), 'account.payment.register')
        self.assertEqual(action.get('context', {}).get('active_model'), 'account.move.line')
        self.assertTrue(action.get('context', {}).get('active_ids'))
        wizard = self.env['account.payment.register'].with_context(
            **action['context'],
            payroll_register_payment=self.employee_payslip.id,
        ).create({})
        self.assertTrue(wizard.line_ids)

    def test_date_warning_message_december_rollover(self):
        future_slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.salary_structure.id,
            'start_date': '2027-01-01',
            'to_date': '2027-01-31',
        })
        future_slip._compute_date_warning_message()
        self.assertTrue(future_slip.date_warning_message)
        self.assertIn('2027-01-01', future_slip.date_warning_message)

    def test_auto_populate_contract_and_structure(self):
        auto_slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'start_date': '2024-04-01',
            'to_date': '2024-04-30',
        })
        self.assertEqual(auto_slip.contract_id, self.contract_01)
        self.assertEqual(auto_slip.structure_id, self.contract_01.employee_salary_structure_id)

        other_emp = self.env['hr.employee'].create({'name': 'Jane'})
        other_emp.version_id.write({
            'contract_date_start': '2020-01-01',
            'payroll_state': 'open',
            'wage': 6000,
            'resource_calendar_id': self.calendar_40h.id,
            'employee_salary_structure_id': self.salary_structure_01.id,
        })
        auto_slip.employee_id = other_emp
        auto_slip._onchange_employee_id()
        self.assertEqual(auto_slip.contract_id, other_emp.version_id)
        self.assertEqual(auto_slip.structure_id, self.salary_structure_01)

    def test_compute_sheet_preserves_manual_inputs(self):
        bonus_rule = self.env['employee.salary.rule'].create({
            'name': 'Manual Bonus',
            'code': 'MAN_BONUS',
            'sequence': 20,
            'category_id': self.env.ref(
                'cyllo_payroll_management.employee_salary_rule_category_allowance'
            ).id,
            'available_in_adjustments': True,
            'condition_select': 'python',
            'condition_python': 'result = inputs.MAN_BONUS',
            'amount_select': 'code',
            'amount_python_compute': 'result = inputs.MAN_BONUS',
        })
        self.salary_structure.write({
            'employee_salary_rule_ids': [(4, bonus_rule.id)],
        })
        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'start_date': '2024-04-01',
            'to_date': '2024-04-30',
            'employee_payslip_input_ids': [(0, 0, {
                'salary_rule_id': bonus_rule.id,
                'amount': 250.0,
            })],
        })
        slip.action_compute_sheet()
        manual_inputs = slip.employee_payslip_input_ids.filtered(
            lambda l: l.salary_rule_id == bonus_rule
        )
        self.assertEqual(len(manual_inputs), 1)
        self.assertEqual(manual_inputs.amount, 250.0)
        bonus_line = slip.employee_payslip_line_ids.filtered(
            lambda l: l.employee_salary_rule_id == bonus_rule
        )
        self.assertEqual(bonus_line.total, 250.0)
        self.assertEqual(slip.state, 'draft')

        # Compute keeps draft so rules/work entries can be recomputed before validating
        slip.action_compute_sheet()
        self.assertEqual(slip.state, 'draft')

        # Validate moves to done (Validated) and creates the draft journal entry
        slip.action_validate()
        self.assertEqual(slip.state, 'done')
        self.assertTrue(slip.account_move_id)
        self.assertEqual(slip.account_move_id.state, 'draft')
