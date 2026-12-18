# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models


class SaleOrder(models.Model):
    """Integrate Sales Orders with Planning allocations."""

    _inherit = 'sale.order'

    plan_allocation_ids = fields.One2many(
        'plan.allocation',
        'sale_order_id',
        string="Planned Shifts",
    )
    plan_allocation_count = fields.Integer(
        compute='_compute_plan_allocation_count',
        string="Plans",
    )
    has_planning_services = fields.Boolean(
        compute='_compute_has_planning_services',
        help="True when at least one order line uses a Service product configured for planning.",
    )

    @api.depends('plan_allocation_ids', 'plan_allocation_ids.state')
    def _compute_plan_allocation_count(self):
        """Count active (non-cancelled) shifts linked to the Sales Order."""
        for order in self:
            order.plan_allocation_count = len(
                order.plan_allocation_ids.filtered(lambda a: a.state != 'cancel')
            )

    @api.depends(
        'order_line.display_type',
        'order_line.product_id',
        'order_line.product_id.type',
        'order_line.product_id.create_plan',
        'order_line.product_id.plan_role_id',
    )
    def _compute_has_planning_services(self):
        """Determine whether the order includes any Service product configured to create plans."""
        for order in self:
            order.has_planning_services = bool(order._get_plannable_order_lines())

    def _get_plannable_order_lines(self):
        """Return Sales Order lines eligible for automatic planning allocation creation."""
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: (
                not line.display_type
                and line.product_id
                and line.product_id.type == 'service'
                and line.product_id.create_plan
                and line.product_id.plan_role_id
            )
        )

    def _prepare_plan_allocation_vals(self, line, hour_uom):
        """Prepare vals for creating an open planning allocation from a Sales Order line."""
        self.ensure_one()
        if hour_uom and line.product_uom_id == hour_uom:
            hours = max(line.product_uom_qty, 1.0)
        else:
            calendar = self.company_id.resource_calendar_id
            hours = calendar.hours_per_day if calendar and calendar.hours_per_day else 8.0

        start_dt = self.date_order or fields.Datetime.now()
        end_dt = start_dt + timedelta(hours=hours)
        return {
            'start_datetime': start_dt,
            'end_datetime': end_dt,
            'role_id': line.product_id.plan_role_id.id,
            'sale_order_id': self.id,
            'sale_line_id': line.id,
            'company_id': self.company_id.id,
            'description': line.name or line.product_id.display_name,
            'state': 'draft',
        }

    def _create_plan_allocations(self):
        """Create open planning allocations for qualifying service lines without active shifts."""
        PlanAllocation = self.env['plan.allocation']
        hour_uom = self.env.ref('uom.product_uom_hour', raise_if_not_found=False)
        for order in self.filtered(lambda o: o.state == 'sale'):
            plannable_lines = order._get_plannable_order_lines()
            if not plannable_lines:
                continue
            existing_line_ids = set(
                order.plan_allocation_ids.filtered(lambda a: a.state != 'cancel')
                .mapped('sale_line_id')
                .ids
            )
            vals_list = [
                order._prepare_plan_allocation_vals(line, hour_uom)
                for line in plannable_lines
                if line.id not in existing_line_ids
            ]
            if vals_list:
                PlanAllocation.create(vals_list)

    def action_confirm(self):
        """Create configured planning allocations when confirming a Sales Order."""
        res = super().action_confirm()
        self._create_plan_allocations()
        return res

    def action_view_plan_allocations(self):
        """Open the planning allocations linked to this Sales Order."""
        self.ensure_one()
        self._create_plan_allocations()
        allocations = self.plan_allocation_ids.filtered(lambda a: a.state != 'cancel')
        action = {
            'name': _('Planning Allocations'),
            'type': 'ir.actions.act_window',
            'res_model': 'plan.allocation',
            'view_mode': 'gantt,list,kanban,calendar,form',
            'domain': [('id', 'in', allocations.ids)],
            'context': {
                'default_sale_order_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }
        if len(allocations) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = allocations.id
        return action
