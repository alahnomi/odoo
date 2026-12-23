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
from odoo.fields import Command
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError


class TestSaleOrder(TransactionCase):
    """
    Test suite for verifying the functionality of the `action_merge_quotation`
    method in the Sale Order model.

    This test ensures:
        * Validation errors are correctly raised for invalid merge scenarios.
        * Quotations are properly merged when valid conditions are met.
        * Merged order lines consolidate quantities based on product and price.
        * Resulting actions and redirections are correctly returned.
    """
    @classmethod
    def setUpClass(cls):
        """
        Test data setup executed once for the entire test class.

        Creates:
            - Two partner records (partner_a, partner_b).
            - Two product records (product_a, product_b).
            - Initializes environment variables for sale orders and related models.
        """
        super(TestSaleOrder, cls).setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.SaleOrder = cls.env['sale.order']
        cls.Partner = cls.env['res.partner']
        cls.Product = cls.env['product.product']
        cls.partner_a = cls.Partner.create({'name': 'Test Partner A'})
        cls.partner_b = cls.Partner.create({'name': 'Test Partner B'})
        cls.product_a = cls.Product.create({
            'name': 'Test Product A',
            'type': 'service',
            'list_price': 100.0,
        })
        cls.product_b = cls.Product.create({
            'name': 'Test Product B',
            'type': 'service',
            'list_price': 50.0,
        })

    def test_action_merge_quotation(self):
        """
        Validate the `action_merge_quotation` behavior across multiple scenarios:

        Test Cases Covered:
            1. Single quotation merge attempt → Raises ValidationError.
            2. Merging quotations with different partners → Raises ValidationError.
            3. Merging quotations where one is not in draft → Raises ValidationError.
            4. Valid merge of quotations with same partner and draft state:
               - Consolidates order lines correctly.
               - Deletes original quotations.
               - Returns valid ir.actions.act_window redirect.
        """
        order1 = self.SaleOrder.create({'partner_id': self.partner_a.id})
        with self.assertRaisesRegex(
                ValidationError,
                "Please select at least two orders to merge."
        ):
            order1.action_merge_quotation()
        order1 = self.SaleOrder.create({'partner_id': self.partner_a.id})
        order2 = self.SaleOrder.create({'partner_id': self.partner_b.id})
        orders_to_merge = order1 | order2
        with self.assertRaisesRegex(
                ValidationError,
                "Selected orders have different partners."
        ):
            orders_to_merge.action_merge_quotation()
        order3 = self.SaleOrder.create({'partner_id': self.partner_a.id})
        order4 = self.SaleOrder.create({'partner_id': self.partner_a.id})
        order3.action_confirm()
        self.assertEqual(order3.state, 'sale')
        order_merges = order3 | order4
        with self.assertRaisesRegex(
                ValidationError,
                "Please select orders in the quotation state."
        ):
            order_merges.action_merge_quotation()
        order1 = self.SaleOrder.create({
            'partner_id': self.partner_a.id,
            'order_line': [
                (0, 0, {'product_id': self.product_a.id, 'product_uom_qty': 10,
                        'price_unit': 100.0}),
                (0, 0, {'product_id': self.product_b.id, 'product_uom_qty': 5,
                        'price_unit': 50.0}),
            ]
        })
        order2 = self.SaleOrder.create({
            'partner_id': self.partner_a.id,
            'order_line': [
                (0, 0, {'product_id': self.product_a.id, 'product_uom_qty': 7,
                        'price_unit': 100.0}),
                (0, 0, {'product_id': self.product_a.id, 'product_uom_qty': 3,
                        'price_unit': 110.0}),
            ]
        })
        order1_id = order1.id
        order2_id = order2.id
        orders_to_merge = order1 | order2
        original_order_count = self.SaleOrder.search_count([])
        action = orders_to_merge.action_merge_quotation()
        self.assertEqual(self.SaleOrder.search_count([]), original_order_count - 1)
        self.assertFalse(self.SaleOrder.browse(order1_id).exists())
        self.assertFalse(self.SaleOrder.browse(order2_id).exists())
        new_order_id = action.get('res_id')
        self.assertTrue(new_order_id)
        new_order = self.SaleOrder.browse(action['res_id'])
        self.assertEqual(new_order.partner_id, self.partner_a)
        self.assertEqual(len(new_order.order_line), 3)
        line_a_100 = new_order.order_line.filtered(
            lambda l: l.product_id == self.product_a and l.price_unit == 100.0
        )
        self.assertEqual(line_a_100.product_uom_qty, 17)
        line_b_50 = new_order.order_line.filtered(
            lambda l: l.product_id == self.product_b and l.price_unit == 50.0
        )
        self.assertEqual(line_b_50.product_uom_qty, 5)
        line_a_110 = new_order.order_line.filtered(
            lambda l: l.product_id == self.product_a and l.price_unit == 110.0
        )
        self.assertEqual(line_a_110.product_uom_qty, 3)
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'],'sale.order')
        self.assertEqual(action['view_mode'], 'form')
        self.assertEqual(action['target'], 'current')
        self.assertEqual(action['res_id'], new_order_id)

    def _create_order(self, lines, **values):
        return self.SaleOrder.create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create(line) for line in lines],
            **values,
        })

    def _line(self, **values):
        return {'product_id': self.product_a.id, 'product_uom_qty': 1,
                'price_unit': 100.0, **values}

    def _merge(self, orders):
        action = orders.action_merge_quotation()
        return self.SaleOrder.browse(action['res_id'])

    def test_merge_keeps_sections_and_notes(self):
        """Sections and notes are all kept, and no line changes section."""
        def section(name):
            return {'display_type': 'line_section', 'name': name}

        def note(name):
            return {'display_type': 'line_note', 'name': name}

        order1 = self._create_order([
            section('Hardware'), self._line(), note('First note')])
        order2 = self._create_order([
            self._line(), section('Software'), self._line(),
            note('Second note')])
        lines = self._merge(order1 | order2).order_line.sorted('sequence')
        product = self.product_a.display_name
        self.assertEqual(
            [line.name or line.product_id.display_name for line in lines],
            [product, 'Hardware', product, 'First note',
             'Software', product, 'Second note'])
        self.assertEqual(lines.mapped('product_uom_qty'),
                         [1, 0, 1, 0, 0, 1, 0])

    def test_merge_keeps_lines_without_product(self):
        lines = [{'name': name, 'product_uom_qty': 1, 'price_unit': 100.0}
                 for name in ('Installation', 'Training')]
        new_order = self._merge(
            self._create_order(lines[:1]) | self._create_order(lines[1:]))
        self.assertEqual(sorted(new_order.order_line.mapped('name')),
                         ['Installation', 'Training'])

    def test_merge_keeps_different_terms_apart(self):
        tax = self.env['account.tax'].create({
            'name': 'Merge Tax', 'amount': 10.0})
        order1 = self._create_order([self._line(tax_ids=[])])
        order2 = self._create_order([
            self._line(tax_ids=[], discount=20.0),
            self._line(tax_ids=[Command.set(tax.ids)]),
            self._line(tax_ids=[], name='Special description'),
        ])
        total = sum((order1 | order2).mapped('amount_total'))
        new_order = self._merge(order1 | order2)
        self.assertEqual(len(new_order.order_line), 4)
        self.assertAlmostEqual(new_order.amount_total, total)

    def test_merge_combined_line_keeps_price_and_discount(self):
        lines = [self._line(price_unit=75.0, discount=10.0, tax_ids=[])]
        new_order = self._merge(
            self._create_order(lines) | self._create_order(lines))
        self.assertEqual(new_order.order_line.product_uom_qty, 2)
        self.assertEqual(new_order.order_line.price_unit, 75.0)
        self.assertEqual(new_order.order_line.discount, 10.0)

    def test_merge_foreign_currency(self):
        """Prices and currency of the quotations are left unchanged."""
        currency = self.env.ref('base.EUR')
        if currency == self.env.company.currency_id:
            currency = self.env.ref('base.USD')
        currency.active = True
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'rate': 1.25,
            'company_id': self.env.company.id})
        pricelist = self.env['product.pricelist'].create({
            'name': 'Foreign', 'currency_id': currency.id})
        lines = [self._line(price_unit=125.0)]
        foreign = self._create_order(lines, pricelist_id=pricelist.id)
        with self.assertRaisesRegex(
                ValidationError, "Selected orders have different currencies."):
            (foreign | self._create_order(lines)).action_merge_quotation()
        new_order = self._merge(
            foreign | self._create_order(lines, pricelist_id=pricelist.id))
        self.assertEqual(new_order.currency_id, currency)
        self.assertEqual(new_order.order_line.price_unit, 125.0)
        self.assertEqual(new_order.order_line.product_uom_qty, 2)
