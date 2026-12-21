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
"""Tests for the per-model "catch me up" list builders (cyllo.ai.briefing):
each list model gets tailored analysis, not a plain record count."""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestCatchMeUpLists(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['cyllo.ai.config'].search([]).write({'is_active': False})
        cls.Briefing = cls.env['cyllo.ai.briefing']
        cls.today = fields.Date.context_today(cls.Briefing)
        cls.partner = cls.env['res.partner'].create({
            'name': 'List Analysis Co', 'is_company': True, 'customer_rank': 1})
        cls.product = cls.env['product.product'].create({
            'name': 'Catch Me Up Widget', 'type': 'consu', 'list_price': 100.0})

    def _sale_order(self, amount=1000.0):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1,
                                   'price_unit': amount, 'tax_ids': [(5, 0, 0)]})],
        })
        order.action_confirm()
        return order

    def _invoice_sale_order(self, order, due, invoice_date=None):
        invoice = order._create_invoices()
        if invoice_date:
            # Odoo 19 locks invoice_date once the move is posted.
            invoice.invoice_date = invoice_date
        invoice.action_post()
        invoice.invoice_date_due = due
        return invoice

    def test_sales_invoice_breakdown_unpaid_due_today_and_stuck(self):
        overdue = self._invoice_sale_order(
            self._sale_order(500.0), self.today - timedelta(days=10))
        due_today = self._invoice_sale_order(self._sale_order(300.0), self.today)
        stuck = self._invoice_sale_order(
            self._sale_order(200.0), self.today - timedelta(days=20),
            invoice_date=self.today - timedelta(days=20))
        # payment_state is computed/stored; writing it directly (no payment
        # lines added) is the lightweight way to simulate "stuck in payment"
        # without a bank journal / payment wizard in this test's minimal setup.
        stuck.write({'payment_state': 'in_payment'})

        brief = self.Briefing.get_catch_me_up(
            'sale.order', domain=[('partner_id', '=', self.partner.id)])

        self.assertEqual(brief['mode'], 'list')
        unpaid_names = [r['invoice'] for r in brief.get('unpaid_invoices', [])]
        due_today_names = [r['invoice'] for r in brief.get('invoices_due_today', [])]
        stuck_names = [r['invoice'] for r in brief.get('invoices_stuck_in_payment', [])]
        self.assertIn(overdue.name, unpaid_names)
        self.assertIn(due_today.name, due_today_names)
        self.assertIn(stuck.name, stuck_names)
        self.assertNotIn(overdue.name, due_today_names)

    def test_purchase_invoice_breakdown_mirrors_sales(self):
        if 'purchase.order' not in self.env:
            self.skipTest('purchase is not installed')
        order = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_qty': 1,
                                   'price_unit': 400.0})],
        })
        order.button_confirm()
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.invoice_date_due = self.today - timedelta(days=5)
        bill.action_post()

        brief = self.Briefing.get_catch_me_up(
            'purchase.order', domain=[('partner_id', '=', self.partner.id)])

        self.assertEqual(brief['mode'], 'list')
        self.assertIn(bill.name, [r['invoice'] for r in brief.get('unpaid_invoices', [])])

    def test_journal_entries_summary_and_anomalies(self):
        for _i in range(6):
            self._invoice_sale_order(self._sale_order(100.0), self.today)
        outlier = self._invoice_sale_order(self._sale_order(100000.0), self.today)

        brief = self.Briefing.get_catch_me_up(
            'account.move', domain=[('partner_id', '=', self.partner.id)])

        self.assertEqual(brief['mode'], 'list')
        self.assertIn('posted_total', brief)
        self.assertIn('total_value', brief)
        self.assertNotIn('sample', brief)  # overall summary, not a plain record list
        self.assertTrue(any(a['entry'] == outlier.name for a in brief['anomalies']))

    def test_crm_leads_list_names_due_today_and_best_chance(self):
        if 'crm.lead' not in self.env:
            self.skipTest('crm is not installed')
        Lead = self.env['crm.lead']
        hot = Lead.create({
            'name': 'Hot deal', 'type': 'opportunity', 'partner_id': self.partner.id,
            'expected_revenue': 50000, 'probability': 90})
        quiet = Lead.create({
            'name': 'Quiet deal', 'type': 'opportunity', 'partner_id': self.partner.id,
            'expected_revenue': 5000, 'probability': 20})
        quiet.date_last_stage_update = fields.Datetime.now() - timedelta(days=40)
        due_today = Lead.create({
            'name': 'Deadline today', 'type': 'opportunity', 'partner_id': self.partner.id,
            'expected_revenue': 8000, 'probability': 30, 'date_deadline': self.today})

        brief = self.Briefing.get_catch_me_up(
            'crm.lead', domain=[('partner_id', '=', self.partner.id)])

        self.assertEqual(brief['mode'], 'list')
        self.assertIn(hot.name, [r['lead'] for r in brief['best_chance_to_convert']])
        self.assertIn(due_today.name, [r['lead'] for r in brief['deadline_today']])
        self.assertIn(quiet.name, [r['lead'] for r in brief['needs_followup']])
        self.assertIn(hot.name, [r['lead'] for r in brief['needs_activity']])

    def test_helpdesk_focus_tickets_name_why_and_next_step(self):
        if 'helpdesk.ticket' not in self.env:
            self.skipTest('helpdesk is not installed')
        team = self.env['helpdesk.team'].create({'name': 'Catch Me Up Support'})
        urgent = self.env['helpdesk.ticket'].create({
            'name': 'Server down', 'team_id': team.id, 'customer_id': self.partner.id,
            'sla_failed': True})
        calm = self.env['helpdesk.ticket'].create({
            'name': 'Minor question', 'team_id': team.id, 'customer_id': self.partner.id})

        brief = self.Briefing.get_catch_me_up(
            'helpdesk.ticket', domain=[('team_id', '=', team.id)])

        self.assertEqual(brief['mode'], 'list')
        focus_names = [r['ticket'] for r in brief['focus_tickets']]
        self.assertTrue(any(urgent.name in name for name in focus_names))
        self.assertTrue(all(calm.name not in name for name in focus_names))
        urgent_row = next(r for r in brief['focus_tickets'] if urgent.name in r['ticket'])
        self.assertIn('SLA', urgent_row['reason'])
        self.assertTrue(urgent_row['next_step'])

    def test_inventory_moves_scheduled_today_and_delayed(self):
        if 'stock.move' not in self.env:
            self.skipTest('stock is not installed')
        order = self._sale_order(100.0)
        moves = order.picking_ids.move_ids
        if not moves:
            self.skipTest('no stock moves generated for this sale order')
        moves.write({'date': fields.Datetime.now() - timedelta(days=3)})

        brief = self.Briefing.get_catch_me_up(
            'stock.move', domain=[('id', 'in', moves.ids)])

        self.assertEqual(brief['mode'], 'list')
        self.assertTrue(brief['delayed'])
        self.assertGreaterEqual(brief['delayed'][0]['delay_days'], 1)
