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
import babel
import calendar
import math
from datetime import datetime, time, timedelta
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import date_utils
from collections import defaultdict


class EmployeePayslip(models.Model):
    """By using this class we can create and generate the salary slip of the
    employee"""
    _name = 'employee.payslip'
    _description = 'Employee Payslip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'payslip_name'

    reference = fields.Char(readonly=True, copy=False, default='New',
                            string='Sequence', help='Reference for payslip')
    employee_id = fields.Many2one('hr.employee', required=True,
                                  help='To choose the employee')
    image_1920 = fields.Binary(related='employee_id.image_1920')
    start_date = fields.Date(string='Date From', required=True,
                             help="Start date of payslip",
                             default=lambda self: fields.Date.to_string(
                                 fields.Date.today().replace(day=1)))
    to_date = fields.Date(string='Date To', required=True, readonly=False,
                          help="End date of payslip", store=True,
                          compute='_compute_to_date', precompute=True)
    company_id = fields.Many2one('res.company', required=True,
                                 default=lambda self: self.env.company)
    contract_id = fields.Many2one('hr.version',
                                  compute='_compute_contract_id',
                                  store=True,
                                  readonly=False,
                                  precompute=True,
                                  domain="[('employee_id', '=', employee_id), ('payroll_state', 'in', ['training', 'open', 'close'])]",
                                  help='Contract for the selected employee',
                                  required=True)
    structure_id = fields.Many2one('employee.salary.structure',
                                   string='Salary Structure',
                                   compute='_compute_structure_id',
                                   store=True,
                                   readonly=False,
                                   precompute=True,
                                   help="Establish the rules for this payslip based on the selected contract",
                                   required=True)
    journal_id = fields.Many2one(related='structure_id.journal_id',
                                 readonly=False,
                                 help='Journal related to the structure')
    batch = fields.Integer(help='To get the id of the batch')
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Validated'),
         ('paid', 'Paid'), ('cancel', 'Rejected')], default='draft',
        copy=False, tracking=True)
    payslip_name = fields.Char(compute='_compute_payslip_name', store=True,
                               help='Name of payslip')
    attendance_count = fields.Integer(compute='_compute_attendance_count',
                                      store=True,
                                      help='Total attendance count for the payslip employee')
    entry_count = fields.Integer(string='Work Entry Count',
                                 compute='_compute_entry_count',
                                 help='Count of work entries for payslip employee')
    employee_worked_days_ids = fields.One2many('employee.worked.days',
                                               'employee_payslip_id',
                                               # compute='_compute_employee_id',
                                               store=True, copy=True,
                                               help='Work days of payslip employee')
    date_warning_message = fields.Char(string='Warning Message',
                                       compute='_compute_date_warning_message',
                                       help='The warning messages for the payslip date violates the salary '
                                            'schedule pay', store=True,
                                       readonly=False)
    credit_note = fields.Boolean(default=False, readonly=True,
                                 help="Indicates this payslip has a refund of another")
    account_move_id = fields.Many2one('account.move', string='Accounting Entry',
                                      ondelete='restrict',
                                      help='The account move of payslip where the journal entry posted',
                                      readonly=True,
                                      copy=False)
    is_batch_payslip = fields.Boolean(string='Batch Payslip',
                                      help='To check whether the payslip is generated form the batch or not ')
    batch_payslip_name = fields.Char(help='To get the batch payslip name')
    salary_attachment_ids = fields.Many2many(
        'employee.salary.attachment',
        'employee_payslip_employee_salary_attachment_rel',
        'employee_payslip_id',
        'employee_salary_attachment_id',
        string='Payslip Adjustments',
        help='The payslip adjustments related to this payslip.',
    )
    is_attachment_paid = fields.Boolean(
        string='Adjustments Recorded',
        default=False,
        copy=False,
        help='Indicates whether payslip adjustments on this payslip have already been recorded.',
    )
    total_worked_hours = fields.Float(
        help='The total hours worked by the employee',
        compute='_compute_total_worked_hours')
    total_amount = fields.Float(help='Total amount to be paid',
                                compute='_compute_total_amount')
    employee_payslip_batch_id = fields.Many2one('employee.payslip.batch',
                                                string='Payslip Batches',
                                                help='Relation to the batch',
                                                copy=False)
    employee_payslip_line_ids = fields.One2many('employee.payslip.line',
                                                'employee_payslip_id',
                                                copy=True,
                                                help='The payslip rules associated with this payslip')
    employee_payslip_input_ids = fields.One2many('employee.payslip.input',
                                                 'payslip_id',
                                                 string='Payslip Inputs',
                                                 copy=True,
                                                 help='The payslip inputs associated with this payslip.')
    gratuity_settlement_ids = fields.Many2many('gratuity.settlement',
                                               compute="_compute_gratuity_settlement_ids")
    gratuity_settlement_id = fields.Many2one('gratuity.settlement')
    parent_id = fields.Many2one(comodel_name='employee.payslip')
    refund_count = fields.Integer(compute="_compute_refund_count",
                                  string="Refund Count", readonly=True)
    # 19 folded hr.expense.sheet into hr.expense; the field name is kept
    # because views and tests reference it.
    expense_sheet_ids = fields.Many2many(
        'hr.expense',
        string='Expenses',
        help='Expenses included in this payslip'
    )
    expense_sheet_count = fields.Integer(
        string='Expense Count',
        compute='_compute_expense_sheet_count',
        help='Number of expense sheets linked to this payslip'
    )
    commission_report_ids = fields.Many2many(
        'commission.report',
        string='Commissions',
        help='Commissions included in this payslip'
    )
    commission_report_count = fields.Integer(
        string='Commission Count',
        compute='_compute_commission_report_count',
        help='Number of commission reports linked to this payslip'
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )

    net_salary_amount = fields.Monetary(
        string='Net Salary',
        currency_field='currency_id',
        compute='_compute_salary_summary',
        store=True,
    )
    payslip_send_mode = fields.Selection(
        related='company_id.payslip_send_mode',
        readonly=True,
    )

    @api.depends('start_date')
    def _compute_to_date(self):
        """ Compute method to calculate the end date of the payslip"""
        for record in self:
            if record.start_date:
                end_of_month = calendar.monthrange(record.start_date.year,
                                                   record.start_date.month)[1]
                record.to_date = record.start_date.replace(day=end_of_month)
            else:
                record.to_date = date_utils.end_of(fields.Date.today(), 'month')

    @api.depends('employee_id', 'start_date', 'to_date')
    def _compute_contract_id(self):
        """Resolve the running contract matching the employee and payslip period."""
        for record in self:
            if record.state not in ('draft', False) and record.contract_id:
                continue
            if (
                self.env.context.get('contract')
                and record.contract_id
                and record.contract_id.employee_id == record.employee_id
            ):
                continue
            if not record.employee_id or not record.start_date or not record.to_date:
                record.contract_id = False
                continue
            contract_ids = record.get_employee_contract(
                record.employee_id, record.start_date, record.to_date
            )
            if contract_ids:
                if record.contract_id.id not in contract_ids:
                    record.contract_id = contract_ids[0]
            else:
                record.contract_id = False

    @api.depends('contract_id')
    def _compute_structure_id(self):
        """Populate the salary structure from the selected contract."""
        for record in self:
            if record.state not in ('draft', False) and record.structure_id:
                continue
            if record.contract_id and record.contract_id.employee_salary_structure_id:
                record.structure_id = record.contract_id.employee_salary_structure_id
            elif not record.contract_id:
                record.structure_id = False

    @api.depends('employee_id', 'start_date')
    def _compute_payslip_name(self):
        """To compute the name for the payslip"""
        for payslip in self.filtered(lambda x: x.employee_id and x.start_date):
            employee_name = payslip.employee_id.name
            month_year = fields.Date.from_string(payslip.start_date).strftime(
                '%B %Y')
            payslip.payslip_name = f'Pay Slip - {employee_name} - {month_year}'

    @api.depends('employee_id')
    def _compute_attendance_count(self):
        """To compute the count of the attendance of the particular employee"""
        for attendance in self:
            attendance.attendance_count = self.env[
                'hr.attendance'].sudo().search_count(
                [('employee_id.id', '=', attendance.employee_id.id)])

    def _compute_refund_count(self):
        """To compute the count of the refund of the particular payslip"""
        for record in self:
            record.refund_count = self.search_count(
                [('parent_id', '=', record.id)])

    @api.depends('expense_sheet_ids')
    def _compute_expense_sheet_count(self):
        """Compute the count of expense sheets linked to this payslip"""
        for record in self:
            record.expense_sheet_count = len(record.expense_sheet_ids)

    @api.depends('commission_report_ids')
    def _compute_commission_report_count(self):
        """Compute the count of commission reports linked to this payslip"""
        for record in self:
            record.commission_report_count = len(record.commission_report_ids)

    @api.depends('employee_payslip_line_ids', 'employee_payslip_line_ids.total',
                 'employee_payslip_line_ids.category_id')
    def _compute_salary_summary(self):
        """Compute salary summary total (Net)."""
        for payslip in self:
            net = 0.0
            for line in payslip.employee_payslip_line_ids:
                code = (line.category_id.code or '').upper()
                if code == 'NET':
                    net += line.total
            payslip.net_salary_amount = net

    def action_view_expense_sheets(self):
        """To view corresponding expense sheets linked to the payslip"""
        return {
            'name': 'Expense Sheets',
            'view_mode': 'list,form',
            'res_model': 'hr.expense',
            'type': 'ir.actions.act_window',
            'domain': [('id', 'in', self.expense_sheet_ids.ids)],
        }

    def action_view_commission_reports(self):
        """To view corresponding commission reports linked to the payslip"""
        return {
            'name': 'Commissions',
            'view_mode': 'list,form',
            'res_model': 'commission.report',
            'type': 'ir.actions.act_window',
            'domain': [('id', 'in', self.commission_report_ids.ids)],
        }

    @api.depends('employee_id', 'start_date', 'to_date', 'contract_id')
    def _compute_entry_count(self):
        """Odoo 20 no longer stores `hr.work.entry` records: the entries of the
        period are generated on the fly by the contract (hr.version)."""
        for rec in self:
            if rec.employee_id and rec.start_date and rec.to_date and rec.contract_id:
                rec.entry_count = len(rec.contract_id.sudo().generate_work_entries(
                    rec.start_date, rec.to_date))
            else:
                rec.entry_count = 0

    def _get_preflight_warnings(self):
        """Return non-breaking pre-flight payroll validation warnings for this payslip."""
        self.ensure_one()
        warnings = []
        if not self.employee_id:
            return warnings

        bank_accounts = self.employee_id.sudo().bank_account_ids
        if not bank_accounts:
            warnings.append(
                _("No bank account is configured for employee %s.") % self.employee_id.name
            )
        elif not any(acc.allow_out_payment for acc in bank_accounts):
            warnings.append(
                _("Employee %s has no bank account marked as trusted for outgoing payments.")
                % self.employee_id.name
            )

        if self.contract_id:
            if self.contract_id.payroll_state != 'open':
                warnings.append(
                    _("Contract '%s' is not in Running status.") % (self.contract_id.display_name or self.contract_id.name or _('Contract'))
                )
            if (
                self.contract_id.date_end
                and self.start_date
                and self.to_date
                and self.start_date <= self.contract_id.date_end <= self.to_date
            ):
                warnings.append(
                    _("Contract ends during this payslip period (%s).") % self.contract_id.date_end
                )

        if self.start_date and self.to_date:
            if 'hr.attendance' in self.env:
                period_start = datetime.combine(self.start_date, time.min)
                period_end = datetime.combine(self.to_date, time.max)
                open_att_count = self.env['hr.attendance'].sudo().search_count([
                    ('employee_id', '=', self.employee_id.id),
                    ('check_in', '>=', period_start),
                    ('check_in', '<=', period_end),
                    ('check_out', '=', False),
                ])
                if open_att_count:
                    warnings.append(
                        _("%d open attendance check-in(s) without check-out exist in this period.")
                        % open_att_count
                    )

            if 'hr.leave' in self.env:
                pending_leave_count = self.env['hr.leave'].sudo().search_count([
                    ('employee_id', '=', self.employee_id.id),
                    ('request_date_from', '<=', self.to_date),
                    ('request_date_to', '>=', self.start_date),
                    ('state', 'in', ('confirm', 'validate1')),
                ])
                if pending_leave_count:
                    warnings.append(
                        _("%d unapproved time off request(s) overlap this payslip period.")
                        % pending_leave_count
                    )

        if self.structure_id:
            net_rule = self.structure_id.employee_salary_rule_ids.filtered(
                lambda r: r.code == 'NET'
            )
            if not net_rule or not net_rule[0].account_credit_id:
                warnings.append(
                    _("Salary structure '%s' is missing a NET rule credit account.")
                    % self.structure_id.name
                )
            elif not net_rule[0].account_credit_id.reconcile:
                warnings.append(
                    _("NET rule credit account '%s' is not marked as reconcilable.")
                    % net_rule[0].account_credit_id.display_name
                )

        if not self.credit_note and self.employee_payslip_line_ids:
            net_line = self.employee_payslip_line_ids.filtered(lambda l: l.code == 'NET')
            if net_line and net_line[0].total <= 0:
                warnings.append(
                    _("Computed net salary is zero or negative (%s).") % net_line[0].total
                )

        return warnings

    def get_preflight_warnings(self):
        """Return pre-flight warnings per payslip record."""
        return {
            slip.id: slip._get_preflight_warnings()
            for slip in self
        }

    @api.depends(
        'start_date', 'to_date', 'contract_id', 'contract_id.payroll_state',
        'structure_id', 'employee_id', 'employee_id.bank_account_ids',
        'employee_id.bank_account_ids.allow_out_payment',
        'employee_payslip_line_ids.total', 'credit_note',
    )
    def _compute_date_warning_message(self):
        """Compute method to calculate date and pre-flight validation warnings."""
        for record in self:
            warning = []
            if record.employee_id and not record.contract_id:
                warning.append(
                    _("No running contract found for %s during this payslip period.")
                    % record.employee_id.name
                )
            elif record.employee_id and record.contract_id and not record.structure_id:
                warning.append(
                    _("No salary structure is configured on contract '%s'.")
                    % (record.contract_id.display_name or record.contract_id.name or _('Contract'))
                )
            # Check if the chosen duration corresponds with the contract's validity
            if record.contract_id:
                if ((
                        record.start_date and record.contract_id.date_start
                        and record.contract_id.date_start > record.start_date) or
                        (
                                record.contract_id.date_end and record.to_date
                                and record.contract_id.date_end < record.to_date)):
                    warning.append(
                        _("The duration chosen does not correspond with the duration of the contract's validity."))
            # Check if the payslip's duration is accurate based on the structure type
            if record.structure_id.schedule_pay or record.contract_id.default_schedule_pay:
                if record.start_date and record.start_date + record.get_date_from_schedule_pay() != record.to_date:
                    warning.append(
                        _("Depending on the type of structure, the payslip's duration is not accurate."))

            # Check if the to_date exceeds the end of the current month
            if record.to_date:
                end_of_month = date_utils.end_of(fields.Date.today(), 'month')
                if record.to_date > end_of_month:
                    next_month_start = fields.Date.today().replace(day=1) + relativedelta(months=1)
                    warning.append(
                        _("No work entries might be produced during the time frame for %s - %s.") % (
                            next_month_start,
                            record.to_date))

            warning.extend(record._get_preflight_warnings())

            # Set the warning message
            if warning:
                warning = [_("This payslip might not be accurate:")] + warning
                record.date_warning_message = '\n'.join(warning)
            else:
                record.date_warning_message = False

    @api.depends('employee_worked_days_ids.hour')
    def _compute_total_worked_hours(self):
        """Compute method to calculate the total worked hours of the employee in the specified time interval"""
        for record in self:
            record.total_worked_hours = sum(
                line.hour for line in record.employee_worked_days_ids)

    @api.depends('employee_worked_days_ids.amount')
    def _compute_total_amount(self):
        """Compute method to calculate the total amount to be paid based on employee work entries"""
        for amount in self:
            amount.total_amount = sum(
                line.amount for line in amount.employee_worked_days_ids)

    @api.depends('employee_id', 'contract_id')
    def _compute_gratuity_settlement_ids(self):
        """This method search for gratuity settlements applicable for selected
        employee"""
        for rec in self:
            domain = [('employee_id', '=', rec.employee_id.id),
                      ('state', '=', 'confirm')]
            if rec.contract_id.date_end and rec.to_date and rec.contract_id.date_end.month == rec.to_date.month:
                domain.append(('contract_type', '=', 'limited'))
            elif not rec.contract_id.date_end:
                domain.append(('contract_type', '=', 'open'))
            gratuity = self.env['gratuity.settlement'].search(domain,
                                                              order='create_date desc')
            rec.gratuity_settlement_ids = gratuity.ids if gratuity else False

    @api.depends('employee_payslip_input_ids', 'credit_note')
    def _compute_is_attachment_paid(self):
        """Record or reverse payslip adjustment amounts when a payslip is confirmed or paid."""
        for payslip in self:
            if payslip.is_attachment_paid:
                continue
            attachment_inputs = payslip.employee_payslip_input_ids.filtered(
                lambda r: r.is_attachment
            )
            linked_attachments = payslip.salary_attachment_ids.sudo()
            covered_attachment_ids = set()
            for record in attachment_inputs:
                if not payslip.credit_note and record.amount > 0:
                    attachments = linked_attachments.filtered(
                        lambda a: (
                            (record.type_id and a.employee_payslip_other_input_id == record.type_id)
                            or (record.salary_rule_id and a.salary_rule_id == record.salary_rule_id)
                            or (record.code and a.salary_rule_id.code == record.code)
                        )
                        and a.state == 'running'
                    )
                    if not attachments and record.type_id:
                        attachments = self.env['employee.salary.attachment'].sudo().search([
                            ('employee_id', '=', payslip.employee_id.id),
                            ('employee_payslip_other_input_id', '=', record.type_id.id),
                            ('state', '=', 'running'),
                        ])
                    elif not attachments and record.salary_rule_id:
                        attachments = self.env['employee.salary.attachment'].sudo().search([
                            ('employee_id', '=', payslip.employee_id.id),
                            ('salary_rule_id', '=', record.salary_rule_id.id),
                            ('state', '=', 'running'),
                        ])
                    covered_attachment_ids.update(attachments.ids)
                    amount = record.amount
                    for rec in attachments:
                        amount = rec.record_paid_amount(amount, payslip_to_date=payslip.to_date)
                        if not amount or amount <= 0:
                            break
                elif payslip.credit_note and record.amount < 0:
                    attachments = linked_attachments.filtered(
                        lambda a: (
                            (record.type_id and a.employee_payslip_other_input_id == record.type_id)
                            or (record.salary_rule_id and a.salary_rule_id == record.salary_rule_id)
                            or (record.code and a.salary_rule_id.code == record.code)
                        )
                    ).sorted('id', reverse=True)
                    if not attachments and record.type_id:
                        attachments = self.env['employee.salary.attachment'].sudo().search([
                            ('employee_id', '=', payslip.employee_id.id),
                            ('employee_payslip_other_input_id', '=', record.type_id.id),
                        ], order='id desc')
                    elif not attachments and record.salary_rule_id:
                        attachments = self.env['employee.salary.attachment'].sudo().search([
                            ('employee_id', '=', payslip.employee_id.id),
                            ('salary_rule_id', '=', record.salary_rule_id.id),
                        ], order='id desc')
                    covered_attachment_ids.update(attachments.ids)
                    amount = abs(record.amount)
                    for rec in attachments:
                        amount = rec.reverse_paid_amount(amount)
                        if not amount or amount <= 0:
                            break
            direct_attachments = linked_attachments.filtered(
                lambda a: a.id not in covered_attachment_ids
                and not a.employee_payslip_other_input_id
                and a.salary_rule_id
            )
            if not attachment_inputs and not direct_attachments:
                continue
            for rec in direct_attachments:
                rule_lines = payslip.employee_payslip_line_ids.filtered(
                    lambda l: l.employee_salary_rule_id == rec.salary_rule_id
                )
                line_amount = abs(sum(rule_lines.mapped('total'))) if rule_lines else rec.active_amount
                if not payslip.credit_note and rec.state == 'running' and line_amount > 0:
                    rec.record_paid_amount(min(line_amount, rec.active_amount or line_amount), payslip_to_date=payslip.to_date)
                elif payslip.credit_note and line_amount > 0:
                    rec.reverse_paid_amount(line_amount)
            payslip.is_attachment_paid = True

    def _reverse_salary_attachments(self):
        """Reverse previously recorded payslip adjustments when cancelling or resetting a payslip."""
        for payslip in self:
            if not payslip.is_attachment_paid:
                continue
            attachment_inputs = payslip.employee_payslip_input_ids.filtered(
                lambda r: r.is_attachment
            )
            linked_attachments = payslip.salary_attachment_ids.sudo()
            covered_attachment_ids = set()
            for record in attachment_inputs:
                attachments = linked_attachments.filtered(
                    lambda a: (
                        (record.type_id and a.employee_payslip_other_input_id == record.type_id)
                        or (record.salary_rule_id and a.salary_rule_id == record.salary_rule_id)
                        or (record.code and a.salary_rule_id.code == record.code)
                    )
                ).sorted('id', reverse=True)
                if not attachments and record.type_id:
                    attachments = self.env['employee.salary.attachment'].sudo().search([
                        ('employee_id', '=', payslip.employee_id.id),
                        ('employee_payslip_other_input_id', '=', record.type_id.id),
                    ], order='id desc')
                elif not attachments and record.salary_rule_id:
                    attachments = self.env['employee.salary.attachment'].sudo().search([
                        ('employee_id', '=', payslip.employee_id.id),
                        ('salary_rule_id', '=', record.salary_rule_id.id),
                    ], order='id desc')
                covered_attachment_ids.update(attachments.ids)
                if not payslip.credit_note and record.amount > 0:
                    amount = record.amount
                    for rec in attachments:
                        amount = rec.reverse_paid_amount(amount)
                        if not amount or amount <= 0:
                            break
                elif payslip.credit_note and record.amount < 0:
                    amount = abs(record.amount)
                    for rec in attachments.filtered(lambda a: a.state == 'running'):
                        amount = rec.record_paid_amount(amount, payslip_to_date=payslip.to_date)
                        if not amount or amount <= 0:
                            break
            direct_attachments = linked_attachments.filtered(
                lambda a: a.id not in covered_attachment_ids
                and not a.employee_payslip_other_input_id
                and a.salary_rule_id
            ).sorted('id', reverse=True)
            for rec in direct_attachments:
                rule_lines = payslip.employee_payslip_line_ids.filtered(
                    lambda l: l.employee_salary_rule_id == rec.salary_rule_id
                )
                line_amount = abs(sum(rule_lines.mapped('total'))) if rule_lines else rec.month_amount
                if not payslip.credit_note and line_amount > 0:
                    rec.reverse_paid_amount(min(line_amount, rec.paid_amount))
                elif payslip.credit_note and rec.state == 'running' and line_amount > 0:
                    rec.record_paid_amount(line_amount, payslip_to_date=payslip.to_date)
            payslip.is_attachment_paid = False

    @api.onchange('employee_id', 'start_date', 'to_date', 'contract_id')
    def _onchange_employee_id(self):
        """Update contract and worked days when employee, dates, or contract change"""
        if not self.employee_id or not self.start_date or not self.to_date:
            return
        employee_id = self.employee_id
        start_date = self.start_date
        to_date = self.to_date

        # Resolve or refresh contract when employee/dates change or contract doesn't belong to employee
        previous_contract = self.contract_id
        if not self.env.context.get('contract') or not self.contract_id or self.contract_id.employee_id != employee_id:
            contract_ids = self.get_employee_contract(employee_id, start_date,
                                                      to_date)
            if not contract_ids:
                self.contract_id = False
                self.structure_id = False
                self.employee_worked_days_ids = [fields.Command.clear()]
                self.employee_payslip_input_ids = [fields.Command.clear()]
                self.salary_attachment_ids = [fields.Command.clear()]
                return
            if self.contract_id.id not in contract_ids:
                self.contract_id = self.env['hr.version'].sudo().browse(
                    contract_ids[0])

        # Update structure when contract changes (or structure is empty), preserving explicit overrides
        if self.contract_id != previous_contract or not self.structure_id:
            self.structure_id = self.contract_id.employee_salary_structure_id or self.structure_id
        employee_contracts = self.env['hr.version'].sudo().browse(
            [self.contract_id.id])
        worked_days_line_ids = self.get_worked_day_lines(employee_id,
                                                         start_date, to_date,
                                                         employee_contracts[0])
        self.employee_worked_days_ids = [fields.Command.clear()]
        self.employee_worked_days_ids = [fields.Command.create(rec) for rec in
                                         worked_days_line_ids]
        self.commission_report_ids = [fields.Command.clear()]
        matching_attachments = self._get_matching_salary_attachments(
            employee_id, start_date, to_date, self.structure_id
        )
        self.salary_attachment_ids = [fields.Command.set(matching_attachments.ids)]
        input_line_values = self.get_input_line_ids(employee_id, start_date, to_date)
        expense_type = self.env.ref(
            'cyllo_payroll_management.employee_payslip_other_input_expense_reimbursement',
            raise_if_not_found=False,
        )
        if previous_contract and previous_contract.employee_id == employee_id:
            manual_inputs = self.employee_payslip_input_ids.filtered(
                lambda l: not l.is_attachment
                and not l.advance_salary_id
                and not l.commission_report_id
                and (not expense_type or l.type_id != expense_type)
            )
            auto_inputs = self.employee_payslip_input_ids - manual_inputs
            commands = [fields.Command.delete(l.id) for l in auto_inputs]
            commands.extend(fields.Command.create(record) for record in input_line_values)
            self.employee_payslip_input_ids = commands
        else:
            self.employee_payslip_input_ids = [
                fields.Command.clear(),
                *[fields.Command.create(record) for record in input_line_values],
            ]
        return

    @api.model_create_multi
    def create(self, vals_list):
        """Supering create function to add reference"""
        for vals in vals_list:
            if vals.get('reference', 'New') == 'New':
                vals['reference'] = self.env['ir.sequence'].next_by_code(
                    'employee.payslip') or 'New'
        return super(EmployeePayslip, self).create(vals_list)

    def unlink(self):
        """This function is used to check the payslip state when deleting
        the payslip, we can't delete a payslip that is not in the draft and cancelled state"""
        if any(self.filtered(
                lambda payslip: payslip.state not in ('draft', 'cancel'))):
            raise UserError(
                _('You cannot delete a payslip which is not draft or cancelled state!'))
        return super(EmployeePayslip, self).unlink()

    def action_register_payment(self):
        """ Register payment for the payslip's account move after necessary checks """
        net_rule = self.structure_id.employee_salary_rule_ids.filtered(
            lambda r: r.code == "NET")
        if not net_rule or not net_rule.account_credit_id:
            raise UserError(
                _('The NET salary rule or its credit account is not properly configured.'))
        if not net_rule.account_credit_id.reconcile:
            raise UserError(
                _('The credit account assigned to the NET salary rule must be reconciliable, but it is not.'))
        for rec in self:
            bank_accounts = rec.employee_id.sudo().bank_account_ids
            if not bank_accounts:
                raise UserError(
                    _('No bank account is assigned to the employee.'))
            if not any(acc.allow_out_payment for acc in bank_accounts):
                raise UserError(
                    _('The employee\'s bank account is not marked as trusted for outgoing payments.'))

            # Post the draft accounting entry via standard accounting validation
            if rec.account_move_id and rec.account_move_id.state == 'draft':
                if not rec.account_move_id.line_ids:
                    raise UserError(_(
                        'Cannot register payment because the accounting entry for payslip %s has no journal items. '
                        'Please compute the payslip and configure debit/credit accounts on the salary rules first.',
                        rec.reference or rec.payslip_name,
                    ))
                rec.account_move_id.action_post()
            rec._compute_is_attachment_paid()
        net_accounts = self.mapped('structure_id.employee_salary_rule_ids').filtered(
            lambda r: r.code == 'NET'
        ).mapped('account_credit_id')
        move_lines = self.account_move_id.line_ids
        net_lines = move_lines.filtered(lambda l: l.account_id in net_accounts)
        return (net_lines or move_lines).action_register_payment()

    def write(self, vals):
        """Automatically email payslips when transitioning to paid if configured."""
        newly_paid = self.env['employee.payslip']
        if vals.get('state') == 'paid':
            newly_paid = self.filtered(lambda s: s.state != 'paid')
        res = super().write(vals)
        if newly_paid:
            to_send = newly_paid.filtered(
                lambda s: (s.company_id or self.env.company).payslip_send_mode == 'when_paid'
            )
            if to_send:
                to_send._send_payslip_email(raise_on_missing_email=False)
        return res

    def _get_payslip_recipient_email(self):
        """Return the employee's work email, falling back to private email."""
        self.ensure_one()
        return self.employee_id.work_email or self.employee_id.sudo().private_email

    def _send_payslip_email(self, raise_on_missing_email=True):
        """Send the payslip PDF by email using the payslip mail template."""
        template = self.env.ref(
            'cyllo_payroll_management.mail_template_employee_payslip'
        )
        for slip in self:
            recipient_email = slip._get_payslip_recipient_email()
            if not recipient_email:
                if raise_on_missing_email:
                    raise UserError(
                        _(
                            'No email address is configured for employee %s.',
                            slip.employee_id.name,
                        )
                    )
                slip.message_post(
                    body=_(
                        'Payslip email was not sent because employee %s has no email address.',
                        slip.employee_id.name,
                    ),
                    subtype_xmlid='mail.mt_note',
                )
                continue
            template.sudo().send_mail(
                slip.id,
                force_send=True,
                email_values={'email_to': recipient_email},
            )
            slip.message_post(
                body=_('Payslip sent by email to %s.', recipient_email),
                subtype_xmlid='mail.mt_note',
            )

    def action_send_payslip_mail(self):
        """Manually send finalized or paid payslips by email to employees."""
        invalid_slips = self.filtered(lambda s: s.state not in ('done', 'paid'))
        if invalid_slips:
            raise UserError(
                _('Only Done or Paid payslips can be sent by email.')
            )
        self._send_payslip_email(raise_on_missing_email=True)

    def _settle_linked_expenses(self):
        """Settle or release expenses linked to this payslip on payment/refund."""
        self.ensure_one()
        if not self.expense_sheet_ids:
            return
        if self.credit_note:
            self.expense_sheet_ids.sudo().write({'payslip_id': False})
            return
        self.expense_sheet_ids.sudo().write({'payslip_id': self.id})
        for expense in self.expense_sheet_ids:
            exp_move = expense.account_move_id
            if not exp_move:
                continue
            if exp_move.state == 'draft' and exp_move.line_ids:
                exp_move.sudo().action_post()
            if (
                exp_move.state == 'posted'
                and exp_move.payment_state == 'not_paid'
                and self.account_move_id
                and self.account_move_id.state == 'posted'
            ):
                exp_open = exp_move.line_ids.filtered(
                    lambda l: l.account_id.reconcile and not l.reconciled
                )
                for exp_line in exp_open:
                    matching_slip_lines = self.account_move_id.line_ids.filtered(
                        lambda l: (
                            l.account_id == exp_line.account_id
                            and l.partner_id == exp_line.partner_id
                            and not l.reconciled
                            and (l.debit * exp_line.credit > 0 or l.credit * exp_line.debit > 0)
                        )
                    )
                    if matching_slip_lines:
                        (exp_line + matching_slip_lines).sudo().reconcile()

    def action_paid(self):
        """This method update payslip state to paid and if any gratuity
        settlement is applied for this payslip it's state will be also
        updated to paid"""
        for slip in self:
            slip.write({'state': 'paid'})
            slip._compute_is_attachment_paid()
            slip._settle_linked_expenses()
            if slip.gratuity_settlement_id:
                if slip.credit_note:
                    slip.gratuity_settlement_id.write({'state': 'cancel'})
                else:
                    slip.gratuity_settlement_id.write({'state': 'paid'})
            if not slip.credit_note and slip.employee_id:
                filename = f"{slip.reference or slip.payslip_name or 'Payslip'}.pdf".replace('/', '_')
                doc = slip.employee_id._archive_hr_document_pdf(
                    'cyllo_payroll_management.report_employee_payslip_report',
                    slip.id,
                    filename,
                    workspace_name=_('HR & Payroll'),
                    description=_('Payslip %s (%s - %s)') % (slip.reference, slip.start_date, slip.to_date),
                )
                if doc and not self.env.context.get('tracking_disable'):
                    slip.message_post(
                        body=_("Payslip PDF archived to Document Workspace '%s': %s.") % (
                            doc.workspace_id.name, doc.name
                        ),
                        subtype_xmlid='mail.mt_note',
                    )
            if all(s.state == 'paid' for s in slip.employee_payslip_batch_id.employee_payslip_ids):
                slip.employee_payslip_batch_id.write({'state': 'paid'})

    def action_cancel(self):
        """ Cancel payslip, its journal entry, and related payments """
        for slip in self:
            slip._reverse_salary_attachments()
            if not slip.credit_note and slip.expense_sheet_ids:
                slip.expense_sheet_ids.filtered(
                    lambda exp: exp.payslip_id == slip
                ).sudo().write({'payslip_id': False})
            move = slip.account_move_id
            if move:
                reconciled_lines = move.line_ids._all_reconciled_lines()
                payments = reconciled_lines.mapped('payment_id').filtered(
                    lambda p: p)
                payments_to_cancel = payments.filtered(
                    lambda p: p.state not in ('cancel', 'canceled'))
                if payments_to_cancel:
                    payments_to_cancel.action_cancel()
                move.line_ids.filtered(
                    lambda l: l.matched_debit_ids or l.matched_credit_ids
                ).remove_move_reconcile()
                if move.state == 'posted':
                    move.button_draft()
                if move.state == 'draft':
                    move.button_cancel()
            # a cancelled payslip paid nothing: offer the commission again
            slip.commission_report_ids.write({'report_to_payslip': True})
        return self.write({'state': 'cancel'})

    def action_set_draft(self):
        """ Set the payslip and its journal entry to draft """
        for slip in self:
            slip._reverse_salary_attachments()
            if not slip.credit_note and slip.expense_sheet_ids:
                slip.expense_sheet_ids.filtered(
                    lambda exp: exp.payslip_id == slip
                ).sudo().write({'payslip_id': False})
            move = slip.account_move_id
            if move:
                move.line_ids.filtered(
                    lambda l: l.matched_debit_ids or l.matched_credit_ids
                ).remove_move_reconcile()
                if move.state != 'draft':
                    move.button_draft()
                move.write({'line_ids': [fields.Command.clear()]})
            # the commission is unpaid again: mark it, or recomputing drops it
            slip.commission_report_ids.write({'report_to_payslip': True})
        return self.write({'state': 'draft'})

    def action_refund(self):
        """Refunds the payslip"""
        refund_payslips = []
        for payslip in self:
            # Create a copy of the payslip with credit_note set to True
            refund_vals = {
                'credit_note': True,
                'payslip_name': _('Refund: ') + payslip.payslip_name,
                'contract_id': payslip.contract_id.id,
                'state': 'draft'
            }
            refund_payslip = payslip.copy(refund_vals)
            refund_payslip.parent_id = self.id

            # Generate reference for the refund payslip
            reference = refund_payslip.reference or self.env[
                'ir.sequence'].next_by_code('employee.payslip')
            refund_payslip.write({'reference': reference})

            # Reverse worked days and input lines
            for worked_day in refund_payslip.employee_worked_days_ids:
                worked_day.write(
                    {'days': -worked_day.days, 'hour': -worked_day.hour})
            for payslip_input in refund_payslip.employee_payslip_input_ids:
                payslip_input.write({'amount': -payslip_input.amount})
            for payslip_line in refund_payslip.employee_payslip_line_ids:
                payslip_line.write({'amount': -payslip_line.amount,
                                    'total': -payslip_line.total})
            refund_payslips.append(refund_payslip)

        # Define views
        refund_form_view = self.env.ref(
            'cyllo_payroll_management.view_employee_payslip_form', False)
        refund_tree_view = self.env.ref(
            'cyllo_payroll_management.view_employee_payslip_tree', False)

        # Return action
        return {
            'name': _("Refund Payslip"),
            'view_mode': 'list, form',
            'res_id': refund_payslips[0].id,
            'res_model': 'employee.payslip',
            'type': 'ir.actions.act_window',
            'target': 'current',
            'domain': [('parent_id', '=', self.id)],
            'views': [(refund_form_view.id, 'form'),
                      (refund_tree_view.id, 'list')],
            'context': {}
        }

    def _get_bank_payout_splits(self, total_amount):
        """Split a positive net payout across employee bank accounts using salary_distribution."""
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        if not self.employee_id or total_amount <= 0:
            return []
        accounts = self.employee_id.sudo().bank_account_ids
        trusted = accounts.filtered(lambda b: b.allow_out_payment)
        if trusted:
            accounts = trusted
        if len(accounts) <= 1:
            return [(accounts, currency.round(total_amount))] if accounts else []

        dist = self.employee_id.sudo().salary_distribution or {}
        ordered_accounts = sorted(
            accounts,
            key=lambda acc: dist.get(str(acc.id), {}).get('sequence', float('inf')),
        )

        splits = []
        remaining = currency.round(total_amount)

        # Fixed-amount allocations first
        pct_accounts = []
        for acc in ordered_accounts:
            info = dist.get(str(acc.id), {})
            is_pct = info.get('amount_is_percentage', True)
            raw_amt = float(info.get('amount', 0.0) or 0.0)
            if not is_pct:
                alloc = currency.round(min(max(raw_amt, 0.0), max(remaining, 0.0)))
                if not currency.is_zero(alloc):
                    splits.append((acc, alloc))
                    remaining = currency.round(remaining - alloc)
            else:
                pct_accounts.append((acc, max(raw_amt, 0.0)))

        # Percentage allocations over the remaining balance
        if pct_accounts and not currency.is_zero(remaining):
            total_pct = sum(pct for _, pct in pct_accounts)
            if total_pct > 0:
                pct_pool = remaining
                for idx, (acc, pct) in enumerate(pct_accounts):
                    if idx == len(pct_accounts) - 1:
                        alloc = remaining
                    else:
                        alloc = currency.round(pct_pool * (pct / total_pct))
                        alloc = min(alloc, remaining)
                    if not currency.is_zero(alloc):
                        splits.append((acc, alloc))
                        remaining = currency.round(remaining - alloc)
            elif splits:
                last_acc, last_amt = splits[-1]
                splits[-1] = (last_acc, currency.round(last_amt + remaining))
                remaining = 0.0

        # Ensure rounding/remainder never drops funds
        if not currency.is_zero(remaining) and splits:
            last_acc, last_amt = splits[-1]
            splits[-1] = (last_acc, currency.round(last_amt + remaining))

        return splits

    def action_create_entry(self):
        """ To create the account moves for the payslip """
        net_rule = self.structure_id.employee_salary_rule_ids.filtered(
            lambda r: r.code == "NET")
        if not net_rule or not net_rule.account_credit_id:
            raise UserError(
                _('The NET salary rule or its credit account is not properly configured.'))
        for payslip in self:
            if not payslip.account_move_id:
                account_move_vals = {'state': 'draft', 'date': payslip.to_date,
                                     'journal_id': payslip.journal_id.id}
                if payslip.is_batch_payslip:
                    account_move_vals['ref'] = payslip.batch_payslip_name
                else:
                    account_move_vals['ref'] = payslip.reference
                account_move = payslip.account_move_id.create(account_move_vals)
                payslip.account_move_id = account_move.id
            line_ids = []
            for line in payslip.employee_payslip_line_ids:
                if not line.account_credit_id and not line.account_debit_id:
                    continue
                if line.account_credit_id:
                    if line.code == "NET" and line.total > 0:
                        bank_splits = payslip._get_bank_payout_splits(line.total)
                    else:
                        bank_splits = []

                    if len(bank_splits) > 1:
                        for bank_acc, split_amt in bank_splits:
                            line_vals = {
                                'name': f"{line.name} ({bank_acc.account_number})",
                                'account_id': line.account_credit_id.id,
                                'debit': 0.0,
                                'credit': split_amt,
                                'move_id': payslip.account_move_id.id,
                                'partner_id': payslip.employee_id.work_contact_id.id,
                            }
                            if payslip.is_batch_payslip:
                                line_vals['batch_id'] = self.batch
                            line_ids.append(fields.Command.create(line_vals))
                    else:
                        credit_amt = line.total if line.total > 0 else 0.0
                        debit_amt = -line.total if line.total < 0 else 0.0
                        line_vals = {
                            'name': line.name,
                            'account_id': line.account_credit_id.id,
                            'debit': debit_amt,
                            'credit': credit_amt,
                            'move_id': payslip.account_move_id.id,
                            'partner_id': payslip.employee_id.work_contact_id.id if line.code == "NET" else False,
                        }
                        if payslip.is_batch_payslip:
                            line_vals['batch_id'] = self.batch
                        line_ids.append(fields.Command.create(line_vals))
                if line.account_debit_id:
                    debit_amt = line.total if line.total > 0 else 0.0
                    credit_amt = -line.total if line.total < 0 else 0.0
                    line_vals = {
                        'name': line.name,
                        'account_id': line.account_debit_id.id,
                        'debit': debit_amt,
                        'credit': credit_amt,
                        'move_id': payslip.account_move_id.id,
                        'partner_id': payslip.employee_id.work_contact_id.id if line.code == "NET" else False,
                    }
                    if payslip.is_batch_payslip:
                        line_vals['batch_id'] = self.batch
                    line_ids.append(fields.Command.create(line_vals))
            payslip.account_move_id.line_ids = line_ids
            # Reset report flag for commissions
            if payslip.commission_report_ids:
                payslip.commission_report_ids.write({'report_to_payslip': False})
                
            payslip.write({'state': 'done'})
            payslip._compute_is_attachment_paid()
            payslip._compute_date_warning_message()
            preflight_warnings = payslip._get_preflight_warnings()
            if preflight_warnings and not self.env.context.get('tracking_disable'):
                payslip.message_post(
                    body=_("Pre-flight payroll warnings detected:\n- %s") % "\n- ".join(preflight_warnings),
                    subtype_xmlid='mail.mt_note',
                )

    def action_view_attendance(self):
        """To view corresponding attendance of the employee"""
        return {
            'name': 'Attendance',
            'view_mode': 'list,form',
            'res_model': 'hr.attendance',
            'type': 'ir.actions.act_window',
            'domain': [('employee_id', '=', self.employee_id.id)],
        }

    def action_view_refund(self):
        """To view corresponding refund of the employee payslip"""
        return {
            'name': 'Refunds',
            'view_mode': 'list,form',
            'res_model': 'employee.payslip',
            'type': 'ir.actions.act_window',
            'domain': [('parent_id', '=', self.id)],
        }

    def action_view_work_entry(self):
        """To view the work entries of the payslip.

        Odoo 20 no longer stores `hr.work.entry` records, so the entries
        (generated on the fly by the contract) are shown through their
        worked-day lines of the payslip."""
        self.ensure_one()
        return {
            'name': 'Work Entry',
            'view_mode': 'list,form',
            'res_model': 'employee.worked.days',
            'type': 'ir.actions.act_window',
            'domain': [('employee_payslip_id', '=', self.id)],
        }

    def action_view_journal_entry(self):
        """Open the journal entry of the payslip"""
        self.ensure_one()
        return {
            'name': _('Journal Entry'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'res_id': self.account_move_id.id,
        }

    def action_link_expenses(self):
        """Link expense sheets to this payslip after computation"""
        for payslip in self:
            if payslip.expense_sheet_ids:
                payslip.expense_sheet_ids.write({'payslip_id': payslip.id})

    def action_link_commissions(self):
        """Link commission reports to this payslip after computation"""
        for payslip in self:
            if payslip.commission_report_ids:
                payslip.commission_report_ids.write({'payslip_id': payslip.id})

    def action_validate(self):
        """Compute uncomputed draft payslips if needed, create draft journal entries, and validate."""
        to_compute = self.filtered(
            lambda s: not s.employee_payslip_line_ids and not s.credit_note
        )
        if to_compute:
            to_compute.action_compute_sheet()
        return self.action_create_entry()

    def action_compute_sheet(self):
        """Compute the salary details for the selected employee."""
        for payslip in self:
            payslip._onchange_employee_id()
            if payslip.structure_id:
                payslip.employee_payslip_line_ids.unlink()
                contract_ids = payslip.contract_id.id or self.get_employee_contract(
                    payslip.employee_id, payslip.start_date, payslip.to_date)
                payslip.action_link_expenses()
                self.gratuity_settlement_id = False
                if self.gratuity_settlement_ids:
                    self.gratuity_settlement_id = self.gratuity_settlement_ids[
                        0]
                payslip.action_link_commissions()
                lines = [fields.Command.create(line) for line in
                         self._get_payslip_lines(contract_ids, payslip)]
                payslip.sudo().write({'employee_payslip_line_ids': lines})
                payslip._compute_date_warning_message()
            else:
                raise ValidationError(_('Missing salary structure'))

    def get_date_from_schedule_pay(self):
        """ To get the end date from the scheduled pay of salary structure"""
        time_difference = timedelta(days=1)
        if self.structure_id.schedule_pay == 'daily':
            time_difference = timedelta(days=1)
        elif self.structure_id.schedule_pay == 'weekly':
            time_difference = relativedelta(weeks=1, days=-1)
        elif self.structure_id.schedule_pay == 'monthly':
            time_difference = relativedelta(months=1, days=-1)
        return time_difference

    @api.model
    def get_employee_contract(self, employee_id, start_date, to_date):
        """Get the contract of the employee based on certain conditions"""
        contracts = self.env['hr.version'].sudo().search([
            ('employee_id', '=', employee_id.id), ('payroll_state', '=', 'open'), '|',
            '&', ('date_start', '<=', start_date),
            '|', ('date_end', '>=', to_date), ('date_end', '=', False),
            '&', ('date_end', '>=', start_date), ('date_start', '<=', to_date)])
        return contracts.ids

    def _get_matching_salary_attachments(self, employee, date_from, date_to, structure=False):
        """Return running payslip adjustments applicable to the employee and payslip period."""
        if not employee or not date_to:
            return self.env['employee.salary.attachment']
        attachments = self.env['employee.salary.attachment'].sudo().search([
            ('employee_id', '=', employee.id),
            ('start_date', '<=', date_to),
            ('state', '=', 'running'),
        ])
        contract_end = employee.version_id.date_end if employee.version_id else False
        structure_rule_ids = set()
        if structure:
            parent_structures = self.env['employee.salary.structure'].sudo().browse(
                structure._get_parent_structure().ids
            )
            structure_rule_ids = set(parent_structures.mapped('employee_salary_rule_ids').ids)
        return attachments.filtered(
            lambda att: att.active_amount > 0
            and (
                not att.is_recurring
                or att.until_mode != 'specific_date'
                or not att.end_date
                or not date_from
                or att.end_date >= date_from
            )
            and (
                not att.is_recurring
                or att.until_mode != 'end_of_contract'
                or not contract_end
                or not date_from
                or contract_end >= date_from
            )
            and (
                not structure
                or (
                    att.employee_payslip_other_input_id
                    and (
                        not att.employee_payslip_other_input_id.structure_ids
                        or structure in att.employee_payslip_other_input_id.structure_ids
                    )
                )
                or (
                    not att.employee_payslip_other_input_id
                    and att.salary_rule_id
                    and att.salary_rule_id.id in structure_rule_ids
                )
            )
        )

    def get_input_line_ids(self, employee, date_from, date_to):
        """To get the other input values"""
        input_line_values = []
        attachment = self._get_matching_salary_attachments(
            employee, date_from, date_to, self.structure_id
        )
        attachment_types = list(
            attachment.mapped('employee_payslip_other_input_id'))
        for record in attachment_types:
            attachments = attachment.filtered(
                lambda att: att.employee_payslip_other_input_id == record)
            rule = attachments.mapped('salary_rule_id')[:1]
            input_line_values.append({
                'type_id': record.id,
                'salary_rule_id': rule.id if rule else False,
                'code': record.code,
                'amount': sum(attachments.mapped('active_amount')),
                'payslip_id': self.id,
                'is_attachment': True,
            })
        direct_rule_attachments = attachment.filtered(
            lambda att: not att.employee_payslip_other_input_id and att.salary_rule_id
        )
        for rule in direct_rule_attachments.mapped('salary_rule_id'):
            rule_atts = direct_rule_attachments.filtered(lambda att: att.salary_rule_id == rule)
            input_line_values.append({
                'salary_rule_id': rule.id,
                'code': rule.code,
                'amount': sum(rule_atts.mapped('active_amount')),
                'payslip_id': self.id,
                'is_attachment': True,
            })
        expense_sheets = self.env['hr.expense'].sudo().search([
            ('employee_id', '=', employee.id),
            ('state', '=', 'approved'),
            ('report_to_payslip', '=', True),
            '|',
            ('payslip_id', '=', False),  # Not yet included in any payslip
            ('payslip_id', '=', self.id),  # Not yet included in other payslip
        ])

        if expense_sheets:
            total_expense_amount = sum(expense_sheets.mapped('total_amount'))
            expense_input_type = self.env.ref(
                'cyllo_payroll_management.employee_payslip_other_input_expense_reimbursement'
            )
            input_line_values.append({
                'type_id': expense_input_type.id,
                'code': expense_input_type.code,
                'amount': total_expense_amount,
                'payslip_id': self.id,
                'is_attachment': False
            })
            # Store expense sheets for reference
            for expense in expense_sheets:
                self.expense_sheet_ids = [(4, expense.id)]

        if employee.user_id:
            # Search for commissions manually marked for the next payslip
            commission_reports = self.env['commission.report'].sudo().search([
                ('user_id', '=', employee.user_id.id),
                ('plan_id.state', '=', 'approved'),
                ('report_to_payslip', '=', True),
                ('remaining_amount', '>', 0)
            ])

            if commission_reports:
                commission_input_type = self.env.ref(
                    'cyllo_payroll_management.employee_payslip_other_input_commission',
                    raise_if_not_found=False
                )
                if commission_input_type:
                    # one line per report, linked to it: that is how the report
                    # knows what has been paid, and how a recompute recognises
                    # the line as generated instead of adding a second one
                    for report in commission_reports:
                        input_line_values.append({
                            'type_id': commission_input_type.id,
                            'code': commission_input_type.code,
                            'amount': report.remaining_amount,
                            'payslip_id': self.id,
                            'is_attachment': False,
                            'commission_report_id': report.id,
                        })
                    self.commission_report_ids = commission_reports

        # Add advance salary deductions
        advances = self.env['hr.advance.salary'].get_active_advances_for_employee(
            employee.id, date_from
        )
        if advances:
            deduction_input_type = self.env.ref(
                'cyllo_payroll_management.employee_payslip_other_input_deduction',
                raise_if_not_found=False
            )
            if not deduction_input_type:
                deduction_input_type = self.env['employee.payslip.other.input'].sudo().search([('code', '=', 'DED')], limit=1)

            if deduction_input_type:
                for advance in advances:
                    # Deduction starts from the NEXT month after approval
                    approval_start_of_month = advance.approval_date.replace(day=1)
                    payslip_start_of_month = date_from.replace(day=1)
                    
                    if advance.approval_date and payslip_start_of_month >= approval_start_of_month:
                        # Calculate deduction using the helper method from the model
                        deduction = min(advance._get_monthly_deduction_amount(contract=self.contract_id), advance.remaining_amount)

                        if deduction > 0:
                            # Link to or create a schedule line
                            payslip_month = date_from.replace(day=1)
                            schedule_line = self.env['hr.advance.salary.line'].sudo().search([
                                ('advance_id', '=', advance.id),
                                ('date', '=', payslip_month),
                                ('payslip_id', 'in', [False, self.id])
                            ], limit=1)
                            
                            if not schedule_line:
                                schedule_line = self.env['hr.advance.salary.line'].sudo().create({
                                    'advance_id': advance.id,
                                    'date': payslip_month,
                                    'amount': deduction,
                                    'payslip_id': self.id,
                                })
                            else:
                                schedule_line.sudo().write({
                                    'payslip_id': self.id,
                                    'amount': deduction, # Update planned amount with actual
                                })

                            input_line_values.append({
                                'type_id': deduction_input_type.id,
                                'code': deduction_input_type.code,
                                'amount': deduction,
                                'payslip_id': self.id,
                                'is_attachment': False,
                                'advance_salary_id': advance.id,
                            })
        return input_line_values

    @api.model
    def get_worked_day_lines(self, employee_id, start_date, to_date,
                             employee_contract):
        """Calculate the worked days and work entries"""
        work_entry_values = []
        # Odoo 20 computes the work entries on the fly (nothing is stored)
        work_entries = employee_contract.sudo().generate_work_entries(
            start_date, to_date)
        hours_per_day = employee_contract.resource_calendar_id.hours_per_day
        entry_types = self.env['hr.work.entry.type']
        for work in work_entries:
            entry_types |= work['work_entry_type_id']
        for record in entry_types:
            work_time = sum(work['duration'] for work in work_entries if
                            work['work_entry_type_id'] == record)
            days = self.calculate_days(work_time, hours_per_day,
                                       record.round_days, record.round_type)
            work_entry_values.append({
                'type': record.name,
                'work_entry_type_id': record.id,
                'sequence': record.sequence,
                'code': record.code,
                'days': days,
                'hour': work_time,
                'contract_id': employee_contract.id,
            })
        return work_entry_values

    def calculate_days(self, work_time, hours_per_day, round_days, round_type):
        """Calculate the days based on work time and hours per day"""
        days = round(work_time / hours_per_day, 5) if hours_per_day else 0
        if round_days == 'half':
            days = self.round_days_half(days, round_type)
        elif round_days == 'full':
            days = self.round_days_full(days, round_type)
        return days

    def round_days_half(self, days, round_type):
        """Round days to the nearest half"""
        if round_type == 'down':
            days = math.floor(days * 2) / 2
        elif round_type == 'up':
            days = math.ceil(days * 2) / 2
        else:
            decimal_part = days - int(days)
            if 0.25 <= decimal_part < 0.5:
                days = math.ceil(days * 2) / 2
            elif decimal_part >= 0.75:
                days = math.ceil(days * 2) / 2
            else:
                days = math.floor(days * 2) / 2
        return days

    def round_days_full(self, days, round_type):
        """Round days to the nearest full"""
        if round_type == 'down':
            days = math.floor(days)
        elif round_type == 'up':
            days = math.ceil(days)
        else:
            decimal_part = days - int(days)
            if decimal_part >= 0.5:
                days = math.ceil(days)
            else:
                days = math.floor(days)
        return days

    @api.model
    def _get_payslip_lines(self, contract_ids, payslip):
        """ Method to calculate salary line when computing the sheet"""

        def _sum_salary_rule_category(localdict, category, amount):
            """To get the all items based on the python code"""
            if category.parent_id:
                localdict = _sum_salary_rule_category(localdict,
                                                      category.parent_id,
                                                      amount)
            localdict['categories'].dict[category.code] = (
                        category.code in localdict[
                    'categories'].dict and localdict['categories'].dict[
                            category.code] + amount or amount)
            return localdict

        class BrowsableObject(object):
            """A browsable object capable of dynamically retrieving attributes. The `__getattr__} method can be
            used to obtain specific attributes of an object, which this class represents. The value of the property
            is returned if it is present in the dictionary; if not, a default value of 0.0 is returned."""

            def __init__(self, employee_id, dict, env):
                """Initialize the BrowsableObject.
                   @param employee_id (int): The employee ID associated with the
                   object.
                   @param dict (dict): The dictionary containing attributes and
                   their corresponding values.
                   @param env (env): The Odoo environment for the object.
                   """
                self.employee_id = employee_id
                self.dict = dict
                self.env = env

            def __getattr__(self, attr):
                """Get the value of the requested attribute.
                    @param attr(str): The name of the attribute to retrieve.
                    @return (float): The value of the requested attribute or
                    0.0 if not found. """
                return attr in self.dict and self.dict.__getitem__(attr) or 0.0

        class InputLine(BrowsableObject):
            """A class that will be used into the python code, mainly for usability purposes"""

            def sum(self, code, from_date, to_date=None):
                to_date = fields.Date.today() if to_date is None else to_date
                self.env.flush_all()
                self.env.cr.execute("""
                                    SELECT sum(pi.amount) as sum
                                    FROM employee_payslip as hp
                                    JOIN employee_payslip_input as pi ON hp.id = pi.payslip_id
                                    LEFT JOIN employee_payslip_other_input as oi ON oi.id = pi.type_id
                                    WHERE hp.employee_id = %s
                                      AND hp.state IN ('done', 'paid')
                                      AND hp.start_date >= %s
                                      AND hp.to_date <= %s
                                      AND COALESCE(pi.code, oi.code) = %s""",
                                    (self.employee_id, from_date, to_date,
                                     code))
                return self.env.cr.fetchone()[0] or 0.0

        class WorkedDays(BrowsableObject):
            """A class that will be used into the python code, mainly for usability purposes """

            def _sum(self, code, from_date, to_date=None):
                to_date = fields.Date.today() if to_date is None else to_date

                self.env.flush_all()
                self.env.cr.execute("""
                                    SELECT sum(pi.days) as number_of_days,
                                           sum(pi.hour) as number_of_hours
                                    FROM employee_payslip as hp
                                    JOIN employee_worked_days as pi ON hp.id = pi.employee_payslip_id
                                    JOIN hr_work_entry_type as wet ON wet.id = pi.work_entry_type_id
                                    WHERE hp.employee_id = %s
                                      AND hp.state IN ('done', 'paid')
                                      AND hp.start_date >= %s
                                      AND hp.to_date <= %s
                                      AND wet.code = %s""",
                                    (self.employee_id, from_date, to_date,
                                     code))
                return self.env.cr.fetchone()

            def sum(self, code, from_date, to_date=None):
                res = self._sum(code, from_date, to_date)
                return res and res[0] or 0.0

            def sum_hours(self, code, from_date, to_date=None):
                res = self._sum(code, from_date, to_date)
                return res and res[1] or 0.0

        class Payslips(BrowsableObject):
            """A class that will be used into the python code, mainly for usability purposes"""

            def sum(self, code, from_date, to_date=None):
                to_date = fields.Date.today() if to_date is None else to_date
                self.env.flush_all()
                self.env.cr.execute("""SELECT sum(
                                                      case
                                                          when COALESCE(hp.credit_note, FALSE) = FALSE
                                                              then (pl.total)
                                                          else (-pl.total) end)
                                       FROM employee_payslip as hp
                                       JOIN employee_payslip_line as pl ON hp.id = pl.employee_payslip_id
                                       JOIN employee_salary_rule as sr ON sr.id = pl.employee_salary_rule_id
                                       WHERE hp.employee_id = %s
                                         AND hp.state IN ('done', 'paid')
                                         AND hp.start_date >= %s
                                         AND hp.to_date <= %s
                                         AND sr.code = %s""",
                                    (self.employee_id, from_date, to_date,
                                     code))
                res = self.env.cr.fetchone()
                return res and res[0] or 0.0

        # This functions and the variable are used to compute the salary rules
        # based on the conditions that we have given inside the rules
        result_dict = {}
        rules_dict = {}
        worked_days_dict = {}
        inputs_dict = {}
        blacklist = []
        for worked_days_line in payslip.employee_worked_days_ids:
            worked_days_dict[worked_days_line.code] = worked_days_line
        inputs_dict = {}
        direct_rule_adjustments = {}
        for line in payslip.employee_payslip_input_ids:
            if line.code:
                inputs_dict[line.code] = inputs_dict.get(line.code, 0.0) + line.amount
            if line.salary_rule_id:
                direct_rule_adjustments[line.salary_rule_id.id] = (
                    direct_rule_adjustments.get(line.salary_rule_id.id, 0.0) + line.amount
                )
        for att in payslip.salary_attachment_ids.sudo().filtered(
            lambda a: not a.employee_payslip_other_input_id and a.salary_rule_id and a.state == 'running'
        ):
            rule = att.salary_rule_id
            if rule.id not in direct_rule_adjustments:
                direct_rule_adjustments[rule.id] = att.active_amount
                if rule.code and rule.code not in inputs_dict:
                    inputs_dict[rule.code] = att.active_amount

        categories = BrowsableObject(payslip.employee_id.id, {}, self.env)

        inputs = InputLine(payslip.employee_id.id, inputs_dict, self.env)

        worked_days = WorkedDays(payslip.employee_id.id, worked_days_dict,
                                 self.env)

        payslips = Payslips(payslip.employee_id.id, payslip, self.env)

        rules = BrowsableObject(payslip.employee_id.id, rules_dict, self.env)

        baselocaldict = {'categories': categories, 'rules': rules,
                         'payslip': payslips,
                         'worked_days': worked_days, 'inputs': inputs}

        contracts = self.env['hr.version'].sudo().browse(contract_ids)

        if len(contracts) == 1 and payslip.structure_id:
            structure_ids = list(
                set(payslip.structure_id._get_parent_structure().ids))

        else:
            structure_ids = contracts.get_all_structures()

        rule_ids = self.env['employee.salary.structure'].sudo().browse(
            structure_ids)._get_all_rules()

        sorted_rule_ids = [id for id, sequence in
                           sorted(rule_ids, key=lambda x: x[1])]

        sorted_rules = self.env['employee.salary.rule'].browse(sorted_rule_ids)

        for contract in contracts:
            employee = contract.employee_id
            localdict = dict(baselocaldict, employee=employee,
                             contract=contract)
            for rule in sorted_rules:

                key = rule.code + '-' + str(contract.id)
                localdict['result'] = None
                localdict['result_qty'] = 1.0
                localdict['result_rate'] = 100
                if rule._satisfy_condition(
                        localdict) and rule.id not in blacklist:
                    amount, qty, rate = rule._compute_rule(localdict)
                    if (
                        rule.id in direct_rule_adjustments
                        and rule.amount_select == 'fix'
                        and not rule.amount_fix
                    ):
                        amount = direct_rule_adjustments[rule.id]
                    previous_amount = rule.code in localdict and localdict[
                        rule.code] or 0.0
                    tot_rule = amount * qty * rate / 100.0
                    localdict[rule.code] = tot_rule
                    rules_dict[rule.code] = rule
                    localdict = _sum_salary_rule_category(localdict,
                                                          rule.category_id,
                                                          tot_rule - previous_amount)
                    result_dict[key] = {
                        'employee_salary_rule_id': rule.id,
                        'contract_id': contract.id,
                        'name': rule.name,
                        'code': rule.code,
                        'category_id': rule.category_id.id,
                        'sequence': rule.sequence,
                        'appears_on_payslip': rule.appears_on_payslip,
                        'condition_select': rule.condition_select,
                        'condition_python': rule.condition_python,
                        'condition_range': rule.condition_range,
                        'condition_range_min': rule.condition_range_min,
                        'condition_range_max': rule.condition_range_max,
                        'amount_select': rule.amount_select,
                        'amount_fix': rule.amount_fix,
                        'amount_python_compute': rule.amount_python_compute,
                        'amount_percentage': rule.amount_percentage,
                        'amount_percentage_base': rule.amount_percentage_base,
                        'partner_id': rule.partner_id.id,
                        'amount': amount,
                        'employee_id': contract.employee_id.id,
                        'quantity': qty,
                        'rate': rate,
                    }
                else:
                    blacklist += [id for id, seq in
                                  rule._recursive_search_of_rules()]
        return list(result_dict.values())

    def get_batch_payslips(self, date_from, date_to, employee_id=False,
                           contract_id=False):
        """To get the batch payslip"""
        res = {
            'value': {
                'employee_payslip_line_ids': [],
                'employee_payslip_input_ids': [fields.Command.delete(x) for x in
                                               self.employee_payslip_input_ids.ids],
                'employee_worked_days_ids': [fields.Command.delete(x) for x in
                                             self.employee_worked_days_ids.ids],
                'payslip_name': '',
                'contract_id': False,
                'structure_id': False,
            }
        }
        if not (employee_id and date_from and date_to):
            return res
        ttyme = datetime.combine(fields.Date.from_string(date_from), time.min)
        employee = self.env['hr.employee'].browse(employee_id)
        locale = self.env.context.get('lang') or 'en_US'
        payslip_name = _('Pay Slip of %s for %s') % (employee.name, str(
            babel.dates.format_date(
                date=ttyme, format='MMMM-y', locale=locale)))
        res['value'].update({'payslip_name': payslip_name,
                             'company_id': employee.company_id.id})
        if not contract_id:
            contract = self.get_employee_contract(employee, date_from, date_to)
            if not contract:
                return res
            res['value'].update({'contract_id': contract})
        contract_id = self.env['hr.version'].sudo().browse(contract)
        structure = contract_id.employee_salary_structure_id
        if not structure:
            return res
        employee_worked_days_line_ids = self.get_worked_day_lines(employee,
                                                                  date_from,
                                                                  date_to,
                                                                  contract_id)
        matching_attachments = self._get_matching_salary_attachments(
            employee, date_from, date_to, structure
        )
        employee_input_line_ids = self.get_input_line_ids(employee, date_from, date_to)
        res['value'].update({'structure_id': structure.id,
                             'salary_attachment_ids': [fields.Command.set(matching_attachments.ids)],
                             'employee_worked_days_ids': employee_worked_days_line_ids,
                             'employee_payslip_input_ids': employee_input_line_ids})
        return res


class EmployeeWorkedDays(models.Model):
    """To get the worked days and hours of the employee"""
    _name = 'employee.worked.days'
    _description = 'Employee Worked Days'

    type = fields.Char(string='Name')
    days = fields.Float(string='Working Days')
    hour = fields.Float(string='Working Hours')
    company_id = fields.Many2one('res.company', required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(comodel_name='res.currency', default=lambda
        self: self.env.company.currency_id.id)
    contract_id = fields.Many2one(required=True,
                                  related='employee_payslip_id.contract_id',
                                  help="The contract for which applied this input")
    work_entry_type_id = fields.Many2one('hr.work.entry.type', string='Type',
                                         help="The type of work entry")
    code = fields.Char(required=True, related='work_entry_type_id.code',
                       help="The code that can be used in the salary rules")
    color = fields.Integer(related='work_entry_type_id.color', string='Color')
    display_code = fields.Char(related='work_entry_type_id.display_code', string='Display Code')
    amount = fields.Float(string='Total Amount',
                          help='To add the cost to company',
                          compute='_compute_amount')
    sequence = fields.Integer(required=True, index=True, default=10,
                              help="Sequence of the work")
    is_paid = fields.Boolean(string='Paid Option',
                             help='Checking the work entry type is paid',
                             compute='_compute_is_paid', store=True)
    employee_payslip_id = fields.Many2one('employee.payslip', string='Payslip')

    @api.depends('hour', 'days', 'employee_payslip_id',
                 'employee_payslip_id.structure_id',
                 'employee_payslip_id.employee_id')
    def _compute_amount(self):
        """Compute the total amount"""
        for rec in self:
            amount = 0
            if rec.is_paid:
                if rec.contract_id and rec.contract_id.wage_type in ["hourly",
                                                                     "monthly",
                                                                     False]:
                    if rec.contract_id.wage_type == "hourly":
                        amount = rec.employee_payslip_id.contract_id.hourly_wage * rec.hour
                    elif rec.contract_id.wage_type == "monthly" or not rec.contract_id.wage_type:
                        total_worked_hours = abs(
                            rec.employee_payslip_id.total_worked_hours)
                        if total_worked_hours:
                            amount = rec.contract_id.wage * rec.hour / total_worked_hours
            rec.amount = amount

    @api.depends('work_entry_type_id', 'employee_payslip_id',
                 'employee_payslip_id.structure_id',
                 'employee_payslip_id.employee_id')
    def _compute_is_paid(self):
        """Compute if the work entry is payable or not"""
        for record in self:
            if not record.employee_payslip_id.structure_id:
                record.is_paid = False
                continue
            unpaid_structure_ids = record.work_entry_type_id.unpaid_structure_ids.ids
            record.is_paid = record.employee_payslip_id.structure_id.id not in unpaid_structure_ids


class EmployeePayslipLine(models.Model):
    """To get the salary rules """

    _name = 'employee.payslip.line'
    _inherit = 'employee.salary.rule'
    _description = 'Employee Payslip Line'
    _order = 'contract_id, sequence'

    employee_payslip_id = fields.Many2one('employee.payslip',
                                          ondelete='cascade', required=True,
                                          help="To get te payslip values")
    employee_salary_rule_id = fields.Many2one('employee.salary.rule',
                                              string='Rule', required=True,
                                              help="To get the salary rule")
    name = fields.Char(string='Description', help='To add the name of the rule',
                       required=True, related='employee_salary_rule_id.name')
    code = fields.Char(help='To add the code', required=True,
                       related='employee_salary_rule_id.code')
    employee_id = fields.Many2one('hr.employee', required=True,
                                  help=" To Select the Employee")
    contract_id = fields.Many2one('hr.version', required=True, index=True,
                                  help="Choose the Contract")
    category_id = fields.Many2one('employee.salary.rule.category',
                                  string='Rule Category',
                                  help='To add the category', required=True)
    rate = fields.Float(string='Rate (%)',
                        help='To get the percentage value from payroll',
                        digits='Payroll Percentage',
                        default=100.0)
    amount = fields.Float(digits='Payroll Fixed Amount',
                          help='Amount To the payslip')
    quantity = fields.Float(default=1.0, digits='Payroll Fixed Amount',
                            help='Quantity in the payslip')
    total = fields.Float(compute='_compute_total',
                         help="Total of item applied to payslip",
                         digits='Payroll Fixed Amount',
                         store=True)
    account_debit_id = fields.Many2one(string='Debit Account',
                                       related='employee_salary_rule_id.account_debit_id',
                                       help='The debit account for journal entry posted')
    account_credit_id = fields.Many2one(string='Credit Account',
                                        related='employee_salary_rule_id.account_credit_id',
                                        help='The credit account for journal entry posted')

    @api.depends('quantity', 'amount', 'rate')
    def _compute_total(self):
        """The method is used to compute the total amount in the payslip"""
        for total in self:
            total.total = float(
                total.quantity) * total.amount * total.rate / 100

    @api.model_create_multi
    def create(self, vals_list):
        """ To makesure that there is contract exist at the time of creation"""
        for values in vals_list:
            if 'employee_id' not in values or 'contract_id' not in values:
                payslip = self.env['employee.payslip'].browse(
                    values.get('employee_payslip_id'))
                values['employee_id'] = values.get(
                    'employee_id') or payslip.employee_id.id
                values['contract_id'] = values.get(
                    'contract_id') or payslip.contract_id.id
                if not values['contract_id']:
                    raise ValidationError(
                        _('You need to set the contract for the salary line '))
        return super(EmployeePayslipLine, self).create(vals_list)


class EmployeePayslipInput(models.Model):
    """The input values for the payslip computation are stored in this model.
    Every record is an input related to a payslip, which may include
    additional customised elements, deductions, or allowances."""
    _name = 'employee.payslip.input'
    _description = 'Payslip Input'
    _order = 'payslip_id'

    payslip_id = fields.Many2one('employee.payslip', string='Pay Slip',
                                 ondelete='cascade', help="Payslip the input",
                                 index=True)
    salary_rule_id = fields.Many2one(
        'employee.salary.rule',
        string='Salary Rule',
        domain="[('available_in_adjustments', '=', True)]",
        help='Salary rule applied for this payslip input.',
    )
    rule_note = fields.Text(
        related='salary_rule_id.note',
        string='Rule Instructions',
        readonly=True,
    )
    type_id = fields.Many2one('employee.payslip.other.input',
                              help='The Type of other input in payslip',
                              domain="['|',('structure_ids','=',False), ('id','in',allowed_type_ids)]")
    allowed_type_ids = fields.Many2many(string='Allowed Input Type',
                                        help='The allowed input types for the current payslip',
                                        related='payslip_id.structure_id.other_input_line_type_ids')
    sequence = fields.Integer(required=True, index=True, default=10,
                              help="Sequence of salary rule the")
    code = fields.Char(required=True,
                       compute='_compute_code',
                       store=True,
                       readonly=False,
                       precompute=True,
                       help="The code that can be used in the salary rules")
    company_id = fields.Many2one('res.company', required=True,
                                 default=lambda self: self.env.company,
                                 help='Select the company')
    currency_id = fields.Many2one(related='company_id.currency_id',
                                  help='Currency of company')
    amount = fields.Monetary(help="It is used in computation.")
    is_attachment = fields.Boolean(string='Attachment Input',
                                   help='This enables the attachment')
    advance_salary_id = fields.Many2one(
        'hr.advance.salary',
        string='Advance Salary',
        help='Link to the advance salary record this deduction is for',
        ondelete='set null'
    )
    commission_report_id = fields.Many2one(
        'commission.report',
        string='Commission Report',
        help='Link to the commission report this input is for',
        ondelete='set null'
    )

    @api.depends('salary_rule_id', 'salary_rule_id.code', 'type_id', 'type_id.code')
    def _compute_code(self):
        """Derive input code from the selected salary rule or legacy input type."""
        for record in self:
            if record.salary_rule_id:
                record.code = record.salary_rule_id.code
            elif record.type_id:
                record.code = record.type_id.code

    @api.model
    def _resolve_rule_and_input_vals(self, vals):
        """Synchronize salary_rule_id and legacy type_id when either is provided."""
        vals = dict(vals)
        rule_model = self.env['employee.salary.rule'].sudo()
        other_input_model = self.env['employee.payslip.other.input'].sudo()

        rule_id = vals.get('salary_rule_id')
        type_id = vals.get('type_id')

        if rule_id and not type_id:
            rule = rule_model.browse(rule_id)
            if rule.code:
                vals.setdefault('code', rule.code)
                matched_input = other_input_model.search([('code', '=', rule.code)], limit=1)
                if matched_input:
                    vals['type_id'] = matched_input.id
        elif type_id and not rule_id:
            other_input = other_input_model.browse(type_id)
            if other_input.code:
                vals.setdefault('code', other_input.code)
                matched_rule = rule_model.search([('code', '=', other_input.code)], limit=1)
                if matched_rule:
                    vals['salary_rule_id'] = matched_rule.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        """Resolve matching salary_rule_id / type_id and code on creation."""
        normalized = [self._resolve_rule_and_input_vals(vals) for vals in vals_list]
        return super().create(normalized)

    def write(self, vals):
        """Keep salary_rule_id, type_id, and code synchronized on updates."""
        if 'salary_rule_id' in vals or 'type_id' in vals:
            vals = self._resolve_rule_and_input_vals(vals)
        return super().write(vals)

    @api.onchange('salary_rule_id')
    def _onchange_salary_rule_id(self):
        """Sync code and matching legacy input type from the selected salary rule."""
        if not self.salary_rule_id:
            return
        self.code = self.salary_rule_id.code
        if self.salary_rule_id.code:
            self.type_id = self.env['employee.payslip.other.input'].sudo().search(
                [('code', '=', self.salary_rule_id.code)], limit=1
            )

    @api.onchange('type_id')
    def _onchange_type_id(self):
        """Sync code and matching salary rule from the legacy input type."""
        if not self.type_id:
            return
        self.code = self.type_id.code
        if not self.salary_rule_id and self.type_id.code:
            self.salary_rule_id = self.env['employee.salary.rule'].sudo().search(
                [('code', '=', self.type_id.code)], limit=1
            )

    @api.constrains('salary_rule_id', 'type_id')
    def _check_rule_or_type(self):
        """Ensure each payslip input references a salary rule or legacy input type."""
        for record in self:
            if not record.salary_rule_id and not record.type_id:
                raise ValidationError(_("Please select a Salary Rule for this payslip input."))
