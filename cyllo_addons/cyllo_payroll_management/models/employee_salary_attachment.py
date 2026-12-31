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
from dateutil.relativedelta import relativedelta
from math import ceil

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount, format_date
from odoo.tools.date_utils import start_of


class EmployeeSalaryAttachment(models.Model):
    """Input for Payslip Adjustments: Handle per-payslip additions and deductions."""
    _name = 'employee.salary.attachment'
    _description = 'Employee Payslip Adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'description'

    def _get_attachment_domain(self):
        """Return domain restricting input types to those enabled for Payslip Adjustments."""
        return [('available_in_attachments', '=', True)]

    employee_id = fields.Many2one('hr.employee', required=True, help='Enter the name of employee or select one')
    description = fields.Char(
        string='Payslip Description',
        required=True,
        help='Description shown on the payslip',
    )
    salary_rule_id = fields.Many2one(
        'employee.salary.rule',
        string='Salary Rule',
        tracking=True,
        domain="[('available_in_adjustments', '=', True)]",
        ondelete='restrict',
        help='Salary rule applied for this payslip adjustment.',
    )
    rule_note = fields.Text(
        related='salary_rule_id.note',
        string='Rule Instructions',
        readonly=True,
    )
    employee_payslip_other_input_id = fields.Many2one(
        'employee.payslip.other.input',
        string='Type',
        tracking=True,
        domain="[('available_in_attachments', '=', True)]",
        ondelete='restrict',
        help='Legacy payslip adjustment input type',
    )
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 help='Select the company')
    currency_id = fields.Many2one(related='company_id.currency_id', help='Currency of company')
    start_date = fields.Date(
        string='Start Date',
        help='Adjustment applies to payslips on or after this date.',
        default=lambda self: start_of(fields.Date.today(), 'month'),
    )
    is_recurring = fields.Boolean(
        string='Repeat',
        default=True,
        tracking=True,
        help='If enabled, this adjustment repeats on each payslip until the chosen condition. '
             'If unchecked, it applies once on the next payslip.',
    )
    until_mode = fields.Selection(
        [
            ('end_of_contract', 'Until End of Contract'),
            ('specific_date', 'Until Specific Date'),
            ('total_amount', 'Until Total Amount'),
        ],
        string='Until',
        default='total_amount',
        required=True,
        tracking=True,
        help='Condition for stopping a repeating adjustment.',
    )
    end_date = fields.Date(
        string='End Date',
        help='End date for specific-date adjustments, or estimated completion date for total-amount adjustments.',
        compute='_compute_end_date',
        store=True,
        readonly=False,
    )
    attachment = fields.Binary(string='Document', help='Please add supporting document')
    attachment_name = fields.Char(help='This name is shown as attachment name')
    duration = fields.Selection(
        [
            ('one_time', 'One Time'),
            ('limited', 'Limited'),
            ('unlimited', 'Unlimited'),
        ],
        string='Duration',
        compute='_compute_duration',
        store=True,
        help='Derived mode: One Time, Limited (Total Amount), or Unlimited (End of Contract / Specific Date).',
    )
    no_end_date = fields.Boolean(
        string='No End Date',
        compute='_compute_no_end_date',
        inverse='_inverse_no_end_date',
        store=True,
        help='If enabled, the adjustment runs until the end of the contract without a fixed date or total limit.',
    )
    month_amount = fields.Monetary(
        string='Amount',
        required=True,
        tracking=True,
        help='Amount to apply on each matching payslip.',
    )
    total_amount = fields.Monetary(
        string='Total Amount',
        tracking=True,
        help='Cumulative total amount to be paid or deducted across payslips.',
    )
    is_total_amount = fields.Boolean(
        string='Total Amount Available',
        help='Total payment cap is enabled',
        compute='_compute_is_total_amount',
    )
    until_display = fields.Char(string='Until', compute='_compute_until_display')
    balance = fields.Monetary(compute='_compute_balance', store=True, help='Balance amount remaining')
    paid_amount = fields.Monetary(readonly=True, tracking=True, help='Total paid or deducted amount')
    active_amount = fields.Monetary(
        store=True,
        compute='_compute_active_amount',
        help='Amount to be applied on the next payslip',
    )
    state = fields.Selection(
        [('running', 'Running'), ('completed', 'Done'), ('cancelled', 'Cancelled')],
        string='Status',
        default='running',
        tracking=True,
        help='Status of payslip adjustment',
    )
    payslip_ids = fields.Many2many(
        'employee.payslip',
        'employee_payslip_employee_salary_attachment_rel',
        'employee_salary_attachment_id',
        'employee_payslip_id',
        string='Payslips',
        readonly=True,
        help='Payslips that include this payslip adjustment.',
    )
    payslip_count = fields.Integer(string='Payslips Count', compute='_compute_payslip_count')

    @api.model
    def _normalize_recurrence_vals(self, vals):
        """Translate legacy duration / no_end_date keys into is_recurring and until_mode."""
        vals = dict(vals)
        duration = vals.pop('duration', None)
        if duration == 'one_time':
            vals['is_recurring'] = False
        elif duration == 'limited':
            vals['is_recurring'] = True
            vals['until_mode'] = 'total_amount'
        elif duration == 'unlimited':
            vals['is_recurring'] = True
            vals.setdefault('until_mode', 'end_of_contract')
        elif vals.get('no_end_date') and 'until_mode' not in vals:
            vals['is_recurring'] = True
            vals['until_mode'] = 'end_of_contract'
        return vals

    @api.model
    def _resolve_rule_and_input_vals(self, vals):
        """Synchronize salary_rule_id and legacy employee_payslip_other_input_id."""
        vals = dict(vals)
        rule_model = self.env['employee.salary.rule'].sudo()
        other_input_model = self.env['employee.payslip.other.input'].sudo()

        rule_id = vals.get('salary_rule_id')
        input_id = vals.get('employee_payslip_other_input_id')

        if rule_id and not input_id:
            rule = rule_model.browse(rule_id)
            if rule.code:
                matched_input = other_input_model.search([('code', '=', rule.code)], limit=1)
                if matched_input:
                    vals['employee_payslip_other_input_id'] = matched_input.id
        elif input_id and not rule_id:
            other_input = other_input_model.browse(input_id)
            if other_input.code:
                matched_rule = rule_model.search([('code', '=', other_input.code)], limit=1)
                if matched_rule:
                    vals['salary_rule_id'] = matched_rule.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        """Default recurrence and until_mode from the selected rule/input type and recompute draft payslips."""
        other_input_model = self.env['employee.payslip.other.input']
        rule_model = self.env['employee.salary.rule']
        normalized = []
        for vals in vals_list:
            has_explicit_mode = any(
                k in vals for k in ('duration', 'is_recurring', 'until_mode', 'no_end_date')
            )
            vals = self._normalize_recurrence_vals(vals)
            vals = self._resolve_rule_and_input_vals(vals)
            if not has_explicit_mode:
                rule_id = vals.get('salary_rule_id')
                input_id = vals.get('employee_payslip_other_input_id')
                rule = rule_model.browse(rule_id) if rule_id else rule_model
                other_input = other_input_model.browse(input_id) if input_id else other_input_model
                if rule.no_end_date or other_input.no_end_date:
                    vals['is_recurring'] = True
                    vals['until_mode'] = 'end_of_contract'
            normalized.append(vals)
        records = super().create(normalized)
        records._recompute_draft_payslips()
        return records

    def write(self, vals):
        """Translate legacy duration writes, sync rule/input, and recompute draft payslips."""
        vals = self._normalize_recurrence_vals(vals)
        if 'salary_rule_id' in vals or 'employee_payslip_other_input_id' in vals:
            vals = self._resolve_rule_and_input_vals(vals)
        recompute_fields = {
            'employee_id', 'salary_rule_id', 'employee_payslip_other_input_id',
            'start_date', 'end_date', 'is_recurring', 'until_mode',
            'month_amount', 'total_amount', 'state',
        }
        affected_employees = self.mapped('employee_id')
        res = super().write(vals)
        if recompute_fields.intersection(vals.keys()):
            (affected_employees | self.mapped('employee_id'))._recompute_draft_payslip_adjustments()
        return res

    @api.onchange('salary_rule_id')
    def _onchange_salary_rule_id(self):
        """Default description, recurrence, and matching legacy input type from the selected salary rule."""
        if not self.salary_rule_id:
            return
        if not self.description:
            self.description = self.salary_rule_id.name
        if self.salary_rule_id.code:
            matched_input = self.env['employee.payslip.other.input'].sudo().search(
                [('code', '=', self.salary_rule_id.code)], limit=1
            )
            self.employee_payslip_other_input_id = matched_input
        self.is_recurring = True
        self.until_mode = (
            'end_of_contract'
            if self.salary_rule_id.no_end_date
            else 'total_amount'
        )

    @api.onchange('employee_payslip_other_input_id')
    def _onchange_employee_payslip_other_input_id(self):
        """Default Repeat / Until based on the selected input type's no_end_date setting."""
        if self.employee_payslip_other_input_id:
            if not self.description:
                self.description = self.employee_payslip_other_input_id.name
            if not self.salary_rule_id and self.employee_payslip_other_input_id.code:
                self.salary_rule_id = self.env['employee.salary.rule'].sudo().search(
                    [('code', '=', self.employee_payslip_other_input_id.code)], limit=1
                )
            self.is_recurring = True
            self.until_mode = (
                'end_of_contract'
                if self.employee_payslip_other_input_id.no_end_date
                else 'total_amount'
            )

    @api.depends('is_recurring', 'until_mode')
    def _compute_duration(self):
        """Derive duration category from Repeat and Until settings."""
        for record in self:
            if not record.is_recurring:
                record.duration = 'one_time'
            elif record.until_mode == 'total_amount':
                record.duration = 'limited'
            else:
                record.duration = 'unlimited'

    @api.depends('is_recurring', 'until_mode')
    def _compute_no_end_date(self):
        """Synchronize no_end_date flag with Until End of Contract."""
        for record in self:
            record.no_end_date = bool(record.is_recurring and record.until_mode == 'end_of_contract')

    def _inverse_no_end_date(self):
        """Update recurrence mode when no_end_date is toggled directly."""
        for record in self:
            if record.no_end_date:
                record.is_recurring = True
                record.until_mode = 'end_of_contract'
            elif record.is_recurring and record.until_mode == 'end_of_contract':
                record.until_mode = 'total_amount'

    @api.depends('payslip_ids')
    def _compute_payslip_count(self):
        """Count payslips associated with this payslip adjustment."""
        for record in self:
            record.payslip_count = len(record.payslip_ids)

    @api.depends('is_recurring', 'until_mode', 'total_amount', 'end_date', 'currency_id')
    def _compute_until_display(self):
        """Format the target limit or duration label for list view display."""
        for record in self:
            if not record.is_recurring:
                record.until_display = _('One Time')
            elif record.until_mode == 'end_of_contract':
                record.until_display = _('End of Contract')
            elif record.until_mode == 'specific_date':
                record.until_display = (
                    format_date(self.env, record.end_date) if record.end_date else _('Specific Date')
                )
            else:
                currency = record.currency_id or record.company_id.currency_id or self.env.company.currency_id
                record.until_display = format_amount(self.env, record.total_amount, currency)

    def _get_schedule_pay(self):
        """Return the employee's contract schedule_pay (defaulting to monthly)."""
        self.ensure_one()
        version = self.employee_id.version_id
        return (
            version.default_schedule_pay
            or version.employee_salary_structure_id.schedule_pay
            or 'monthly'
        )

    @api.depends(
        'month_amount', 'total_amount', 'start_date', 'is_recurring', 'until_mode',
        'employee_id.version_id.default_schedule_pay',
        'employee_id.version_id.employee_salary_structure_id.schedule_pay',
    )
    def _compute_end_date(self):
        """Compute estimated end_date for total-amount adjustments using schedule_pay."""
        for record in self:
            if not record.is_recurring or record.until_mode == 'end_of_contract':
                record.end_date = False
            elif record.until_mode == 'specific_date':
                # Preserve user-entered end_date
                continue
            elif record.until_mode == 'total_amount' and record.month_amount and record.start_date:
                periods = 1 if record.month_amount >= record.total_amount else ceil(
                    record.total_amount / record.month_amount
                )
                schedule_pay = record._get_schedule_pay()
                if schedule_pay == 'daily':
                    record.end_date = record.start_date + timedelta(days=periods)
                elif schedule_pay == 'weekly':
                    record.end_date = record.start_date + relativedelta(weeks=periods)
                else:
                    record.end_date = record.start_date + relativedelta(months=periods)
            else:
                record.end_date = False

    @api.depends('is_recurring', 'until_mode')
    def _compute_is_total_amount(self):
        """Compute whether a total target amount applies to this adjustment."""
        for record in self:
            record.is_total_amount = bool(record.is_recurring and record.until_mode == 'total_amount')

    @api.depends('is_recurring', 'until_mode', 'month_amount', 'total_amount', 'paid_amount')
    def _compute_balance(self):
        """Compute remaining balance based on Repeat/Until mode, target amount, and paid amount."""
        for record in self:
            if not record.is_recurring:
                record.balance = max(0.0, record.month_amount - record.paid_amount)
            elif record.until_mode == 'total_amount':
                record.balance = max(0.0, record.total_amount - record.paid_amount)
            else:
                record.balance = record.month_amount

    @api.depends('is_recurring', 'until_mode', 'month_amount', 'paid_amount', 'balance')
    def _compute_active_amount(self):
        """Compute per-payslip amount to apply on the next payslip."""
        for record in self:
            if record.is_recurring and record.until_mode != 'total_amount':
                record.active_amount = record.month_amount
            else:
                record.active_amount = min(record.month_amount, record.balance)

    @api.constrains('month_amount', 'total_amount', 'is_recurring', 'until_mode')
    def _check_month_amount(self):
        """Validate per-payslip and total amounts."""
        for record in self:
            if record.month_amount <= 0:
                raise ValidationError(_("Monthly amount should be positive"))
            if (
                record.is_recurring
                and record.until_mode == 'total_amount'
                and (record.total_amount < record.month_amount or record.total_amount <= 0)
            ):
                raise ValidationError(_("Total amount must be strictly positive and greater than or equal to the monthly "
                                        "amount"))

    @api.constrains('salary_rule_id', 'employee_payslip_other_input_id')
    def _check_rule_or_input_type(self):
        """Ensure each payslip adjustment references a salary rule or input type."""
        for record in self:
            if not record.salary_rule_id and not record.employee_payslip_other_input_id:
                raise ValidationError(_("Please select a Salary Rule for this payslip adjustment."))

    @api.constrains('start_date', 'end_date', 'is_recurring', 'until_mode')
    def _check_start_date(self):
        """Validate that end_date is provided for specific-date adjustments and not before start_date."""
        for record in self:
            if record.is_recurring and record.until_mode == 'specific_date' and not record.end_date:
                raise ValidationError(_("Please set an End Date when Until is set to Specific Date."))
            if record.end_date and record.start_date and record.start_date > record.end_date:
                raise ValidationError(_("End date should be after the start date"))

    def _recompute_draft_payslips(self):
        """Recompute draft/waiting payslips for employees affected by these adjustments."""
        if self.env.context.get('skip_payslip_recompute'):
            return
        self.mapped('employee_id')._recompute_draft_payslip_adjustments()

    def unlink(self):
        """Prevent deleting running payslip adjustments and recompute draft payslips."""
        if any(record.state == 'running' for record in self):
            raise UserError(_('You cannot delete a running salary attachment!'))
        employees = self.mapped('employee_id')
        res = super(EmployeeSalaryAttachment, self).unlink()
        if not self.env.context.get('skip_payslip_recompute'):
            employees._recompute_draft_payslip_adjustments()
        return res

    def action_done(self):
        """Move the record to the completed state."""
        self.write({'state': 'completed'})

    def action_cancel(self):
        """Move the record to the cancelled state."""
        self.write({'state': 'cancelled'})

    def action_open(self):
        """Move the record to the running state."""
        self.write({'state': 'running'})

    def action_view_payslips(self):
        """Open payslips linked to this payslip adjustment."""
        self.ensure_one()
        return {
            'name': _('Payslips'),
            'type': 'ir.actions.act_window',
            'res_model': 'employee.payslip',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.payslip_ids.ids)],
        }

    def record_paid_amount(self, paid_amount, payslip_to_date=False):
        """Record payment/deduction on the payslip adjustment and return any remainder."""
        self.ensure_one()
        if paid_amount <= 0:
            return 0.0
        self_no_recompute = self.with_context(skip_payslip_recompute=True)
        if not self.is_recurring:
            applied = min(paid_amount, self.balance)
            self_no_recompute.paid_amount += applied
            if self.balance <= 0:
                self_no_recompute.action_done()
            return paid_amount - applied
        if self.until_mode == 'total_amount':
            if self.balance <= paid_amount:
                remaining_amount = self.balance
                self_no_recompute.paid_amount += remaining_amount
                self_no_recompute.action_done()
                return paid_amount - remaining_amount
            self_no_recompute.paid_amount += paid_amount
            return 0.0
        self_no_recompute.paid_amount += paid_amount
        if self.until_mode == 'specific_date' and self.end_date and payslip_to_date and payslip_to_date >= self.end_date:
            self_no_recompute.action_done()
        return 0.0

    def reverse_paid_amount(self, amount):
        """Reverse previously recorded payment/deduction (e.g. refund or cancel)."""
        self.ensure_one()
        if amount <= 0:
            return 0.0
        self_no_recompute = self.with_context(skip_payslip_recompute=True)
        applied = min(amount, self.paid_amount)
        self_no_recompute.paid_amount -= applied
        if self.state == 'completed' and (
            (not self.is_recurring and self.paid_amount < self.month_amount)
            or (self.is_recurring and self.until_mode == 'total_amount' and self.paid_amount < self.total_amount)
            or (self.is_recurring and self.until_mode == 'specific_date')
        ):
            self_no_recompute.action_open()
        return amount - applied