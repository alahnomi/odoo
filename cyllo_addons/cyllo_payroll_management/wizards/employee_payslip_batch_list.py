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
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EmployeePayslipBatchList(models.Model):
    """Wizard to filter employees by pay structure and department
    before generating batch payslips."""
    _name = 'employee.payslip.batch.list'
    _description = 'Employee Payslip Batch List'

    @api.model
    def _default_batch_payslip_id(self):
        if self.env.context.get('active_model') == 'employee.payslip.batch':
            return self.env.context.get('active_id')
        return False

    batch_payslip_id = fields.Many2one(
        'employee.payslip.batch',
        string='Payslip Reference',
        default=_default_batch_payslip_id,
        help="Select the payslip run to which this wizard is associated.",
    )
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    available_employee_ids = fields.Many2many(
        'hr.employee',
        compute='_compute_available_employee_ids',
        string='Available Employees',
    )
    employee_ids = fields.Many2many(
        'hr.employee',
        'hr_employee_group_rel',
        'payslip_id',
        'employee_id',
        'Employees',
        readonly=False,
        domain="[('id', 'in', available_employee_ids)]",
        default=lambda self: self._get_employee_ids(),
        compute='_compute_employee_ids',
        store=True,
        help="Select the employees associated with this payslip.",
    )
    department_id = fields.Many2one(
        'hr.department',
        help='Set a specific department if you wish to filter employees from this '
             'department (and sub departments).',
    )
    structure_id = fields.Many2one(
        'employee.salary.structure',
        string='Pay Structure',
        help='Set a specific pay structure to filter employees matching this structure and '
             'generate payslips with it. Leave empty to include all employees using their '
             'contract configuration.',
    )

    def _get_batch_record(self):
        """Return the linked employee.payslip.batch record, if any."""
        batch = self.batch_payslip_id if self else self.env['employee.payslip.batch']
        if not batch and self.env.context.get('active_id') and self.env.context.get('active_model') in (False, 'employee.payslip.batch'):
            batch = self.env['employee.payslip.batch'].browse(self.env.context['active_id']).exists()
        return batch

    def _get_batch_period_and_company(self):
        """Return (start_date, end_date, company) from the linked batch."""
        batch = self._get_batch_record()
        company = (self.company_id if self else False) or batch.company_id or self.env.company
        return batch.start_date, batch.end_date, company

    def _get_valid_employees(self, department=False, structure=False):
        """Return active employees with a running contract matching filters."""
        start_date, end_date, company = self._get_batch_period_and_company()
        batch = self._get_batch_record()
        return batch._get_valid_employees(
            start_date=start_date,
            end_date=end_date,
            department=department,
            structure=structure,
            company=company,
        )

    @api.depends('batch_payslip_id', 'batch_payslip_id.start_date', 'batch_payslip_id.end_date', 'company_id')
    def _compute_available_employee_ids(self):
        """Compute employees eligible for this payslip batch."""
        for record in self:
            record.available_employee_ids = record._get_valid_employees()

    def _get_employee_ids(self):
        """Return eligible employee records with a valid contract and salary structure."""
        return self._get_valid_employees()

    @api.depends(
        'department_id',
        'structure_id',
        'batch_payslip_id',
        'batch_payslip_id.start_date',
        'batch_payslip_id.end_date',
        'company_id',
    )
    def _compute_employee_ids(self):
        """Compute eligible employees for this batch, filtered by department and structure."""
        for record in self:
            record.employee_ids = record._get_valid_employees(
                department=record.department_id,
                structure=record.structure_id,
            )

    def action_continue(self):
        """Open the filtered employees search view for selecting employees."""
        self.ensure_one()
        batch = self._get_batch_record()
        start_date, end_date, company = self._get_batch_period_and_company()
        employees = self._get_valid_employees(
            department=self.department_id,
            structure=self.structure_id,
        )
        tree_view = self.env.ref('cyllo_payroll_management.view_hr_employee_batch_payslip_list')
        search_view = self.env.ref('hr.view_employee_filter')
        return {
            'name': _('Select Employees'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.employee',
            'view_mode': 'list,kanban,form',
            'views': [(tree_view.id, 'list'), (False, 'kanban'), (False, 'form')],
            'search_view_id': [search_view.id, 'search'],
            'domain': [('id', 'in', employees.ids)],
            'context': {
                'lang': self.env.context.get('lang'),
                'tz': self.env.context.get('tz'),
                'uid': self.env.context.get('uid'),
                'allowed_company_ids': self.env.context.get('allowed_company_ids'),
                'from_payslip_batch_wizard': True,
                'payslip_batch_id': batch.id if batch else False,
                'payslip_structure_id': self.structure_id.id if self.structure_id else False,
                'payslip_department_id': self.department_id.id if self.department_id else False,
                'payslip_start_date': fields.Date.to_string(start_date) if start_date else False,
                'payslip_end_date': fields.Date.to_string(end_date) if end_date else False,
                'payslip_company_id': company.id if company else False,
            },
            'target': 'current',
        }

    def action_compute_sheet(self):
        """Generate payslips for selected employees."""
        self.ensure_one()
        batch_data = self._get_batch_record()
        if not batch_data:
            raise UserError(_("No active batch found."))
        if not self.employee_ids:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))
        from_date, to_date, _company = self._get_batch_period_and_company()
        batch_data._generate_payslips_for_employees(
            self.employee_ids,
            from_date,
            to_date,
            structure=self.structure_id,
            department=self.department_id,
        )
        return {'type': 'ir.actions.act_window_close'}
