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
import json

from odoo import models
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    """Inherited Sale Order model to add custom functionality for merging
    quotations."""
    _inherit = 'sale.order'

    def action_merge_quotation(self):
        """Merge selected quotations of the same partner, company and currency
        into a new one, then delete the originals.

        Product lines are only combined when all their terms are identical.
        Sections, notes, lines without a product and combo lines are copied as
        they are. Lines outside any section come first, followed by the
        sections of each order, so that no line changes section.

        :return: Action opening the new quotation.
        :rtype: dict"""
        if len(self) < 2:
            raise ValidationError(
                self.env._("Please select at least two orders to merge."))
        if len(self.partner_id) > 1:
            raise ValidationError(
                self.env._("Selected orders have different partners."))
        if len(self.company_id) > 1:
            raise ValidationError(
                self.env._("Selected orders have different company."))
        if any(order.state != 'draft' for order in self):
            raise ValidationError(
                self.env._("Please select orders in the quotation state."))
        if len(self.currency_id) > 1:
            raise ValidationError(
                self.env._("Selected orders have different currencies."))
        new_sale_order = self.create({
            "partner_id": self.partner_id.id,
            "company_id": self.company_id.id,
            "pricelist_id": self[0].pricelist_id.id,
        })
        self._merge_order_lines(new_sale_order)
        self.unlink()
        return {
            'view_mode': 'form',
            'res_model': 'sale.order',
            'res_id': new_sale_order.id,
            'type': 'ir.actions.act_window',
            'target': 'current',
        }

    def _merge_order_lines(self, new_order):
        """Copy the lines of the orders in `self` to `new_order`."""
        loose_lines, section_lines = [], []
        for order in self:
            lines = order._get_copiable_order_lines().sorted(
                lambda l: (l.sequence, l.id))
            first_section = next(
                (index for index, line in enumerate(lines)
                 if line.display_type in ('line_section', 'line_subsection')),
                len(lines))
            loose_lines += lines[:first_section]
            section_lines += lines[first_section:]

        new_lines = {}  # original line -> copy
        combined_lines = {}
        section = self.env['sale.order.line']
        for sequence, line in enumerate(loose_lines + section_lines, start=1):
            if line.display_type in ('line_section', 'line_subsection'):
                section = line
            key = None
            if line._is_mergeable():
                key = (section.id, *line._get_merge_key())
            if key in combined_lines:
                target = combined_lines[key]
                # Write the price terms along with the quantity, otherwise
                # they are recomputed from the pricelist.
                target.write({
                    "product_uom_qty":
                        target.product_uom_qty + line.product_uom_qty,
                    "price_unit": target.price_unit,
                    "technical_price_unit": target.technical_price_unit,
                    "discount": target.discount,
                })
                new_lines[line] = target
                continue
            default = {"order_id": new_order.id, "sequence": sequence}
            if not line.display_type:
                default.update(
                    price_unit=line.price_unit, discount=line.discount)
            new_lines[line] = line.copy(default=default)
            if key:
                combined_lines[key] = new_lines[line]
        # Attach the copies of combo items and options to the copied parent.
        for line, new_line in new_lines.items():
            if line.linked_line_id in new_lines:
                new_line.linked_line_id = new_lines[line.linked_line_id]


class SaleOrderLine(models.Model):
    """Inherited Sale Order Line model to identify the lines that can be
    combined while merging quotations."""
    _inherit = 'sale.order.line'

    def _is_mergeable(self):
        """Whether the quantity of this line can be added to an identical one."""
        self.ensure_one()
        return bool(
            self.product_id
            and not self.display_type
            and self.product_type != 'combo'
            and not self.linked_line_id
            and not self.linked_line_ids
        )

    def _get_merge_key(self):
        """Values that two lines must share to be combined."""
        self.ensure_one()
        return (
            self.product_id.id,
            self.product_uom_id.id,
            self.price_unit,
            self.discount,
            tuple(sorted(self.tax_ids.ids)),
            self.name,
            self.customer_lead,
            tuple(sorted(self.product_no_variant_attribute_value_ids.ids)),
            tuple(sorted(
                (value.custom_product_template_attribute_value_id.id,
                 value.custom_value or '')
                for value in self.product_custom_attribute_value_ids)),
            json.dumps(self.analytic_distribution or {}, sort_keys=True),
        )
