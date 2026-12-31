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
import base64
import logging
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    """To add understand the employee which is resigned"""
    _inherit = 'hr.employee'

    is_resigned = fields.Boolean(string='Resigned', help='To check if the employee has resigned or not')
    payslip_count = fields.Integer(compute='_compute_payslip_count', help='Total number of payslip for the employee')
    payslip_ids = fields.One2many('employee.payslip', 'employee_id', string='Payslips', help='Payslips related to this employee')
    salary_attachment_ids = fields.One2many(
        'employee.salary.attachment',
        'employee_id',
        string='Payslip Adjustments',
        help='Payslip adjustments configured for this employee',
    )
    salary_attachment_count = fields.Integer(
        compute='_compute_salary_attachment_count',
        string='Payslip Adjustments',
        help='Total number of payslip adjustments for the employee',
    )

    def _compute_payslip_count(self):
        """Compute the number of payslips generated for each employee"""
        for record in self:
            record.payslip_count = self.env['employee.payslip'].sudo().search_count([('employee_id', '=', record.id)])

    def _compute_salary_attachment_count(self):
        """Compute the number of payslip adjustments for each employee."""
        for record in self:
            record.salary_attachment_count = self.env['employee.salary.attachment'].sudo().search_count([
                ('employee_id', '=', record.id),
            ])

    def action_view_payslip(self):
        """To view corresponding payslip of the employee"""
        return {
            'name': 'Payslip',
            'view_mode': 'list,form',
            'res_model': 'employee.payslip',
            'type': 'ir.actions.act_window',
            'domain': [('employee_id', '=', self.id)],
        }

    def action_view_salary_attachments(self):
        """Open payslip adjustments belonging to this employee."""
        self.ensure_one()
        return {
            'name': _('Payslip Adjustments'),
            'view_mode': 'list,form',
            'res_model': 'employee.salary.attachment',
            'type': 'ir.actions.act_window',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    def _recompute_draft_payslip_adjustments(self):
        """Refresh and recompute open draft payslips when employee adjustments change."""
        if not self:
            return
        draft_slips = self.env['employee.payslip'].sudo().search([
            ('employee_id', 'in', self.ids),
            ('state', '=', 'draft'),
            ('credit_note', '=', False),
        ])
        for slip in draft_slips:
            matching_attachments = slip._get_matching_salary_attachments(
                slip.employee_id, slip.start_date, slip.to_date, slip.structure_id
            )
            slip.salary_attachment_ids = [fields.Command.set(matching_attachments.ids)]
            # Preserve manually entered non-attachment input lines while refreshing auto-generated ones
            expense_type = self.env.ref(
                'cyllo_payroll_management.employee_payslip_other_input_expense_reimbursement',
                raise_if_not_found=False,
            )
            manual_inputs = slip.employee_payslip_input_ids.filtered(
                lambda l: not l.is_attachment
                and not l.advance_salary_id
                and not l.commission_report_id
                and (not expense_type or l.type_id != expense_type)
            )
            input_line_values = slip.get_input_line_ids(
                slip.employee_id, slip.start_date, slip.to_date
            )
            commands = [fields.Command.delete(l.id) for l in (slip.employee_payslip_input_ids - manual_inputs)]
            commands.extend(fields.Command.create(vals) for vals in input_line_values)
            slip.employee_payslip_input_ids = commands
            if slip.structure_id and slip.employee_payslip_line_ids:
                slip.action_compute_sheet()

    @api.model
    def update_employee_state(self):
        """Complete offboarding on leaving date unless blockers remain."""
        today = fields.Date.today()
        resignations_to_update = self.env['employee.resignation'].sudo().search(
            [('leaving_date', '<=', today), ('state', '=', 'approved')])
        for resignation in resignations_to_update:
            employee = resignation.employee_id.sudo()
            if not employee or not employee.active:
                continue
            blockers = resignation._get_offboarding_blockers()
            if blockers:
                resignation._notify_offboarding_blockers(
                    blockers,
                    _("Automatic archiving blocked on leaving date"),
                )
                continue

            actions_taken = []

            # Clear manager/coach links on direct reports before archiving
            subordinates = self.sudo().search([('parent_id', '=', employee.id)])
            if subordinates:
                subordinates.write({'parent_id': False})
                actions_taken.append(_('cleared manager link on %d subordinate(s)') % len(subordinates))
            coachees = self.sudo().search([('coach_id', '=', employee.id)])
            if coachees:
                coachees.write({'coach_id': False})
                actions_taken.append(_('cleared coach link on %d employee(s)') % len(coachees))

            # Unassign fleet vehicles if fleet is installed
            if 'fleet.vehicle' in self.env:
                partner_ids = (employee.work_contact_id | employee.user_id.partner_id).ids
                if partner_ids:
                    FleetVehicle = self.env['fleet.vehicle'].sudo()
                    assigned_vehicles = FleetVehicle.search([('driver_id', 'in', partner_ids)])
                    if assigned_vehicles:
                        assigned_vehicles.write({'driver_id': False})
                        actions_taken.append(_('unassigned %d fleet vehicle(s)') % len(assigned_vehicles))
                    future_vehicles = FleetVehicle.search([('future_driver_id', 'in', partner_ids)])
                    if future_vehicles:
                        future_vehicles.write({'future_driver_id': False})
                        actions_taken.append(_('cleared future driver on %d fleet vehicle(s)') % len(future_vehicles))

            # Unassign maintenance equipment if maintenance is installed
            if 'maintenance.equipment' in self.env and 'employee_id' in self.env['maintenance.equipment']._fields:
                equipment = self.env['maintenance.equipment'].sudo().search([('employee_id', '=', employee.id)])
                if equipment:
                    equipment.write({'employee_id': False})
                    actions_taken.append(_('unassigned %d equipment item(s)') % len(equipment))

            # Close active contract and cancel future planned versions
            leaving_date = resignation.leaving_date or today
            contract = resignation.contract_id.sudo()
            if contract and contract.payroll_state == 'open':
                contract_vals = {'payroll_state': 'close'}
                if not contract.contract_date_end:
                    contract_vals['contract_date_end'] = leaving_date
                contract.write(contract_vals)
                actions_taken.append(_('closed contract %s') % (contract.display_name or contract.name or contract.id))

            future_versions = self.env['hr.version'].sudo().search([
                ('employee_id', '=', employee.id),
                ('date_version', '>', leaving_date),
                ('payroll_state', '=', 'draft'),
            ])
            if future_versions:
                future_versions.write({'payroll_state': 'cancel'})
                actions_taken.append(_('cancelled %d future contract version(s)') % len(future_versions))

            # Archive employee
            employee.write({'active': False, 'is_resigned': True})
            actions_taken.append(_('archived employee'))

            # Archive linked user if no other active employee shares it (and never touch user #1)
            user = employee.user_id.sudo()
            if user and user.active and user.id != 1:
                other_active = self.sudo().search_count([
                    ('user_id', '=', user.id),
                    ('id', '!=', employee.id),
                    ('active', '=', True),
                ])
                if not other_active:
                    user.write({'active': False})
                    actions_taken.append(_('archived user %s') % user.login)

            if not self.env.context.get('tracking_disable'):
                resignation.message_post(
                    body=_("Offboarding completed: %s.") % '; '.join(actions_taken),
                    subtype_xmlid='mail.mt_note',
                )

    def _archive_hr_document_pdf(
        self, report_xmlid, res_id, filename, workspace_name='HR & Payroll', description=''
    ):
        """Render a QWeb PDF report and archive it into Cyllo Documents if installed."""
        self.ensure_one()
        if 'document.file' not in self.env or 'document.workspace' not in self.env:
            return False

        Workspace = self.env['document.workspace'].sudo()
        Document = self.env['document.file'].sudo()
        company = self.company_id or self.env.company
        workspace = Workspace.search([
            ('name', '=', workspace_name),
            ('company_id', '=', company.id),
        ], limit=1)
        if not workspace:
            workspace = Workspace.create({
                'name': workspace_name,
                'company_id': company.id,
                'privacy_visibility': 'followers',
                'description': _('Restricted workspace for archived HR and Payroll documents.'),
            })

        existing = Document.search([
            ('name', '=', filename),
            ('workspace_id', '=', workspace.id),
            ('partner_id', '=', (self.work_contact_id or self.user_id.partner_id).id or False),
            ('active', '=', True),
            ('trash', '=', False),
        ], limit=1)
        if existing:
            return existing

        try:
            pdf_content, _fmt = self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                report_ref=report_xmlid,
                res_ids=[res_id],
            )
        except Exception as err:
            _logger.warning("Could not render %s for %s: %s", report_xmlid, filename, err)
            return False

        if not pdf_content:
            return False

        b64_data = base64.b64encode(pdf_content)
        partner = self.work_contact_id or self.user_id.partner_id
        if partner and workspace.privacy_visibility == 'followers':
            workspace.message_subscribe(partner_ids=[partner.id])

        user_ids = [u.id for u in (self.user_id, self.env.user) if u]
        attachment = self.env['ir.attachment'].sudo().create({
            'name': filename,
            'raw': pdf_content,
            'mimetype': 'application/pdf',
            'res_model': 'document.file',
        })
        doc = Document.create({
            'name': filename,
            'workspace_id': workspace.id,
            'attachment': b64_data,
            'attachment_id': attachment.id,
            'extension': 'pdf',
            'mimetype': 'application/pdf',
            'content_type': 'file',
            'date': fields.Datetime.now(),
            'user_id': self.user_id.id or self.env.user.id,
            'user_ids': [Command.set(user_ids)] if user_ids else False,
            'partner_id': partner.id if partner else False,
            'company_id': company.id,
            'description': description,
        })
        attachment.write({'res_id': doc.id})
        return doc

    def action_approve_contract(self):
        """Approve the employee's current contract version.

        19 renders contract data on the EMPLOYEE form (hr.employee _inherits
        hr.version), but _inherits delegates FIELDS only - never methods - so a
        button calling an hr.version method straight from the employee form is
        rejected with "not a valid action on hr.employee". Forward it here.
        """
        self.ensure_one()
        return self.version_id.action_approve_contract()

    def action_generate_batch_payslips(self):
        """Generate payslips for the selected employees from the batch wizard."""
        ctx = self.env.context
        batch_id = ctx.get('payslip_batch_id')
        if not batch_id and ctx.get('active_model') == 'employee.payslip.batch':
            batch_id = ctx.get('active_id')
        if not batch_id:
            raise UserError(_("No active payslip batch found."))

        batch = self.env['employee.payslip.batch'].browse(batch_id).exists()
        if not batch:
            raise UserError(_("No active payslip batch found."))

        employees = self
        if not employees and ctx.get('active_model') == 'hr.employee' and ctx.get('active_ids'):
            employees = self.env['hr.employee'].browse(ctx['active_ids'])
        if not employees:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))

        from_date = fields.Date.to_date(ctx.get('payslip_start_date')) or batch.start_date
        to_date = fields.Date.to_date(ctx.get('payslip_end_date')) or batch.end_date
        structure_id = ctx.get('payslip_structure_id')
        structure = self.env['employee.salary.structure'].browse(structure_id).exists() if structure_id else False
        department_id = ctx.get('payslip_department_id')
        department = self.env['hr.department'].browse(department_id).exists() if department_id else False

        batch._generate_payslips_for_employees(
            employees,
            from_date,
            to_date,
            structure=structure,
            department=department,
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Payslip Batch'),
            'res_model': 'employee.payslip.batch',
            'res_id': batch.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    is_resigned = fields.Boolean(string='Resigned', readonly=True)
