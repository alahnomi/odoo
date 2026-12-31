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
from odoo import api, fields, models


class CommissionContribution(models.Model):
    """Sale orders of the commission contributions"""
    _inherit = 'commission.contribution'

    order_ids = fields.Many2many('sale.order', string='Orders',
                                 compute='_compute_order_ids')
    order_line_ids = fields.Many2many('sale.order.line', string='Order Lines',
                                      compute='_compute_order_ids')

    @api.depends(
        # Plan-related dependencies
        'plan_id.state',
        # Team-related orders
        'plan_id.team_id',
        'plan_id.team_id.order_ids.state',
        'plan_id.team_id.order_ids.payment_state',
        'plan_id.team_id.order_ids.order_line.price_subtotal_latest',
        # Salesperson-related orders
        'plan_id.user_ids.user_id.order_ids.state',
        'plan_id.user_ids.user_id.order_ids.payment_state',
        'plan_id.user_ids.user_id.order_ids.order_line.price_subtotal_latest',
        # Type config dependencies
        'type_id.type',
        'type_id.sales_rule_to_apply',
    )
    def _compute_order_ids(self):
        """Compute order and order line IDs based on the type of commission contribution."""
        for record in self:
            record.order_line_ids = []
            record.order_ids = []
            if record.type_id and record.type_id.type == 'sale':
                domain = eval(
                    record.type_id.sales_rule_to_apply) if record.type_id.sales_rule_to_apply else []
                domain.append(('order_id.is_paid', '=', True))
                order_lines = self.env['sale.order.line'].search(domain)
                orders = order_lines.mapped('order_id')
                record.order_line_ids = order_lines.ids
                record.order_ids = orders.ids
