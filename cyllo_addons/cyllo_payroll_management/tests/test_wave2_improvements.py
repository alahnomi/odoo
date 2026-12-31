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
from unittest.mock import patch
from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.tests.common import tagged
from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)


class TestPayrollWave2Improvements(TestPayrollManagementBase):
    """Tests for Wave 2 offboarding automation, departure reversal, and multi-bank splits."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account_expense = cls.env['account.account'].create({
            'name': 'Wave 2 Salary Expense',
            'code': 'SALEXP2',
            'account_type': 'expense',
        })
        cls.net_rule.write({
            'account_debit_id': cls.account_expense.id,
            'account_credit_id': cls.account_net.id,
        })
        cls.w2_structure = cls.env['employee.salary.structure'].create({
            'name': 'Wave 2 Balanced Structure',
            'type_id': cls.structure_type.id,
            'code': 'W2BAL',
            'parent_id': False,
            'employee_salary_rule_ids': [Command.set([cls.net_rule.id])],
        })

    def test_offboarding_archives_user_clears_links_and_reverses_departure(self):
        """Offboarding archives user, clears subordinate/coach links, closes contract, and reverses cleanly."""
        departing_user = self.env['res.users'].create({
            'name': 'Departing User',
            'login': 'departing_user_w2@example.com',
            'email': 'departing_user_w2@example.com',
        })
        departing_emp = self.env['hr.employee'].create({
            'name': 'Departing Manager',
            'user_id': departing_user.id,
            'department_id': self.department.id,
        })
        today = fields.Date.today()
        departing_emp.version_id.write({
            'name': 'Departing Contract',
            'contract_date_start': today - relativedelta(years=1),
            'payroll_state': 'open',
            'wage': 4000.0,
            'employee_salary_structure_id': self.w2_structure.id,
        })
        future_version = self.env['hr.version'].create({
            'employee_id': departing_emp.id,
            'date_version': today + relativedelta(days=15),
            'payroll_state': 'draft',
            'wage': 4500.0,
        })

        subordinate = self.env['hr.employee'].create({
            'name': 'Direct Report',
            'parent_id': departing_emp.id,
            'coach_id': departing_emp.id,
        })

        resignation = self.env['employee.resignation'].create({
            'employee_id': departing_emp.id,
            'contract_id': departing_emp.version_id.id,
            'department_id': self.department.id,
            'resignation_type_id': self.resignation_type.id,
            'reason': 'Career move',
            'notice_period': 0,
        })
        resignation.action_approve_request()
        resignation.leaving_date = today

        self.env['hr.employee'].update_employee_state()

        self.assertFalse(departing_emp.active)
        self.assertFalse(departing_user.active)
        self.assertFalse(subordinate.parent_id)
        self.assertFalse(subordinate.coach_id)
        self.assertEqual(departing_emp.version_id.payroll_state, 'close')
        self.assertEqual(departing_emp.version_id.contract_date_end, today)
        self.assertEqual(future_version.payroll_state, 'cancel')

        # Now reverse departure
        resignation.action_reverse_departure()
        self.assertEqual(resignation.state, 'cancel')
        self.assertTrue(departing_emp.active)
        self.assertFalse(departing_emp.is_resigned)
        self.assertTrue(departing_user.active)
        self.assertEqual(departing_emp.version_id.payroll_state, 'open')
        self.assertFalse(departing_emp.version_id.contract_date_end)

    def test_multi_bank_split_payout_lines_fixed_and_percentage(self):
        """Payslip accounting splits NET payable lines across employee bank allocations."""
        partner = self.employee_01.work_contact_id or self.env['res.partner'].create({
            'name': self.employee_01.name,
        })
        self.employee_01.work_contact_id = partner
        bank_1 = self.env['res.partner.bank'].create({
            'account_number': 'IBAN-SPLIT-001',
            'partner_id': partner.id,
            'allow_out_payment': True,
        })
        bank_2 = self.env['res.partner.bank'].create({
            'account_number': 'IBAN-SPLIT-002',
            'partner_id': partner.id,
            'allow_out_payment': True,
        })
        self.employee_01.bank_account_ids = [Command.set([bank_1.id, bank_2.id])]
        self.employee_01.salary_distribution = {
            str(bank_1.id): {'amount': 1500.0, 'amount_is_percentage': False, 'sequence': 1},
            str(bank_2.id): {'amount': 100.0, 'amount_is_percentage': True, 'sequence': 2},
        }
        self.contract_01.employee_salary_structure_id = self.w2_structure.id

        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.w2_structure.id,
            'start_date': '2024-10-01',
            'to_date': '2024-10-31',
        })
        slip.action_compute_sheet()
        slip.action_create_entry()

        net_credit_lines = slip.account_move_id.line_ids.filtered(
            lambda l: l.account_id == self.account_net and l.credit > 0
        )
        self.assertEqual(len(net_credit_lines), 2)
        amounts_by_name = {l.name: l.credit for l in net_credit_lines}
        self.assertEqual(amounts_by_name.get('Net Salary (IBAN-SPLIT-001)'), 1500.0)
        self.assertEqual(amounts_by_name.get('Net Salary (IBAN-SPLIT-002)'), 3500.0)

        action = slip.action_register_payment()
        self.assertEqual(slip.account_move_id.state, 'posted')
        self.assertEqual(action.get('res_model'), 'account.payment.register')


@tagged('post_install', '-at_install')
class TestPayrollWave2Documents(TestPayrollManagementBase):
    """Tests for archiving payroll & resignation PDFs into Cyllo Documents."""

    def test_payslip_and_resignation_archive_to_document_workspace(self):
        if 'document.file' not in self.env or 'document.workspace' not in self.env:
            return
        partner = self.employee_01.work_contact_id or self.env['res.partner'].create({
            'name': self.employee_01.name,
        })
        self.employee_01.work_contact_id = partner

        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'structure_id': self.salary_structure.id,
            'start_date': '2024-11-01',
            'to_date': '2024-11-30',
            'state': 'done',
        })
        with patch.object(
            type(self.env['ir.actions.report']),
            '_render_qweb_pdf',
            return_value=(b'%PDF-1.4\n%test', 'pdf'),
        ):
            slip.action_paid()
            self.resignation.action_approve_request()

        docs = self.env['document.file'].search([
            ('partner_id', '=', partner.id),
            ('extension', '=', 'pdf'),
        ])
        doc_names = docs.mapped('name')
        self.assertTrue(any(slip.reference in name for name in doc_names))
        self.assertTrue(any(self.resignation.reference in name for name in doc_names))
