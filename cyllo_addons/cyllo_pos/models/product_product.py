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
from odoo import api, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _cy_pos_stock_context(self, config):
        """Quantities are taken from the warehouse of the POS operation type."""
        warehouse = config.picking_type_id.warehouse_id
        return {'warehouse_id': warehouse.id} if warehouse else {}

    @api.model
    def _load_pos_data_fields(self, config):
        fields = super()._load_pos_data_fields(config)
        # The stock is only needed by the POS when a stock feature is on.
        if (config.block_out_of_stock or config.low_stock_alert) and 'qty_available' not in fields:
            fields.append('qty_available')
        return fields

    @api.model
    def _load_pos_data_read(self, records, config):
        # qty_available is computed from the context: use the POS warehouse.
        records = records.with_context(**self._cy_pos_stock_context(config))
        return super()._load_pos_data_read(records, config)

    @api.model
    def get_pos_stock_quantities(self, config_id, product_ids):
        """Return {product_id: on hand quantity} for the POS warehouse, used by the
        POS to refresh the stock after orders were synchronised."""
        config = self.env['pos.config'].browse(config_id).exists()
        if not config:
            return {}
        products = self.browse(product_ids).exists().with_context(
            **self._cy_pos_stock_context(config))
        return {product.id: product.qty_available for product in products}
