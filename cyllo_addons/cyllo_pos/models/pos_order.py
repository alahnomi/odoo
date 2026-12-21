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


class PosOrder(models.Model):
    _inherit = 'pos.order'

    delivery_person_ref = fields.Integer(
        string="Delivery Person Ref", copy=False,
        help="Id of the delivery person employee, set from the POS.")
    delivery_person_name = fields.Char(
        string="Delivery Person Name", copy=False,
        help="Name of the delivery person, printed on the receipt.")
    delivery_person_id = fields.Many2one(
        'hr.employee', string="Delivery Person",
        compute='_compute_delivery_person_id', store=True, readonly=False,
        help="Employee who delivers this order.")

    @api.depends('delivery_person_ref')
    def _compute_delivery_person_id(self):
        for order in self:
            employee = self.env['hr.employee'].browse(order.delivery_person_ref).exists()
            order.delivery_person_id = employee
