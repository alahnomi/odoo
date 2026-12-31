# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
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
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    purchase_warranty_expiration_date = fields.Date(
        string="Purchase Warranty Expiration Date",
        compute='_compute_purchase_warranty_expiration_date',
        store=True,
    )
    warranty_extension_days = fields.Integer(
        string="Warranty Extension (Days)",
        default=0,
        help="Total number of days added across all warranty extensions.",
    )
    is_under_warranty = fields.Boolean(
        string="Is Under Warranty",
        compute='_compute_is_under_warranty',
        search='_search_is_under_warranty',
    )

    @api.depends(
        'state',
        'order_id.date_approve',
        'order_id.date_order',
        'product_id',
        'product_id.product_tmpl_id.warranty_period',
        'product_id.product_tmpl_id.warranty_period_unit',
        'product_id.product_tmpl_id.categ_id.warranty_period',
        'product_id.product_tmpl_id.categ_id.warranty_period_unit',
        'warranty_extension_days',
    )
    def _compute_purchase_warranty_expiration_date(self):
        for line in self:
            date = line.order_id.date_approve or line.order_id.date_order
            if not date or not line.product_id:
                line.purchase_warranty_expiration_date = False
                continue
            expiration_date = line.product_id._get_warranty_expiration_date(
                date
            )
            if expiration_date and line.warranty_extension_days > 0:
                expiration_date += relativedelta(
                    days=line.warranty_extension_days)
            line.purchase_warranty_expiration_date = expiration_date

    @api.depends_context('warranty_line_label')
    def _compute_display_name(self):
        """Odoo 20 no longer copies the product name into the line description,
        so the line label is empty in the warranty extension wizard; label the
        lines with their product there."""
        if not self.env.context.get('warranty_line_label'):
            return super()._compute_display_name()
        for line in self:
            label = line.product_id.display_name or ''
            if line.name:
                label = f"{label} - {line.name}" if label else line.name
            line.display_name = label

    @api.depends('purchase_warranty_expiration_date')
    def _compute_is_under_warranty(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.is_under_warranty = (
                    line.purchase_warranty_expiration_date and
                    line.purchase_warranty_expiration_date >= today
            )

    def _search_is_under_warranty(self, operator, value):
        """Odoo turns boolean domains into 'in' / 'not in' on a set of
        values (as handled in cyllo_warranty_sale), so all four operators
        have to be understood here. The resulting domains are unchanged."""
        if operator not in ('=', '!=', 'in', 'not in'):
            raise NotImplementedError(
                "Operator %r is not supported on is_under_warranty" % operator)
        if operator in ('=', '!='):
            wanted = {bool(value)}
        else:
            wanted = {bool(val) for val in value}
        if operator in ('!=', 'not in'):
            wanted = {True, False} - wanted
        if wanted == {True, False}:
            return [(1, '=', 1)]
        if not wanted:
            return [(0, '=', 1)]
        today = fields.Date.context_today(self)
        if True in wanted:
            return [('purchase_warranty_expiration_date', '>=', today)]
        return [('purchase_warranty_expiration_date', '<', today)]
