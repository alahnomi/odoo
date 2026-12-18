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


class PlanAllocation(models.Model):
    """Represents planning allocation (shift) for resource scheduling."""
    _name = 'plan.allocation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Planning Allocation"

    name = fields.Char(compute='_compute_name')
    start_datetime = fields.Datetime(string="From", required=True, tracking=True)
    end_datetime = fields.Datetime(string="To", required=True, tracking=True)
    duration = fields.Float(compute='_compute_duration', store=True, readonly=True)
    description = fields.Text(help="Planning allocation description")
    role_id = fields.Many2one('plan.role', string="Role", tracking=True)
    role_employee_ids = fields.Many2many(
        'hr.employee',
        compute='_compute_role_employee_ids',
        help="Eligible employees based on the selected role",
    )
    employee_id = fields.Many2one('hr.employee', required=False, tracking=True)
    user_id = fields.Many2one('res.users', required=True, default=lambda self: self.env.user, string="Created By")
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    allocation_type_id = fields.Many2one('allocation.type', required=False)
    color = fields.Char(related='allocation_type_id.color')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submit', 'Submitted'),
            ('assigned', 'Assigned'),
            ('in_progress', 'In Progress'),
            ('completed', 'Completed'),
            ('cancel', 'Cancelled'),
        ],
        default='draft',
        string="Stage",
        tracking=True,
        copy=False,
        group_expand='_read_group_stage',
        help="Current stage of the planning shift",
    )
    sale_order_id = fields.Many2one(
        'sale.order',
        string="Sale Order",
        domain="[('state', '!=', 'cancel')]",
    )
    sale_line_id = fields.Many2one(
        'sale.order.line',
        string="Sales Order Item",
        copy=False,
        ondelete='set null',
        help="Sales Order line that generated this planning allocation.",
    )

    # Odoo 20 ignores _sql_constraints; same DB name (plan_allocation_check_period_validation).
    _check_period_validation = models.Constraint(
        'CHECK(end_datetime >= start_datetime)',
        'End date should be greater than start date',
    )

    @api.depends('allocation_type_id', 'employee_id', 'role_id')
    def _compute_name(self):
        """Compute allocation display name from employee and allocation type or role."""
        for allocation in self:
            parts = []
            if allocation.employee_id:
                parts.append(allocation.employee_id.name)
            if allocation.allocation_type_id:
                parts.append(allocation.allocation_type_id.name)
            elif allocation.role_id:
                parts.append(allocation.role_id.name)
            allocation.name = ' '.join(parts) or 'New'

    @api.depends('start_datetime', 'end_datetime')
    def _compute_duration(self):
        """Compute duration from start date and end date."""
        for allocation in self:
            allocation.duration = self._get_duration(allocation.start_datetime, allocation.end_datetime)

    @api.depends('role_id', 'role_id.resource_ids', 'company_id')
    def _compute_role_employee_ids(self):
        """Restrict available employees to the selected role's resources when configured."""
        for rec in self:
            if rec.role_id and rec.role_id.resource_ids:
                rec.role_employee_ids = rec.role_id.resource_ids
            else:
                domain = [('company_id', 'in', [rec.company_id.id, False])] if rec.company_id else []
                rec.role_employee_ids = self.env['hr.employee'].search(domain)

    @api.onchange('role_id')
    def _onchange_role_id(self):
        """Reset or auto-fill employee when changing role."""
        if self.role_id and self.role_id.resource_ids:
            if self.employee_id and self.employee_id not in self.role_id.resource_ids:
                self.employee_id = False
            if not self.employee_id and len(self.role_id.resource_ids) == 1:
                self.employee_id = self.role_id.resource_ids

    @api.model
    def _read_group_stage(self, stages, domain):
        """Expand shift stages in Kanban view."""
        return ['draft', 'submit', 'assigned', 'in_progress', 'completed']

    def _get_duration(self, start_datetime, end_datetime):
        """Calculate duration between two datetimes using company hours/day logic."""
        if not start_datetime or not end_datetime or end_datetime < start_datetime:
            return 0

        calendar = self.env.company.resource_calendar_id
        hours_per_day = calendar.hours_per_day if calendar else 12

        if start_datetime.date() == end_datetime.date():
            duration = (end_datetime - start_datetime).total_seconds() / 3600
            return round(min(duration, hours_per_day), 2)

        days = (end_datetime.date() - start_datetime.date()).days + 1
        return round(days * hours_per_day, 2)

    @api.model_create_multi
    def create(self, vals_list):
        """Assign initial stage on shift creation when an employee is already selected."""
        for vals in vals_list:
            if 'state' not in vals and vals.get('employee_id'):
                vals['state'] = 'assigned'
        return super().create(vals_list)

    def write(self, vals):
        """Handle stage transitions and auto-assign draft shifts when an employee is set."""
        if 'state' in vals and not self.env.context.get('skip_stage_action'):
            new_state = vals['state']
            other_vals = {k: v for k, v in vals.items() if k != 'state'}
            if other_vals:
                super().write(other_vals)
            for rec in self:
                old_state = rec.state
                if old_state == new_state:
                    continue
                if new_state == 'in_progress' and old_state in ('draft', 'submit', 'assigned'):
                    rec.with_context(skip_stage_action=True).action_start()
                elif new_state == 'completed' and old_state == 'in_progress':
                    res = rec.with_context(skip_stage_action=True).action_complete()
                    if isinstance(res, dict) and res.get('type') == 'ir.actions.client':
                        msg = res.get('params', {}).get('message', _("Cannot complete shift."))
                        raise UserError(msg)
                else:
                    super(PlanAllocation, rec).write({'state': new_state})
            return True

        res = super().write(vals)
        if 'employee_id' in vals and vals.get('employee_id') and 'state' not in vals:
            to_assign = self.filtered(lambda rec: rec.state == 'draft')
            if to_assign:
                super(PlanAllocation, to_assign).write({'state': 'assigned'})
        return res

    def _is_start_authorized(self):
        """Return True if the current user is allowed to start this shift."""
        self.ensure_one()
        if self.env.user.has_group('hr.group_hr_manager') or self.env.su:
            return True
        return bool(
            self.employee_id
            and self.employee_id.user_id
            and self.employee_id.user_id == self.env.user
        )

    def action_start(self):
        """Move the planning shift to In Progress."""
        for rec in self:
            if rec.state not in ('draft', 'submit', 'assigned'):
                continue
            if not rec.employee_id:
                raise UserError(_("Please assign an employee before starting this shift."))
            if not rec._is_start_authorized():
                raise UserError(_("Only the assigned employee or managers are allowed to start this shift."))
            rec.with_context(skip_stage_action=True, skip_fs_sync=True).write({'state': 'in_progress'})

    def action_complete(self):
        """Complete the planning shift once work has started."""
        for rec in self:
            if rec.state != 'in_progress':
                continue
            rec.with_context(skip_stage_action=True, skip_fs_sync=True).write({'state': 'completed'})

    def action_cancel(self):
        """Cancel the planning shift."""
        for rec in self:
            rec.with_context(skip_stage_action=True).write({'state': 'cancel'})

    def action_draft(self):
        """Reset the planning shift to Draft stage."""
        for rec in self:
            rec.with_context(skip_stage_action=True).write({'state': 'draft'})

    def action_view_sale_order(self):
        """Open the Sale Order / Quotation linked to this shift."""
        self.ensure_one()
        if not self.sale_order_id:
            return False
        return {
            'name': _('Sale Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': self.sale_order_id.id,
            'target': 'current',
        }
