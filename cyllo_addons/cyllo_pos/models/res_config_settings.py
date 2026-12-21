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
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_low_stock_alert = fields.Boolean(
        related='pos_config_id.low_stock_alert',
        readonly=False,
    )

    pos_low_stock_quantity = fields.Float(
        related='pos_config_id.low_stock_quantity',
        readonly=False,
    )

    pos_delivery_management = fields.Boolean(
        related='pos_config_id.delivery_management',
        readonly=False,
    )

    delivery_currency_id = fields.Many2one(
        related='pos_config_id.currency_id',
    )

    pos_delivery_charge_per_km = fields.Monetary(
        related='pos_config_id.delivery_charge_per_km',
        currency_field='delivery_currency_id',
        readonly=False,
    )

    pos_block_out_of_stock = fields.Boolean(
        related='pos_config_id.block_out_of_stock',
        readonly=False,
    )
