# -*- coding: utf-8 -*-
from datetime import datetime

from odoo import Command, fields
from odoo.tests import Form, tagged

from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)


@tagged('post_install', '-at_install', 'salary_calculator')
class TestSalaryCalculator(TestPayrollManagementBase):
    """Hourly wage: the calculator pays the hours of the month so far."""

    def test_hourly_wage(self):
        gross = self.env['employee.salary.rule'].create({
            'name': 'Gross', 'code': 'GROSS', 'sequence': 100,
            'amount_select': 'code',
            'amount_python_compute': 'result = contract.wage',
            'category_id': self.env.ref(
                'cyllo_payroll_management.employee_salary_rule_category_allowance').id,
        })
        structure = self.env['employee.salary.structure'].create({
            'name': 'Hourly Structure', 'code': 'HOURLY', 'parent_id': False,
            'type_id': self.structure_type.id,
            'employee_salary_rule_ids': [Command.set(gross.ids)],
        })
        department = self.env['hr.department'].create({'name': 'Hourly Team'})
        self.employee_01.department_id = department
        contract = self.employee_01.version_id
        contract.write({'hourly_wage': 10.0, 'wage': 1234.0,
                        'employee_salary_structure_id': structure.id})
        today = fields.Date.today()
        hours = contract.resource_calendar_id.get_work_hours_count(
            datetime.combine(today.replace(day=1), datetime.min.time()),
            datetime.combine(today, datetime.max.time()))

        for calculation_type, field, record in (
                ('employee', 'employee_id', self.employee_01),
                ('department', 'department_id', department)):
            with Form(self.env['salary.calculator']) as form:
                form.struct_id = structure
                form.calculation_type = calculation_type
                setattr(form, field, record)
                self.assertEqual(form.gross_month, 1234.0, calculation_type)
                form.wage_type = 'hourly'
                self.assertEqual(form.gross_month, 10.0 * hours, calculation_type)
                form.wage_type = 'monthly'
                self.assertEqual(form.gross_month, 1234.0, calculation_type)
        self.assertEqual(contract.wage, 1234.0, 'the contract must not change')
