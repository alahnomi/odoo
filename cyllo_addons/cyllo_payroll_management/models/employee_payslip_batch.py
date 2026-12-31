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
import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import date_utils


class EmployeePayslipBatch(models.Model):
    """ The model is used to generate the payslip batch wise"""
    _name = 'employee.payslip.batch'
    _description = 'Employee Payslip Batches'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(required=True, help='Name for the batch payslip')
    employee_payslip_ids = fields.One2many('employee.payslip', 'employee_payslip_batch_id',
                                           string='The payslips that in the batch', help='Payslip related to this batch')
    state = fields.Selection([('draft', 'Draft'), ('confirm', 'Confirmed'), ('done', 'Done'), ('paid', 'Paid'),],
                             string='Status', index=True, readonly=True, copy=False,
                             default='draft', help='State of the batch')
    start_date = fields.Date(string='Date From', required=True, help="Start date of batch payslip period",
                             default=lambda self: fields.Date.to_string(date.today().replace(day=1)))
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    end_date = fields.Date(string='Date To', required=True, help="End date of batch payslip period",
                           compute='_compute_end_date')
    is_batch_payslip = fields.Boolean(string='Batch Payslip Enabled', default=False,
                                      help="If its checked, indicates that it generated batch payslip")
    journal_entry_count = fields.Integer(help='Count of journal entries of payslip',
                                         compute='_compute_journal_entry_count')
    batch_move_line = fields.Boolean(string='Batch Payroll Move Line', related='company_id.batch_move_line')
    payslip_send_mode = fields.Selection(
        related='company_id.payslip_send_mode',
        readonly=True,
    )

    @api.depends('start_date')
    def _compute_end_date(self):
        """ Compute method to calculate the end date of the batch payslip"""
        for record in self:
            if record.start_date:
                end_of_month = calendar.monthrange(record.start_date.year, record.start_date.month)[1]
                record.end_date = record.start_date.replace(day=end_of_month)
            else:
                record.end_date = date_utils.end_of(fields.Date.today(), 'month')

    @api.depends('employee_payslip_ids.account_move_id')
    def _compute_journal_entry_count(self):
        """Compute the number of journal entries of the batch"""
        for batch in self:
            batch.journal_entry_count = len(batch.employee_payslip_ids.account_move_id)

    def action_draft(self):
        """ To rest into draft"""
        self.employee_payslip_ids.action_set_draft()
        return self.write({'state': 'draft'})


    def action_generate_batch(self):
        """Open the wizard to select pay structure and department."""
        self.ensure_one()
        self.is_batch_payslip = True
        action = self.env["ir.actions.actions"]._for_xml_id(
            "cyllo_payroll_management.action_view_employee_payslip_batch_list")
        action['context'] = dict(
            self.env.context,
            default_batch_payslip_id=self.id,
            default_company_id=self.company_id.id,
        )
        return action

    def _get_valid_employees(self, start_date=False, end_date=False, department=False, structure=False, company=False):
        """Return active employees with a running contract matching the batch filters."""
        if self:
            self.ensure_one()
            start_date = start_date or self.start_date
            end_date = end_date or self.end_date
            company = company or self.company_id or self.env.company
        else:
            company = company or self.env.company

        domain = [
            ('employee_id', '!=', False),
            ('employee_id.active', '=', True),
            ('payroll_state', '=', 'open'),
        ]
        if structure:
            domain.append(('employee_salary_structure_id', '=', structure.id))
        else:
            domain.append(('employee_salary_structure_id', '!=', False))
        if company:
            domain.append(('company_id', '=', company.id))
        if department:
            domain.append(('employee_id.department_id', 'child_of', department.id))
        if start_date and end_date:
            domain += [
                '|',
                '&', ('date_start', '<=', start_date),
                '|', ('date_end', '>=', end_date), ('date_end', '=', False),
                '&', ('date_end', '>=', start_date), ('date_start', '<=', end_date),
            ]
        versions = self.env['hr.version'].sudo().search(domain)
        return versions.mapped('employee_id')

    def _generate_payslips_for_employees(self, employees, from_date, to_date, structure=False, department=False):
        """Create and compute payslips for the given employees on this batch."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_("Payslips can only be generated for a batch in Draft state."))
        if not employees:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))

        from_date = from_date or self.start_date
        to_date = to_date or self.end_date
        if from_date and to_date and from_date > to_date:
            raise UserError(_("The start date must be before or equal to the end date."))

        valid_employees = self._get_valid_employees(
            start_date=from_date,
            end_date=to_date,
            department=department,
            structure=structure,
        )
        eligible_employees = employees & valid_employees
        if not eligible_employees:
            raise UserError(_(
                "No selected employees have an active running contract matching the chosen filters and period."
            ))

        self.employee_payslip_ids.unlink()
        self.is_batch_payslip = True
        salary_journal_id = self.env.ref('cyllo_payroll_management.account_journal_salaries').id

        payslips = self.env['employee.payslip']
        for employee in eligible_employees:
            payslip_data = self.env['employee.payslip'].get_batch_payslips(
                from_date, to_date, employee.id, contract_id=False
            )
            contract_ids = payslip_data['value'].get('contract_id') or []
            contract_id = self.env['hr.version'].browse(contract_ids[:1])
            structure_id = (structure.id if structure else False) or payslip_data['value'].get('structure_id')
            if not (contract_id and structure_id):
                continue
            res = {
                'employee_id': employee.id,
                'payslip_name': payslip_data['value'].get('payslip_name'),
                'structure_id': structure_id,
                'contract_id': contract_id.id,
                'employee_payslip_batch_id': self.id,
                'salary_attachment_ids': payslip_data['value'].get('salary_attachment_ids', []),
                'employee_payslip_input_ids': [
                    fields.Command.create(x) for x in payslip_data['value'].get('employee_payslip_input_ids', [])
                ],
                'employee_worked_days_ids': [
                    fields.Command.create(x) for x in payslip_data['value'].get('employee_worked_days_ids', [])
                ],
                'start_date': from_date,
                'to_date': to_date,
                'company_id': employee.company_id.id,
                'journal_id': salary_journal_id,
                'is_batch_payslip': True,
                'state': 'draft',
                'batch_payslip_name': self.name,
            }
            payslips += self.env['employee.payslip'].create(res)

        for rec in payslips:
            rec._onchange_employee_id()
            rec.action_compute_sheet()
        if payslips:
            self.write({'state': 'confirm'})
        return payslips

    def get_batch_preflight_warnings(self):
        """Return pre-flight payroll warnings aggregated across payslips in this batch."""
        self.ensure_one()
        results = []
        for slip in self.employee_payslip_ids:
            warnings = slip._get_preflight_warnings()
            if warnings:
                results.append((slip, warnings))
        return results

    def _post_batch_preflight_warnings(self):
        """Post a consolidated pre-flight warning note to the batch chatter if warnings exist."""
        for batch in self:
            batch.employee_payslip_ids._compute_date_warning_message()
            issues = batch.get_batch_preflight_warnings()
            if issues and not self.env.context.get('tracking_disable'):
                summary_lines = [
                    f"{slip.employee_id.name} ({slip.reference}): {'; '.join(warnings)}"
                    for slip, warnings in issues
                ]
                batch.message_post(
                    body=_("Pre-flight payroll warnings:\n%s") % "\n".join(summary_lines),
                    subtype_xmlid='mail.mt_note',
                )

    def action_create_entry(self):
        """To generate the journal entry for the payslip"""
        self._post_batch_preflight_warnings()
        self.write({'state': 'done'})
        for data in self.employee_payslip_ids:
            data.write({'batch': self.id})
            data.action_create_entry()

    def action_validate_batch(self):
        """Validate all generated payslips in the batch and move batch state to Done."""
        for batch in self:
            if not batch.employee_payslip_ids:
                raise UserError(_("There are no payslips in this batch to validate."))
            if batch.batch_move_line:
                batch.action_validate()
                continue
            draft_slips = batch.employee_payslip_ids.filtered(lambda s: s.state == 'draft')
            for slip in draft_slips:
                slip.write({'batch': batch.id})
                slip.action_validate()
            batch._post_batch_preflight_warnings()
            batch.write({'state': 'done'})

    def action_validate(self):
        """To create the move entry for the batch payslip if the batch move line is enabled"""
        payslip_ids = self.employee_payslip_ids
        if not payslip_ids:
            raise UserError(_("There are no payslips in this batch."))
        to_compute = payslip_ids.filtered(
            lambda s: s.state == 'draft' and not s.employee_payslip_line_ids and not s.credit_note
        )
        if to_compute:
            to_compute.action_compute_sheet()
        amount_total = {}
        # Calculate total amounts for each type of entry
        for payslip in payslip_ids:
            sorted_lines = sorted(payslip.employee_payslip_line_ids,
                                  key=lambda line: line.id)
            for line in sorted_lines:
                if line.name in amount_total:
                    amount_total[line.name] += line.total
                else:
                    amount_total[line.name] = line.total
        # Create the account move
        account_move_vals = {
            'state': 'draft',
            'date': payslip_ids[0].to_date,
            'journal_id': payslip_ids[0].journal_id.id,
            'ref': payslip_ids[0].batch_payslip_name if payslip_ids[0].is_batch_payslip else payslip_ids[0].reference,
        }
        account_move = self.env['account.move'].create(account_move_vals)
        journal_item_ids = []
        line_ids = []
        # Create journal items for each type of entry
        for entry_name, total_amount  in amount_total.items():
            debit_lines = payslip_ids.employee_payslip_line_ids.filtered(lambda line: line.name.strip() == entry_name and line.account_debit_id)
            credit_lines = payslip_ids.employee_payslip_line_ids.filtered(lambda line: line.name.strip() == entry_name and line.account_credit_id)
            if debit_lines:
                line_vals = {
                    'name': entry_name,
                    'account_id': debit_lines[0].account_debit_id.id,
                    'debit': total_amount,
                    'credit': 0.0,
                    'move_id': account_move.id,
                    'batch_id': self.id
                }
                line_ids.append(fields.Command.create(line_vals))
            if credit_lines:
                line_vals = {
                    'name': entry_name,
                    'account_id': credit_lines[0].account_credit_id.id,
                    'debit': 0.0,
                    'credit': total_amount,
                    'move_id': account_move.id,
                    'batch_id': self.id
                }
                line_ids.append(fields.Command.create(line_vals))

        account_move.line_ids = line_ids
        payslip_ids.account_move_id = account_move.id
        payslip_ids.write({'state': 'done'})
        payslip_ids._compute_is_attachment_paid()
        self._post_batch_preflight_warnings()
        self.write({'state': 'done'})

    def action_register_payment(self):
        """Post the batch journal entry cleanly and open payment registration."""
        if not self.employee_payslip_ids:
            raise UserError(_('There are no payslips in this batch.'))
        move_ids = self.employee_payslip_ids.mapped('account_move_id').filtered(lambda m: m)
        if not move_ids:
            raise UserError(_('No accounting entry is linked to this batch. Please create the entry first.'))
        draft_moves = move_ids.filtered(lambda m: m.state == 'draft')
        if draft_moves:
            empty_moves = draft_moves.filtered(lambda m: not m.line_ids)
            if empty_moves:
                raise UserError(_('Cannot register payment because the batch accounting entry has no journal items.'))
            draft_moves.action_post()
        move_id = move_ids[0]
        self.employee_payslip_ids._compute_is_attachment_paid()
        net_accounts = self.employee_payslip_ids.mapped('structure_id.employee_salary_rule_ids').filtered(
            lambda r: r.code == 'NET'
        ).mapped('account_credit_id')
        net_lines = move_id.line_ids.filtered(lambda l: l.account_id in net_accounts)
        return (net_lines or move_id.line_ids).action_register_payment()

    def action_create_payment(self):
        """This method open the wizard for payment registration of batch
        payslip"""
        view = self.env.ref("cyllo_payroll_management.view_employee_payslip_tree_register_payment")
        return {
            'name': _('Select Payslips'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list',
            'view': view,
            'views': [(view.id, 'list')],
            'res_model': 'employee.payslip',
            'target': 'new',
            'domain': [
                ('id', 'in', self.employee_payslip_ids.ids),
                ('state', '=', 'done')
            ],
        }

    def action_paid(self):
        """This method update the state of batch payslip and the payslip included
        in this batch"""
        self.write({'state': 'paid'})
        self.employee_payslip_ids.action_paid()

    def action_send_payslips_mail(self):
        """Manually send finalized or paid payslips in the batch by email."""
        for batch in self:
            slips = batch.employee_payslip_ids.filtered(
                lambda s: s.state in ('done', 'paid')
            )
            if not slips:
                raise UserError(
                    _('There are no Done or Paid payslips in this batch to send.')
                )
            slips.action_send_payslip_mail()

    def action_view_journal_entry(self):
        """Open the journal entries of the batch payslips"""
        self.ensure_one()
        moves = self.employee_payslip_ids.account_move_id
        action = {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('id', 'in', moves.ids)],
            'context': {'create': False},
        }
        if len(moves) == 1:
            action.update(view_mode='form', views=[(False, 'form')], res_id=moves.id)
        return action

    def mark_fully_paid(self):
        """This method open a confirmation wizard to confirm the mark as fully
        paid function"""
        self.is_batch_payslip = True
        action = self.env["ir.actions.actions"]._for_xml_id(
            "cyllo_payroll_management.action_view_employee_payslip_batch_mark_paid")
        return action
