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

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)


class TestPayrollWave1Improvements(TestPayrollManagementBase):
    """Tests for Wave 1 payroll, accounting, warning, and offboarding fixes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account_expense = cls.env['account.account'].create({
            'name': 'Salary Expense Account',
            'code': 'SALEXP1',
            'account_type': 'expense',
        })
        cls.net_rule.write({
            'account_debit_id': cls.account_expense.id,
            'account_credit_id': cls.account_net.id,
        })
        cls.test_structure = cls.env['employee.salary.structure'].create({
            'name': 'Wave 1 Balanced Structure',
            'type_id': cls.structure_type.id,
            'code': 'W1BAL',
            'parent_id': False,
            'employee_salary_rule_ids': [Command.set([cls.net_rule.id])],
        })
        cls.contract_01.employee_salary_structure_id = cls.test_structure.id
        cls.partner_01 = cls.employee_01.work_contact_id or cls.env['res.partner'].create({
            'name': cls.employee_01.name,
        })
        cls.employee_01.work_contact_id = cls.partner_01
        cls.bank_acc_01 = cls.env['res.partner.bank'].create({
            'account_number': 'US991234567890',
            'partner_id': cls.partner_01.id,
            'allow_out_payment': True,
        })
        cls.employee_01.bank_account_ids = [Command.set([cls.bank_acc_01.id])]

    def test_credit_note_default_and_ytd_summation_with_paid_and_null(self):
        """YTD payslip sum includes paid slips and handles NULL credit_note safely."""
        ytd_rule = self.env['employee.salary.rule'].create({
            'name': 'YTD Basic Sum',
            'sequence': 120,
            'code': 'YTDSUM',
            'category_id': self.env.ref(
                'cyllo_payroll_management.employee_salary_rule_category_allowance'
            ).id,
            'amount_select': 'code',
            'amount_python_compute': (
                "result = payslip.sum('NET', '2024-01-01', '2024-12-31')"
            ),
        })
        ytd_struct = self.env['employee.salary.structure'].create({
            'name': 'YTD Test Structure',
            'type_id': self.structure_type.id,
            'code': 'YTD',
            'parent_id': False,
            'employee_salary_rule_ids': [Command.set([self.net_rule.id, ytd_rule.id])],
        })
        self.contract_01.employee_salary_structure_id = ytd_struct.id

        jan_slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': ytd_struct.id,
            'start_date': '2024-01-01',
            'to_date': '2024-01-31',
        })
        self.assertFalse(jan_slip.credit_note)
        jan_slip.action_compute_sheet()
        jan_slip.action_create_entry()
        jan_slip.action_paid()

        # Simulate legacy rows where credit_note remained SQL NULL
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE employee_payslip SET credit_note = NULL WHERE id = %s",
            (jan_slip.id,),
        )
        jan_slip.invalidate_recordset(['credit_note'])

        feb_slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': ytd_struct.id,
            'start_date': '2024-02-01',
            'to_date': '2024-02-29',
        })
        feb_slip.action_compute_sheet()
        ytd_line = feb_slip.employee_payslip_line_ids.filtered(lambda l: l.code == 'YTDSUM')
        self.assertEqual(ytd_line.total, 5000.0)

    def test_action_register_payment_posts_move_via_action_post(self):
        """Registering payment on a computed payslip posts its move cleanly."""
        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.test_structure.id,
            'start_date': '2024-05-01',
            'to_date': '2024-05-31',
        })
        slip.action_compute_sheet()
        slip.action_create_entry()
        self.assertEqual(slip.account_move_id.state, 'draft')

        action = slip.action_register_payment()
        self.assertEqual(slip.account_move_id.state, 'posted')
        self.assertNotEqual(slip.account_move_id.name, '/')
        self.assertEqual(action.get('res_model'), 'account.payment.register')
        self.assertTrue(action.get('context', {}).get('active_ids'))

    def test_action_register_payment_rejects_empty_move(self):
        """Registering payment on an uncomputed empty move raises a clear UserError."""
        empty_slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.test_structure.id,
            'start_date': '2024-06-01',
            'to_date': '2024-06-30',
        })
        empty_slip.action_create_entry()
        with self.assertRaises(UserError):
            empty_slip.action_register_payment()

    def test_batch_action_register_payment_posts_move_via_action_post(self):
        """Batch payment registration posts the batch journal entry via action_post()."""
        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.test_structure.id,
            'start_date': '2024-07-01',
            'to_date': '2024-07-31',
        })
        slip.action_compute_sheet()
        batch = self.env['employee.payslip.batch'].create({
            'name': 'July 2024 Batch',
            'start_date': '2024-07-01',
            'is_batch_payslip': True,
            'employee_payslip_ids': [Command.set([slip.id])],
        })
        batch.action_validate()
        self.assertEqual(slip.account_move_id.state, 'draft')

        action = batch.action_register_payment()
        self.assertEqual(slip.account_move_id.state, 'posted')
        self.assertEqual(action.get('res_model'), 'account.payment.register')

    def test_expense_settlement_and_cancellation_lifecycle(self):
        """Payslip confirmation/payment transitions linked expenses and cancellation releases them."""
        expense = self.env['hr.expense'].create({
            'name': 'Travel Reimbursement',
            'employee_id': self.employee_01.id,
            'product_id': self.env.ref('hr_expense.expense_product_gift').id,
            'total_amount': 125.0,
        })
        expense.approval_state = 'approved'
        expense.action_report_to_payslip()
        self.assertEqual(expense.state, 'approved')

        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.salary_structure.id,
            'start_date': '2024-08-01',
            'to_date': '2024-08-31',
        })
        slip.action_compute_sheet()
        self.assertIn(expense, slip.expense_sheet_ids)
        self.assertEqual(expense.payslip_id, slip)

        slip.action_create_entry()
        self.assertEqual(expense.state, 'posted')

        slip.action_paid()
        self.assertEqual(expense.state, 'paid')

        # Cancellation releases the expense back to approved for future payroll
        slip.action_cancel()
        self.assertFalse(expense.payslip_id)
        self.assertEqual(expense.state, 'approved')

    def test_preflight_warnings_detect_bank_conflicts_and_open_attendance(self):
        """Pre-flight warnings surface missing bank, open attendance, and zero net."""
        self.employee_01.bank_account_ids = [Command.clear()]
        self.env['hr.attendance'].create({
            'employee_id': self.employee_01.id,
            'check_in': datetime.datetime(2024, 9, 5, 9, 0, 0),
            'check_out': False,
        })
        zero_net_rule = self.env['employee.salary.rule'].create({
            'name': 'Zero Net',
            'sequence': 100,
            'amount_select': 'fix',
            'amount_fix': 0.0,
            'code': 'NET',
            'category_id': self.env.ref(
                'cyllo_payroll_management.employee_salary_rule_category_net'
            ).id,
            'account_credit_id': self.account_net.id,
        })
        zero_struct = self.env['employee.salary.structure'].create({
            'name': 'Zero Structure',
            'type_id': self.structure_type.id,
            'code': 'ZERO',
            'parent_id': False,
            'employee_salary_rule_ids': [Command.set([zero_net_rule.id])],
        })
        self.contract_01.employee_salary_structure_id = zero_struct.id

        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': zero_struct.id,
            'start_date': '2024-09-01',
            'to_date': '2024-09-30',
        })
        slip.action_compute_sheet()
        warnings = slip.get_preflight_warnings()[slip.id]
        joined = '\n'.join(warnings)

        self.assertIn('No bank account is configured', joined)
        self.assertIn('open attendance check-in', joined)
        self.assertIn('zero or negative', joined)
        self.assertIn('No bank account is configured', slip.date_warning_message)

        batch = self.env['employee.payslip.batch'].create({
            'name': 'Sept 2024 Batch',
            'start_date': '2024-09-01',
            'is_batch_payslip': True,
            'employee_payslip_ids': [Command.set([slip.id])],
        })
        batch_warnings = batch.get_batch_preflight_warnings()
        self.assertEqual(len(batch_warnings), 1)
        self.assertEqual(batch_warnings[0][0], slip)

    def test_resignation_blocks_archive_when_advance_salary_is_open(self):
        """Open advance salary warns on resignation approval and blocks cron archival until cleared."""
        advance = self.env['hr.advance.salary'].create({
            'employee_id': self.employee_01.id,
            'amount': 1000.0,
            'deduction_type': 'fixed',
            'deduction_amount': 500.0,
        })
        advance.action_approve()
        advance.action_paid()

        resignation = self.env['employee.resignation'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'department_id': self.department.id,
            'resignation_type_id': self.resignation_type.id,
            'reason': 'Personal',
            'notice_period': 0,
        })
        resignation.action_approve_request()
        resignation.leaving_date = fields.Date.today()

        blockers = resignation._get_offboarding_blockers()
        self.assertTrue(any(advance.name in msg for msg in blockers))

        todo_activity = self.env['mail.activity'].search([
            ('res_model', '=', 'employee.resignation'),
            ('res_id', '=', resignation.id),
        ])
        self.assertTrue(todo_activity)

        # Archival must be blocked while advance remains open
        self.env['hr.employee'].update_employee_state()
        self.assertTrue(self.employee_01.active)

        # Once the advance is closed/settled, archival succeeds
        advance.state = 'closed'
        self.env['hr.employee'].update_employee_state()
        self.assertFalse(self.employee_01.active)
