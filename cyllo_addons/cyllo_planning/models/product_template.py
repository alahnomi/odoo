# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    """Add Planning automation configuration to Service products."""

    _inherit = 'product.template'

    create_plan = fields.Boolean(
        string="Create plans for services",
        help="When enabled on a Service product, confirming a Sales Order automatically creates "
             "unassigned shifts (and synced Field Service requests) for this line.",
    )
    plan_role_id = fields.Many2one(
        'plan.role',
        string="Role",
        help="Default Planning Role assigned to shifts automatically created from Sales Orders.",
    )

    @api.onchange('type')
    def _onchange_type_planning(self):
        """Clear service planning settings when product type is not Service."""
        for product in self:
            if product.type != 'service':
                product.create_plan = False
                product.plan_role_id = False

    @api.onchange('create_plan')
    def _onchange_create_plan(self):
        """Reset default planning role when service plan creation is disabled."""
        for product in self:
            if not product.create_plan:
                product.plan_role_id = False

    @api.constrains('create_plan', 'plan_role_id', 'type')
    def _check_create_plan_role(self):
        """Ensure service planning configuration is consistent and has a role when enabled."""
        for product in self:
            if product.create_plan and product.type != 'service':
                raise ValidationError(
                    _("'Create plans for services' can only be enabled when Product Type is Service.")
                )
            if product.create_plan and not product.plan_role_id:
                raise ValidationError(
                    _("Please select a Role when 'Create plans for services' is enabled.")
                )
