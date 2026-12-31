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
from datetime import date
import logging

from odoo.exceptions import UserError, ValidationError
from odoo.addons.cyllo_payroll_management.tests.common import \
    TestPayrollManagementBase

_logger = logging.getLogger(__name__)


class TestSalaryAttachment(TestPayrollManagementBase):
    """Test for employee salary attachment"""

    def test_check_month_amount(self):
        _logger.info('Test for check month amount')
        self.employee_salary_attachment._check_month_amount()
        self.assertTrue(self.employee_salary_attachment.month_amount)
        _logger.info('Test success for for check month amount')

    def test_check_month_amount_validation(self):
        _logger.info('Test for check validation')
        with self.assertRaises(ValidationError) as VE:
            self.employee_salary_attachment_01 = self.env[
                'employee.salary.attachment'].create({
                'employee_id': self.employee_01.id,
                'description': 'Attachment',
                'employee_payslip_other_input_id': self.employee_other_input.id,
                'start_date': '2020-01-01',
                'end_date': '2024-01-01',
                'month_amount': 0,
                'state': 'running',
                'total_amount': 7000,
            })
            self.employee_salary_attachment_01._check_month_amount()
        self.assertEqual(VE.exception.args[0],
                         'Monthly amount should be positive')
        _logger.info('Test success for check validation')

    def test_compute_end_date(self):
        _logger.info('Test for compute date with the amount')
        self.employee_salary_attachment.write({
            'start_date': '2022-01-01',
            'month_amount': 1000,
            'total_amount': 2000,
        })
        self.employee_salary_attachment._compute_end_date()
        self.assertEqual(self.employee_salary_attachment.end_date,
                         datetime.date(2022, 3, 1))
        _logger.info('Test success for compute date with the amount')

    def test_compute_is_total_amount(self):
        _logger.info('Test for compute is total')
        self.employee_salary_attachment._compute_is_total_amount()
        self.assertTrue(self.employee_salary_attachment.is_total_amount)
        _logger.info('Test success for compute is total')

    def test_compute_balance(self):
        _logger.info('Test for compute balance')
        balance = max(0,
                      self.employee_salary_attachment.total_amount - self.employee_salary_attachment.paid_amount)
        self.assertEqual(self.employee_salary_attachment.balance, balance)
        _logger.info('Test success for compute balance')

    def test_compute_active_amount(self):
        _logger.info('Test for active amount')
        active_amount = min(self.employee_salary_attachment.month_amount,
                            self.employee_salary_attachment.balance)
        self.assertEqual(self.employee_salary_attachment.active_amount,
                         active_amount)
        _logger.info('Test success for active amount')

    def test_unlink(self):
        _logger.info('Test for unlink')
        with self.assertRaises(UserError) as UE:
            self.employee_salary_attachment_03 = self.env[
                'employee.salary.attachment'].create({
                'employee_id': self.employee_01.id,
                'description': 'Attachment',
                'employee_payslip_other_input_id': self.employee_other_input.id,
                'start_date': '2020-01-01',
                'end_date': '2024-01-01',
                'month_amount': 500,
                'state': 'running',
                'total_amount': 7000,
            })
            self.employee_salary_attachment_03.unlink()
        self.assertEqual(UE.exception.args[0],
                         'You cannot delete a running salary attachment!')
        _logger.info('Test success for check user error')

    def test_action_done(self):
        _logger.info('Test for action done')
        self.employee_salary_attachment.action_done()
        self.assertEqual(self.employee_salary_attachment.state, 'completed')
        _logger.info('Test success for action done')

    def test_action_cancel(self):
        _logger.info('Test for action cancel')
        self.employee_salary_attachment.action_cancel()
        self.assertEqual(self.employee_salary_attachment.state, 'cancelled')
        _logger.info('Test success for action cancel')

    def test_action_open(self):
        _logger.info('Test for action open')
        self.employee_salary_attachment.action_open()
        self.assertEqual(self.employee_salary_attachment.state, 'running')
        _logger.info('Test success for action open')

    def test_input_type_defaults_and_duration_modes(self):
        child_support = self.env.ref(
            'cyllo_payroll_management.employee_payslip_other_input_child_support'
        )
        attach_salary = self.env.ref(
            'cyllo_payroll_management.employee_payslip_other_input_attachment_of_salary'
        )
        self.assertTrue(attach_salary.available_in_attachments)
        self.assertFalse(attach_salary.no_end_date)
        self.assertTrue(child_support.available_in_attachments)
        self.assertTrue(child_support.no_end_date)

        unlimited_adj = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'Child Support Order',
            'employee_payslip_other_input_id': child_support.id,
            'start_date': '2026-01-01',
            'month_amount': 300.0,
        })
        self.assertEqual(unlimited_adj.duration, 'unlimited')
        self.assertTrue(unlimited_adj.is_recurring)
        self.assertEqual(unlimited_adj.until_mode, 'end_of_contract')
        self.assertTrue(unlimited_adj.no_end_date)
        self.assertFalse(unlimited_adj.is_total_amount)
        self.assertFalse(unlimited_adj.end_date)
        self.assertEqual(unlimited_adj.until_display, 'End of Contract')
        self.assertEqual(unlimited_adj.active_amount, 300.0)

        one_time_adj = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'One-off Adjustment',
            'employee_payslip_other_input_id': attach_salary.id,
            'is_recurring': False,
            'start_date': '2026-01-01',
            'month_amount': 150.0,
        })
        self.assertEqual(one_time_adj.duration, 'one_time')
        self.assertEqual(one_time_adj.until_display, 'One Time')
        self.assertEqual(one_time_adj.balance, 150.0)
        self.assertEqual(one_time_adj.active_amount, 150.0)

        specific_date_adj = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'Fixed End Date Adjustment',
            'employee_payslip_other_input_id': attach_salary.id,
            'is_recurring': True,
            'until_mode': 'specific_date',
            'start_date': '2026-06-01',
            'end_date': '2026-06-30',
            'month_amount': 200.0,
        })
        self.assertEqual(specific_date_adj.end_date, date(2026, 6, 30))
        # Outside end_date (July) must not match; June matches and completes on final period
        self.assertFalse(
            self.env['employee.payslip']._get_matching_salary_attachments(
                self.employee_01, date(2026, 7, 1), date(2026, 7, 31)
            ).filtered(lambda a: a == specific_date_adj)
        )
        self.assertTrue(
            self.env['employee.payslip']._get_matching_salary_attachments(
                self.employee_01, date(2026, 6, 1), date(2026, 6, 30)
            ).filtered(lambda a: a == specific_date_adj)
        )

    def test_weekly_schedule_end_date_estimation(self):
        self.structure_type.default_schedule_pay = 'weekly'
        adj = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'Weekly Deduction',
            'employee_payslip_other_input_id': self.employee_other_input.id,
            'is_recurring': True,
            'until_mode': 'total_amount',
            'start_date': '2026-01-01',
            'month_amount': 100.0,
            'total_amount': 300.0,
        })
        # 3 weekly payslips -> +3 weeks from 2026-01-01 = 2026-01-22
        self.assertEqual(adj.end_date, date(2026, 1, 22))

    def test_payslip_adjustment_lifecycle_and_report(self):
        attach_salary = self.env.ref(
            'cyllo_payroll_management.employee_payslip_other_input_attachment_of_salary'
        )
        self.salary_structure.write({
            'other_input_line_type_ids': [(4, attach_salary.id)],
        })
        # Cancel base fixture attachment so only our test adjustment matches
        self.employee_salary_attachment.action_cancel()

        adjustment = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'Court Garnishment',
            'employee_payslip_other_input_id': attach_salary.id,
            'duration': 'limited',
            'start_date': '2026-05-01',
            'month_amount': 500.0,
            'total_amount': 500.0,
        })
        self.assertGreaterEqual(self.employee_01.salary_attachment_count, 1)
        emp_action = self.employee_01.action_view_salary_attachments()
        self.assertEqual(emp_action['res_model'], 'employee.salary.attachment')

        payslip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.salary_structure.id,
            'start_date': '2026-05-01',
            'to_date': '2026-05-31',
        })
        payslip.action_compute_sheet()
        self.assertIn(adjustment, payslip.salary_attachment_ids)
        self.assertIn(payslip, adjustment.payslip_ids)
        self.assertEqual(adjustment.payslip_count, 1)

        attach_inputs = payslip.employee_payslip_input_ids.filtered(
            lambda l: l.type_id == attach_salary
        )
        self.assertEqual(len(attach_inputs), 1)
        self.assertTrue(attach_inputs.is_attachment)
        self.assertEqual(attach_inputs.amount, 500.0)

        payslip.action_create_entry()
        self.assertEqual(payslip.state, 'done')
        self.assertTrue(payslip.is_attachment_paid)
        self.assertEqual(adjustment.paid_amount, 500.0)
        self.assertEqual(adjustment.balance, 0.0)
        self.assertEqual(adjustment.state, 'completed')

        # Calling action_paid afterwards must not double-count
        payslip.action_paid()
        self.assertEqual(adjustment.paid_amount, 500.0)

        # Report SQL view includes the processed adjustment line
        self.env.flush_all()
        report_lines = self.env['salary.attachment.report'].search([
            ('payslip_id', '=', payslip.id),
            ('other_input_id', '=', attach_salary.id),
        ])
        self.assertEqual(len(report_lines), 1)
        self.assertEqual(report_lines.amount, 500.0)

        # Cancelling the payslip reverses the recorded payment and reopens the adjustment
        payslip.action_cancel()
        self.assertFalse(payslip.is_attachment_paid)
        self.assertEqual(adjustment.paid_amount, 0.0)
        self.assertEqual(adjustment.state, 'running')

    def test_salary_rule_adjustment_and_draft_payslip_recompute(self):
        self.employee_salary_attachment.action_cancel()
        bonus_rule = self.env['employee.salary.rule'].create({
            'name': 'Special Bonus',
            'code': 'SP_BONUS',
            'sequence': 15,
            'category_id': self.env.ref(
                'cyllo_payroll_management.employee_salary_rule_category_allowance'
            ).id,
            'available_in_adjustments': True,
            'condition_select': 'python',
            'condition_python': 'result = inputs.SP_BONUS',
            'amount_select': 'code',
            'amount_python_compute': 'result = inputs.SP_BONUS',
        })
        self.salary_structure.write({
            'employee_salary_rule_ids': [(4, bonus_rule.id)],
        })

        payslip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.salary_structure.id,
            'start_date': '2026-08-01',
            'to_date': '2026-08-31',
        })
        payslip.action_compute_sheet()
        self.assertEqual(payslip.state, 'draft')
        self.assertFalse(
            payslip.employee_payslip_line_ids.filtered(lambda l: l.employee_salary_rule_id == bonus_rule)
        )

        # Creating a rule-based adjustment automatically recomputes the waiting payslip
        adj = self.env['employee.salary.attachment'].create({
            'employee_id': self.employee_01.id,
            'description': 'Q3 Special Bonus',
            'salary_rule_id': bonus_rule.id,
            'is_recurring': False,
            'start_date': '2026-08-01',
            'month_amount': 400.0,
        })
        self.assertIn(adj, self.employee_01.salary_attachment_ids)
        self.assertIn(adj, payslip.salary_attachment_ids)
        bonus_line = payslip.employee_payslip_line_ids.filtered(
            lambda l: l.employee_salary_rule_id == bonus_rule
        )
        self.assertEqual(len(bonus_line), 1)
        self.assertEqual(bonus_line.total, 400.0)

        # Updating the adjustment updates the payslip line automatically
        adj.month_amount = 650.0
        bonus_line = payslip.employee_payslip_line_ids.filtered(
            lambda l: l.employee_salary_rule_id == bonus_rule
        )
        self.assertEqual(bonus_line.total, 650.0)

        # Confirming records paid_amount and populates report even without an input type
        payslip.action_create_entry()
        self.assertEqual(adj.paid_amount, 650.0)
        self.assertEqual(adj.state, 'completed')

        self.env.flush_all()
        report_lines = self.env['salary.attachment.report'].search([
            ('payslip_id', '=', payslip.id),
            ('salary_rule_id', '=', bonus_rule.id),
        ])
        self.assertEqual(len(report_lines), 1)
        self.assertEqual(report_lines.amount, 650.0)

        # Cancelling reverses the rule-only adjustment cleanly
        payslip.action_cancel()
        self.assertEqual(adj.paid_amount, 0.0)
        self.assertEqual(adj.state, 'running')
