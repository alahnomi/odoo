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
from geopy.distance import geodesic

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PosConfig(models.Model):
    _inherit = 'pos.config'

    low_stock_alert = fields.Boolean(
        string="Low Stock Alert",
        help="Show a warning badge on the products whose on hand quantity is "
             "below the low stock quantity.",
    )

    low_stock_quantity = fields.Float(
        string="Low Stock Quantity",
        default=5.0,
        help="A warning badge is shown on a product when its on hand quantity "
             "is less than this number.",
    )

    block_out_of_stock = fields.Boolean(
        string="Out of Stock Warning",
        default=False,
        help="Show an 'Out of Stock' badge on the products that have no stock on hand and warn the cashier "
             "when an order asks for more than the available stock.",
    )

    delivery_management = fields.Boolean(
        string="Delivery Management",
        help="Assign a delivery person to the orders from the POS screen.",
    )

    delivery_charge_per_km = fields.Monetary(
        string="Charge per Km",
        currency_field='currency_id',
        help="The delivery charge of an order is the distance in km "
             "multiplied by this amount.",
    )

    @api.constrains('delivery_charge_per_km')
    def _check_delivery_charge_per_km(self):
        if any(config.delivery_charge_per_km < 0 for config in self):
            raise ValidationError(_("The charge per km cannot be negative."))

    def _get_delivery_charge_product(self):
        return self.env.ref('cyllo_pos.product_delivery_charge',
                            raise_if_not_found=False) or self.env['product.product']

    def _get_special_products(self):
        """Load the delivery charge product in the POS without listing it
        on the product screen."""
        return super()._get_special_products() | self._get_delivery_charge_product()

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if read_records:
            read_records[0]['_delivery_product_id'] = self._get_delivery_charge_product().id
        return read_records

    def get_delivery_charge(self, partner_id):
        """Distance from the company to the customer's delivery address and
        the matching charge, used by the POS."""
        self.ensure_one()
        self.check_access('read')
        partner = self.env['res.partner'].browse(partner_id).exists()
        if not partner:
            raise UserError(_("Select a customer to compute the delivery charge."))
        partner.check_access('read')
        address = self.env['res.partner'].browse(
            partner.address_get(['delivery'])['delivery'])
        points = []
        estimated = []
        for contact in (self.company_id.partner_id, address):
            coordinates, is_estimate = contact._cy_get_coordinates()
            if not coordinates:
                raise UserError(_(
                    "The address of %s cannot be located. Complete the address, or "
                    "enter the latitude and longitude on the contact.",
                    contact.display_name))
            points.append(coordinates)
            if is_estimate:
                estimated.append(contact.display_name)
        distance = round(geodesic(*points).km, 2)
        # Two estimates of the same area give 0 km: never deliver for free on that.
        if estimated and distance < 0.1:
            raise UserError(_(
                "The distance cannot be measured, the exact location of %s is unknown. "
                "Enter the latitude and longitude on the contact.",
                ", ".join(estimated)))
        return {
            'distance': distance,
            'price': self.currency_id.round(distance * self.delivery_charge_per_km),
            'estimated': ", ".join(estimated),
        }

    def get_delivery_persons(self):
        """Return the active employees of the POS company for the
        delivery person popup. Cashiers usually have no access to
        hr.employee, so the read is done with sudo and limited to id/name."""
        self.ensure_one()
        employees = self.env['hr.employee'].sudo().search(
            [('company_id', 'in', [self.company_id.id, False])], order='name')
        return [{'id': emp.id, 'name': emp.name} for emp in employees]
