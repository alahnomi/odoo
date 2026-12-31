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

from odoo.exceptions import UserError
from odoo.addons.cyllo_payroll_management.tests.common import \
    TestPayrollManagementBase

_logger = logging.getLogger(__name__)


class TestEmployeePayslipBatchList(TestPayrollManagementBase):
    """Test for employee batch list"""

    def test_compute_employee_ids(self):
        _logger.info('Test for compute employee ids')
        self.employee_01.department_id = self.department.id
        no_contract_emp = self.env['hr.employee'].create({
            'name': 'No Contract Employee',
            'department_id': self.department.id,
        })
        no_struct_emp = self.env['hr.employee'].create({
            'name': 'No Structure Employee',
            'department_id': self.department.id,
        })
        no_struct_emp.version_id.write({
            'contract_date_start': '2018-01-01',
            'payroll_state': 'open',
            'wage': 3000,
        })
        self.batch_list = self.env['employee.payslip.batch.list'].create({
            'batch_payslip_id': self.employee_batch.id,
            'department_id': self.department.id,
            'structure_id': self.salary_structure.id
        })
        self.batch_list._compute_employee_ids()
        self.assertIn(self.employee_01, self.batch_list.employee_ids)
        self.assertNotIn(no_contract_emp, self.batch_list.employee_ids)
        self.assertNotIn(no_struct_emp, self.batch_list.employee_ids)
        self.assertIn(self.employee_01, self.batch_list.available_employee_ids)
        self.assertNotIn(no_contract_emp, self.batch_list.available_employee_ids)
        self.assertNotIn(no_struct_emp, self.batch_list.available_employee_ids)
        _logger.info('Test success for compute employee ids')

    def test_get_employee_ids(self):
        _logger.info('Test for employee ids')
        self.batch_list_01 = self.env['employee.payslip.batch.list'].create({
            'batch_payslip_id': self.employee_batch.id,
        })
        self.employees = self.batch_list_01._get_employee_ids()
        self.assertTrue(self.employees)
        _logger.info('Test success for employee ids')

    def test_action_compute_sheet_without_batch_raises(self):
        _logger.info('Test for compute sheet without batch')
        with self.assertRaises(UserError) as UE:
            batch_list = self.env['employee.payslip.batch.list'].create({})
            batch_list.action_compute_sheet()
        self.assertEqual(UE.exception.args[0], 'No active batch found.')

    def test_action_continue_filters_employees_and_generates_payslips(self):
        _logger.info('Test action_continue and action_generate_batch_payslips')
        self.employee_01.department_id = self.department.id
        child_dept = self.env['hr.department'].create({
            'name': 'Backend Team',
            'parent_id': self.department.id,
        })
        other_dept = self.env['hr.department'].create({
            'name': 'Sales',
        })

        emp_child = self.env['hr.employee'].create({
            'name': 'Child Dept Employee',
            'department_id': child_dept.id,
        })
        emp_child.version_id.write({
            'contract_date_start': '2020-01-01',
            'payroll_state': 'open',
            'wage': 4000,
            'employee_salary_structure_id': self.salary_structure.id,
        })

        emp_other_dept = self.env['hr.employee'].create({
            'name': 'Other Dept Employee',
            'department_id': other_dept.id,
        })
        emp_other_dept.version_id.write({
            'contract_date_start': '2020-01-01',
            'payroll_state': 'open',
            'wage': 4000,
            'employee_salary_structure_id': self.salary_structure.id,
        })

        emp_other_struct = self.env['hr.employee'].create({
            'name': 'Other Structure Employee',
            'department_id': self.department.id,
        })
        emp_other_struct.version_id.write({
            'contract_date_start': '2020-01-01',
            'payroll_state': 'open',
            'wage': 4000,
            'employee_salary_structure_id': self.salary_structure_01.id,
        })

        emp_expired = self.env['hr.employee'].create({
            'name': 'Expired Contract Employee',
            'department_id': self.department.id,
        })
        emp_expired.version_id.write({
            'contract_date_start': '2020-01-01',
            'contract_date_end': '2024-03-15',
            'payroll_state': 'open',
            'wage': 4000,
            'employee_salary_structure_id': self.salary_structure.id,
        })

        wizard = self.env['employee.payslip.batch.list'].create({
            'batch_payslip_id': self.employee_batch.id,
            'department_id': self.department.id,
            'structure_id': self.salary_structure.id,
        })
        action = wizard.action_continue()
        self.assertEqual(action['res_model'], 'hr.employee')
        self.assertEqual(action['view_mode'], 'list,kanban,form')
        self.assertEqual(
            action['search_view_id'],
            [self.env.ref('hr.view_employee_filter').id, 'search'],
        )
        filtered_employees = self.env['hr.employee'].search(action['domain'])
        self.assertIn(self.employee_01, filtered_employees)
        self.assertIn(emp_child, filtered_employees)
        self.assertNotIn(emp_other_dept, filtered_employees)
        self.assertNotIn(emp_other_struct, filtered_employees)
        self.assertNotIn(emp_expired, filtered_employees)

        # Without pay structure filter, employees with any structure are included
        wizard_no_struct = self.env['employee.payslip.batch.list'].create({
            'batch_payslip_id': self.employee_batch.id,
            'department_id': self.department.id,
        })
        action_no_struct = wizard_no_struct.action_continue()
        filtered_no_struct = self.env['hr.employee'].search(action_no_struct['domain'])
        self.assertIn(emp_other_struct, filtered_no_struct)

        # Generate payslips from the filtered employee selection
        result_action = (self.employee_01 | emp_child).with_context(
            **action['context']
        ).action_generate_batch_payslips()
        self.assertEqual(result_action['res_model'], 'employee.payslip.batch')
        self.assertEqual(result_action['res_id'], self.employee_batch.id)
        self.assertEqual(self.employee_batch.state, 'confirm')
        self.assertEqual(
            self.employee_batch.employee_payslip_ids.mapped('employee_id'),
            self.employee_01 | emp_child,
        )
        self.assertEqual(
            set(self.employee_batch.employee_payslip_ids.mapped('structure_id').ids),
            {self.salary_structure.id},
        )
