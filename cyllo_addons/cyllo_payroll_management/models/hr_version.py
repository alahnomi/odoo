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
from datetime import timedelta


from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PayrollHrVersion(models.Model):
    """Payroll extensions to the employee contract.

    Odoo 19 removed `hr.contract` (and the `hr_contract` /
    `hr_work_entry_contract` modules): a contract is now an `hr.version`
    record, defined by `hr` itself, and `hr.employee` delegates to its current
    one through `_inherits = {'hr.version': 'version_id'}`.
    """
    _inherit = 'hr.version'

    # 19 also dropped the contract STATE MACHINE: hr.version has no `state`
    # and no `kanban_state`, because "currently under contract" is derived
    # from contract_date_start/contract_date_end (`is_in_contract`, which is
    # neither stored nor searchable). Payroll here needs a real, searchable
    # lifecycle -- which payslips may be generated, which advances/gratuity
    # count -- and a training period that is a state of its own, so the
    # selection this module used to extend is now owned by this module.
    payroll_state = fields.Selection([
        ('draft', 'New'),
        ('training', 'Training Period'),
        ('open', 'Running'),
        ('close', 'Expired'),
        ('cancel', 'Cancelled'),
    ], string='Payroll Status', default='draft', copy=False, index=True,
        tracking=True, help="Payroll lifecycle of this contract version.")

    employee_salary_structure_id = fields.Many2one('employee.salary.structure', string='Salary Structure',
                                                   domain="[('country_id', '=', company_country_id),('type_id','=',structure_type_id)]",
                                                   help="To select salary structure applicable for this employee")
    yearly_wage = fields.Float(string='Yearly Cost', help='To get the yearly cost',
                               compute='_compute_yearly_wage', store=True)
    training_date_from = fields.Date(string='Training Start Date', help="Employee training period start date")
    training_date_to = fields.Date(string='Training End Date', help="Employee training period end date")
    wage_type = fields.Selection([('monthly', 'Monthly Fixed Wage'), ('hourly', 'Hourly Wage')])
    default_schedule_pay = fields.Selection(related='employee_salary_structure_id.schedule_pay',
                                            string='Scheduled Pay', index=True,
                                            help="Defines the frequency of the wage payment.")
    is_approved = fields.Boolean(default=False, help='To check the contract is approved or not')
    hourly_wage = fields.Monetary('Hourly Wage', digits=(16, 2), default=0, required=True, tracking=True,
                                  help="Employee's hourly gross wage.")
    trainee = fields.Boolean(string="Trainee", help="This employee can have a training period if this field is checked")
    house_rent = fields.Monetary(string='HRA', help="House rent allowance of the employee")
    travel_allowance = fields.Monetary(help="Travel allowance for the employee")
    dearness_allowance = fields.Monetary(help="The dearness allowance for the employee")
    meal_allowance = fields.Monetary(help="The meal allowance for the employees")
    medical_allowance = fields.Monetary(help="The medical allowance for the employees")
    other_allowance = fields.Monetary(help="The other allowance for employees")
    employee_training_period_id = fields.Many2one('employee.training.period', readonly=True,
                                                  help="Employee training period data")
    half_time_off_ids = fields.Many2many('hr.leave', help="Time off related to this employee")

    @api.depends('wage')
    def _compute_yearly_wage(self):
        """To calculate the yearly wage based on working days"""
        for version in self.filtered(lambda x: x.wage):
            version.yearly_wage = version.wage * 12

    @api.constrains('training_date_from', 'training_date_to')
    def _check_training_date_order(self):
        """To Check the training dates are valid"""
        for record in self:
            if record.training_date_from and record.training_date_to and \
                    record.training_date_from > record.training_date_to:
                raise ValidationError(_("Training Start date must be before Training end date."))

    @api.onchange('structure_type_id')
    def _onchange_structure_type_id(self):
        """This function is used to set the structure field to false while changing the structure type"""
        self.employee_salary_structure_id = False

    def _create_training_period(self, employee_id, date_from, date_to):
        """Create the employee.training.period record backing a trainee contract."""
        return self.env['employee.training.period'].sudo().create({
            'employee_id': employee_id,
            'start_date': date_from,
            'end_date': date_to,
        })

    @api.model_create_multi
    def create(self, vals_list):
        """Function for create a record based on training details of an employee in a model"""
        for rec in vals_list:
            if rec.get('trainee'):
                training_details = self._create_training_period(
                    rec.get('employee_id'), rec.get('training_date_from'),
                    rec.get('training_date_to'))
                rec['employee_training_period_id'] = training_details.id
                rec['payroll_state'] = 'training'
        return super().create(vals_list)

    def write(self, vals):
        """Open a training period when a version is flagged as trainee.

        In 17 this lived in a module-level `custom_write` that was assigned
        over `HrContract.write` -- a verbatim copy of core's own write, which
        additionally split time off whenever a contract moved to 'open'. That
        whole mechanism is gone in 19: there is no contract state to move, and
        `hr_work_entry_holidays` no longer overrides write at all. Leave /
        calendar consistency is now core's job, through
        `hr.leave._check_contracts` and `_compute_resource_calendar_id`, so
        only the trainee bookkeeping below remains ours.
        """
        if vals.get('trainee'):
            for version in self:
                training_details = self._create_training_period(
                    vals.get('employee_id') or version.employee_id.id,
                    vals.get('training_date_from') or version.training_date_from,
                    vals.get('training_date_to') or version.training_date_to)
                version.employee_training_period_id = training_details.id
            vals = dict(vals, payroll_state='training')
        return super().write(vals)

    def get_all_structures(self):
        """ @return: the structures linked to the given versions, ordered by hierarchy (parent=False first,then
        first level children and so on) and without duplicate"""
        structures = self.mapped('employee_salary_structure_id')
        if not structures:
            return []
        return list(set(structures._get_parent_structure().ids))

    def action_approve_contract(self):
        """The button is used to approve the contract after ending the training period,
        it will move to the open state, that means the contract is running"""
        for version in self:
            if not version.training_date_from or not version.training_date_to:
                raise ValidationError(_("Please add the Training Start Date and End Date"))
            version.is_approved = True
            if version.payroll_state == 'training':
                # 19's date_start/date_end are COMPUTED from date_version and
                # the contract dates, so the writable pair is
                # contract_date_start / contract_date_end.
                version.write({
                    'payroll_state': 'open',
                    'contract_date_start': version.training_date_to + timedelta(days=1),
                    'contract_date_end': False,
                })
            else:
                version.payroll_state = 'open'
            version.employee_training_period_id.state = 'done'
