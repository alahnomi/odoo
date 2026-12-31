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
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSaleWarranty(TransactionCase):
    """Tests for Warranty Sale module: sale orders, lines, stock moves, and wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'email': 'customer@test.com',
        })
        cls.category_warranty = cls.env['product.category'].create({
            'name': 'Category with Warranty',
            'warranty_period': 12,
            'warranty_period_unit': 'month',
        })
        cls.category_no_warranty = cls.env['product.category'].create({
            'name': 'Category no Warranty',
            'warranty_period': 0,
            'warranty_period_unit': 'month',
        })
        cls.product_warranty = cls.env['product.product'].create({
            'name': 'Product with Warranty',
            'type': 'consu',
            'is_storable': True,
            'categ_id': cls.category_warranty.id,
        })
        cls.product_no_warranty = cls.env['product.product'].create({
            'name': 'Product no Warranty',
            'type': 'consu',
            'is_storable': True,
            'categ_id': cls.category_no_warranty.id,
        })
        cls.sales_user = cls.env['res.users'].create({
            'name': 'Warranty Sales User',
            'login': 'warranty_sales_user',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('sales_team.group_sale_salesman').id,
            ])],
        })
        cls.stock_user = cls.env['res.users'].create({
            'name': 'Warranty Stock User',
            'login': 'warranty_stock_user',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('stock.group_stock_user').id,
            ])],
        })

    def setUp(self):
        super().setUp()
        self.today = fields.Date.today()

    def _create_order(self, products=None, date_order=None):
        products = products or [self.product_warranty]
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'date_order': date_order or self.today,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            }) for product in products],
        })

    def _open_wizard(self, order, lines, period=3, unit='month', user=None):
        wizard = self.env['warranty.extension.wizard'].with_user(
            user or self.env.user).create({
                'order_id': order.id,
                'line_ids': [(6, 0, lines.ids)],
                'extension_period': period,
                'extension_unit': unit,
            })
        return wizard

    def test_sale_order_line_warranty_expiration_date(self):
        """Expiration date follows the product / category warranty."""
        so = self._create_order([self.product_warranty,
                                 self.product_no_warranty])
        line_warranty, line_no_warranty = so.order_line
        expected = self.product_warranty._get_warranty_expiration_date(
            so.date_order)
        self.assertEqual(line_warranty.sale_warranty_expiration_date, expected)
        self.assertFalse(line_no_warranty.sale_warranty_expiration_date)

    def test_sale_order_line_warranty_extension(self):
        """Extension days are added on top of the base warranty."""
        so = self._create_order()
        line = so.order_line
        base_exp = line.sale_warranty_expiration_date
        line.warranty_extension_days = 45
        self.assertEqual(line.sale_warranty_expiration_date,
                         base_exp + relativedelta(days=45))

    def test_sale_order_line_is_under_warranty_and_search(self):
        """is_under_warranty is computed and searchable with every operator."""
        so = self._create_order([self.product_warranty,
                                 self.product_no_warranty])
        line_warranty, line_no_warranty = so.order_line
        Line = self.env['sale.order.line']
        base = [('order_id', '=', so.id)]
        self.assertTrue(line_warranty.is_under_warranty)
        self.assertFalse(line_no_warranty.is_under_warranty)

        for domain in ([('is_under_warranty', '=', True)],
                       [('is_under_warranty', '!=', False)],
                       [('is_under_warranty', 'in', [True])]):
            self.assertEqual(Line.search(base + domain), line_warranty)
        for domain in ([('is_under_warranty', '=', False)],
                       [('is_under_warranty', '!=', True)],
                       [('is_under_warranty', 'not in', [True])]):
            # no warranty at all also counts as "not under warranty"
            self.assertEqual(Line.search(base + domain), line_no_warranty)
        self.assertEqual(
            Line.search(base + [('is_under_warranty', 'in', [True, False])]),
            so.order_line)

        # Expired warranty
        so.write({'date_order': self.today - timedelta(days=500)})
        self.assertFalse(line_warranty.is_under_warranty)
        self.assertFalse(Line.search(
            base + [('is_under_warranty', '=', True)]))
        self.assertEqual(
            Line.search(base + [('is_under_warranty', '=', False)]),
            so.order_line)

    def test_sale_order_display_extend_warranty(self):
        """display_extend_warranty follows the configuration parameter."""
        ICP = self.env['ir.config_parameter'].sudo()
        so = self._create_order()
        ICP.set_str('cyllo_sales.is_extend_warranty', False)
        so.invalidate_recordset()
        self.assertFalse(so.display_extend_warranty)
        ICP.set_str('cyllo_sales.is_extend_warranty', True)
        so.invalidate_recordset()
        self.assertTrue(so.display_extend_warranty)

    def test_sale_order_action_extend_warranty_and_wizard(self):
        """The action opens the wizard and the wizard extends the line."""
        so_no_war = self._create_order([self.product_no_warranty])
        with self.assertRaises(UserError):
            so_no_war.action_extend_warranty()

        so_war = self._create_order()
        so_line = so_war.order_line
        action = so_war.action_extend_warranty()
        self.assertEqual(action.get('res_model'), 'warranty.extension.wizard')

        wizard = self.env['warranty.extension.wizard'].with_context(
            action.get('context')).create({
                'order_id': so_war.id,
                'extension_period': 3,
                'extension_unit': 'month',
            })
        # a single warranty line is pre-selected by the action
        self.assertEqual(wizard.line_ids, so_line)
        base_exp = so_line.sale_warranty_expiration_date
        wizard.action_confirm()
        self.assertEqual(so_line.warranty_extension_days, 90)
        self.assertEqual(so_line.sale_warranty_expiration_date,
                         base_exp + relativedelta(days=90))

    def test_wizard_line_domain_lists_lines_under_warranty(self):
        """The wizard's line selector (domain) returns the lines under warranty."""
        so = self._create_order([self.product_warranty,
                                 self.product_no_warranty,
                                 self.product_warranty])
        found = self.env['sale.order.line'].search([
            ('order_id', '=', so.id), ('is_under_warranty', '=', True)])
        self.assertEqual(found, so.order_line.filtered(
            lambda line: line.product_id == self.product_warranty))

    def test_wizard_rejects_invalid_extension(self):
        """Zero / negative periods and an empty selection are refused."""
        so = self._create_order()
        line = so.order_line
        for period in (0, -5):
            with self.assertRaises(ValidationError):
                self._open_wizard(so, line, period=period).action_confirm()
        with self.assertRaises(UserError):
            self._open_wizard(so, line.browse()).action_confirm()
        self.assertEqual(line.warranty_extension_days, 0)

    def test_wizard_ignores_lines_not_extendable(self):
        """Lines of another order, expired lines or lines without warranty
        are never extended."""
        so = self._create_order([self.product_warranty,
                                 self.product_no_warranty])
        other = self._create_order()
        line_war, line_none = so.order_line
        wizard = self._open_wizard(so, line_war | line_none | other.order_line)
        wizard.action_confirm()
        self.assertEqual(line_war.warranty_extension_days, 90)
        self.assertEqual(line_none.warranty_extension_days, 0)
        self.assertEqual(other.order_line.warranty_extension_days, 0)

        expired = self._create_order(
            date_order=self.today - timedelta(days=500))
        with self.assertRaises(UserError):
            self._open_wizard(expired, expired.order_line).action_confirm()
        self.assertEqual(expired.order_line.warranty_extension_days, 0)

    def test_extension_requires_sales_group(self):
        """Inventory-only users cannot extend a warranty, Sales users can."""
        so = self._create_order()
        so.user_id = self.sales_user  # "own documents only" rule
        line = so.order_line
        with self.assertRaises(AccessError):
            so.with_user(self.stock_user).action_extend_warranty()
        with self.assertRaises(AccessError):
            self._open_wizard(so, line, user=self.stock_user).action_confirm()
        self.assertEqual(line.warranty_extension_days, 0)

        so.with_user(self.sales_user).action_extend_warranty()
        self._open_wizard(so, line, user=self.sales_user).action_confirm()
        self.assertEqual(line.warranty_extension_days, 90)

    def test_stock_move_line_warranty_propagation(self):
        """The warranty expiration date propagates to stock.move.line."""
        so = self._create_order()
        so_line = so.order_line
        so.action_confirm()
        picking = so.picking_ids
        self.assertTrue(picking)
        move = picking.move_ids.filtered(lambda m: m.sale_line_id == so_line)
        self.assertTrue(move)
        move_line = self.env['stock.move.line'].create({
            'move_id': move.id,
            'product_id': self.product_warranty.id,
            'uom_id': self.product_warranty.uom_id.id,
            'location_id': move.location_id.id,
            'location_dest_id': move.location_dest_id.id,
            'quantity': 1.0,
        })
        self.assertEqual(move_line.sale_warranty_expiration_date,
                         so_line.sale_warranty_expiration_date)
        # an extension is propagated as well
        so_line.warranty_extension_days = 30
        self.assertEqual(move_line.sale_warranty_expiration_date,
                         so_line.sale_warranty_expiration_date)
