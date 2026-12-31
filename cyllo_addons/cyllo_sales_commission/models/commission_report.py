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


class CommissionReport(models.Model):
    """Sale orders of the commission reports"""
    _inherit = 'commission.report'

    order_id = fields.Many2one('sale.order', string='Source', readonly=True)
    order_ids = fields.Many2many('sale.order',
                                 relation='commission_report_orders_rel',
                                 column1='report_id',
                                 column2='order_id', string='Orders',
                                 readonly=True)
    orderline_ids = fields.Many2many('sale.order.line',
                                     relation='commission_report_lines_rel',
                                     column1='report_id',
                                     column2='line_id', string='Order Lines',
                                     readonly=True, )

    def _get_dashboard_commission_vals(self):
        vals = super()._get_dashboard_commission_vals()
        vals.update({
            'sale_order_id': self.order_id.id,
            'sale_order_ids': self.order_ids.ids,
            'sale_orderline_ids': self.orderline_ids.ids,
        })
        return vals

    @api.model
    def _get_dashboard_extra_data(self, commissions, company):
        """Sale orders and order lines of the dashboard."""
        data = super()._get_dashboard_extra_data(commissions, company)
        source_orderlines = commissions.mapped('orderline_ids')
        orders = self.env['sale.order'].search([
            ('is_paid', '=', True)
        ])
        data['sale_orders'] = [
            {
                'id': order.id,
                'name': order.name,
                'customer_id': order.partner_id.id,
                'amount': order.amount_untaxed,
                'date': order.order_date,
                'user': order.user_id.name,
                'team': order.team_id.name,
                'user_id': order.user_id.id,
                'team_id': order.team_id.id,
            }
            for order in orders
        ]
        data['orderlines'] = [{
            'id': line.id,
            'order_id': line.order_id.id,
            'date': line.order_id.order_date,
            'product_id': line.product_id.id,
            'product_name': line.product_id.name,
            'qty': line.qty_invoiced,
            'amount': line.price_subtotal_latest,
            'user_id': line.order_id.user_id.id,
            'team_id': line.order_id.team_id.id,
            'team_name': line.order_id.team_id.name,
        } for line in source_orderlines]
        return data
