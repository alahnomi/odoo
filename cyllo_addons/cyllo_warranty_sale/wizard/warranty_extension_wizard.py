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
from odoo import _, fields, models
from odoo.exceptions import UserError, ValidationError


class WarrantyExtensionWizard(models.TransientModel):
    _inherit = 'warranty.extension.wizard'

    order_id = fields.Many2one(
        'sale.order',
        string="Sale Order",
        readonly=True,
    )
    line_ids = fields.Many2many(
        'sale.order.line',
        string="Sale Order Lines",
        domain="[('order_id', '=', order_id), ('is_under_warranty', '=', True)]",
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.order_id:
            # Not a sale order wizard (e.g. opened from a purchase order with
            # cyllo_warranty_purchase installed): leave it to the other modules.
            return super(WarrantyExtensionWizard, self).action_confirm()
        self.env['sale.order']._check_warranty_extension_access()
        if self.extension_period <= 0:
            raise ValidationError(
                _("The extension period must be greater than zero."))
        # Only lines of this order that are still under warranty can be
        # extended (the field domain is not enforced on the server side).
        lines = self.line_ids.filtered(
            lambda line: line.order_id == self.order_id
            and line.is_under_warranty)
        if not lines:
            raise UserError(_(
                "Please select at least one order line that is under "
                "warranty."))
        res = super(WarrantyExtensionWizard, self).action_confirm()
        extra_days = self._extension_to_days()
        for line in lines:
            line.warranty_extension_days += extra_days
        return res
