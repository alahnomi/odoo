# -*- coding: utf-8 -*-
from odoo import Command
from odoo.tests import tagged

from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)


@tagged('post_install', '-at_install', 'commission_payslip')
class TestCommissionPayslip(TestPayrollManagementBase):
    """A commission paid through a payslip must not be payable a second time."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        account = cls.env['account.account'].create({
            'name': 'Salary Expense Account', 'code': 'SALEXP1',
            'account_type': 'expense',
        })
        cls.net_rule.write({
            'account_debit_id': account.id,
            'account_credit_id': cls.account_net.id,
        })
        structure = cls.env['employee.salary.structure'].create({
            'name': 'Commission Structure', 'code': 'COMM', 'parent_id': False,
            'type_id': cls.structure_type.id,
            'employee_salary_rule_ids': [Command.set([
                cls.env.ref('cyllo_payroll_management.employee_salary_rule_commission').id,
                cls.net_rule.id,
            ])],
        })
        cls.contract_01.employee_salary_structure_id = structure.id
        partner = cls.employee_01.work_contact_id
        bank = cls.env['res.partner.bank'].create({
            'account_number': 'US991234567890', 'partner_id': partner.id,
            'allow_out_payment': True,
        })
        cls.employee_01.bank_account_ids = [Command.set([bank.id])]
        user = cls.env['res.users'].create({
            'name': 'Sales John', 'login': 'commission_john',
        })
        cls.employee_01.user_id = user
        plan = cls.env['commission.plan'].create({
            'name': 'Test Plan', 'user_type': 'person',
            'type_id': cls.env['commission.type'].create(
                {'name': 'Test Type', 'type': 'sale'}).id,
            'user_ids': [Command.create({
                'user_id': user.id, 'date_from': '2026-01-01', 'date_to': '2026-12-31'})],
        })
        plan.state = 'approved'
        cls.reports = cls.env['commission.report'].create([{
            'plan_id': plan.id, 'user_id': user.id,
            'commission_amount': amount, 'report_to_payslip': True,
        } for amount in (300.0, 200.0)])

    def _payslip(self):
        slip = self.env['employee.payslip'].create({
            'employee_id': self.employee_01.id,
            'contract_id': self.contract_01.id,
            'payslip_name': 'Commission Slip',
        })
        slip.action_compute_sheet()
        return slip

    def test_paid_commission_is_not_paid_again(self):
        slip = self._payslip()
        inputs = slip.employee_payslip_input_ids.filtered(lambda l: l.code == 'COMMISSION')
        self.assertEqual(sum(inputs.mapped('amount')), 500.0)
        slip.action_compute_sheet()  # computing again must not double the inputs
        inputs = slip.employee_payslip_input_ids.filtered(lambda l: l.code == 'COMMISSION')
        self.assertEqual(sum(inputs.mapped('amount')), 500.0)

        slip.action_validate()
        self.assertEqual(slip.state, 'done')
        self.assertEqual(self.reports.mapped('paysliped_amount'), [300.0, 200.0])
        self.assertEqual(self.reports.mapped('remaining_amount'), [0.0, 0.0])

        self.reports.report_to_payslip = True
        again = self._payslip()
        self.assertFalse(again.employee_payslip_input_ids.filtered(
            lambda l: l.code == 'COMMISSION'))

        self.reports.report_to_payslip = False
        slip.action_set_draft()
        slip.action_compute_sheet()
        inputs = slip.employee_payslip_input_ids.filtered(lambda l: l.code == 'COMMISSION')
        self.assertEqual(sum(inputs.mapped('amount')), 500.0)

        slip.action_cancel()
        self.assertEqual(self.reports.mapped('report_to_payslip'), [True, True])
        self.assertEqual(self.reports.mapped('remaining_amount'), [300.0, 200.0])
