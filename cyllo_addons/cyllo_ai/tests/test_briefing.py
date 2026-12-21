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
"""Tests for the Catch me up briefing (cyllo.ai.briefing)."""
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestBriefing(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['cyllo.ai.config'].search([]).write({'is_active': False})
        cls.Briefing = cls.env['cyllo.ai.briefing']
        cls.today = fields.Date.context_today(cls.Briefing)
        cls.company = cls.env['res.partner'].create({
            'name': 'Malabar Traders', 'is_company': True, 'customer_rank': 1})
        cls.contact = cls.env['res.partner'].create({
            'name': 'Purchase Head', 'parent_id': cls.company.id, 'email': 'head@malabar.test'})
        cls.product = cls.env['product.product'].create({
            'name': 'A4 Paper', 'type': 'consu', 'list_price': 100.0})

    def _invoice(self, due, amount=1000.0):
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.company.id,
            'invoice_date': due - timedelta(days=30),
            'invoice_date_due': due,
            'invoice_line_ids': [(0, 0, {'product_id': self.product.id, 'quantity': 1,
                                         'price_unit': amount, 'tax_ids': [(5, 0, 0)]})],
        })
        move.action_post()
        move.invoice_date_due = due
        return move

    def _order(self, when, amount):
        order = self.env['sale.order'].create({
            'partner_id': self.contact.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1,
                                   'price_unit': amount, 'tax_ids': [(5, 0, 0)]})],
        })
        order.action_confirm()
        order.date_order = when
        return order

    def test_overdue_invoice_is_a_high_risk_with_link(self):
        invoice = self._invoice(self.today - timedelta(days=47))
        brief = self.Briefing.get_catch_me_up('res.partner', res_id=self.contact.id)

        self.assertEqual(brief['title'], self.company.display_name)
        self.assertEqual(brief['mode'], 'record')
        self.assertNotIn('role', brief)
        risk = brief['risks'][0]
        self.assertEqual(risk['severity'], 'high')
        self.assertIn('47', risk['text'])
        self.assertEqual(risk['link']['res_model'], 'account.move')
        self.assertIn(invoice.id, risk['link']['domain'][0][2])
        receivable = next(k for k in brief['kpis'] if k['key'] == 'receivable')
        self.assertEqual(receivable['tone'], 'danger')
        rows = next(s for s in brief['sections'] if s['key'] == 'invoices_out')['rows']
        self.assertEqual(rows[0]['link'], {'res_model': 'account.move', 'res_id': invoice.id})

    def test_falling_orders_are_flagged(self):
        q_start = date(self.today.year, 3 * ((self.today.month - 1) // 3) + 1, 1)
        prev_start = q_start - relativedelta(months=3)
        self._order(datetime.combine(prev_start, datetime.min.time()), 6000.0)
        self._order(fields.Datetime.now(), 1000.0)
        brief = self.Briefing.get_catch_me_up('res.partner', res_id=self.company.id)

        sales = next(k for k in brief['kpis'] if k['key'] == 'sales')
        self.assertEqual(sales['tone'], 'danger')
        self.assertTrue(any('down 83' in r['text'] for r in brief['risks']))

    def test_nothing_urgent_gives_a_calm_briefing(self):
        brief = self.Briefing.get_catch_me_up('res.partner', res_id=self.company.id)
        self.assertEqual(brief['risks'], [])

    def test_user_without_accounting_rights_gets_partial_briefing(self):
        self._invoice(self.today - timedelta(days=47))
        user = new_test_user(self.env, login='cmu_basic', groups='base.group_user')
        brief = self.Briefing.with_user(user).get_catch_me_up(
            'res.partner', res_id=self.company.id)

        self.assertFalse(any(k['key'] == 'receivable' for k in brief['kpis']))
        self.assertFalse(any(r['link']['res_model'] == 'account.move' for r in brief['risks']))

    def test_unsupported_model_is_refused(self):
        with self.assertRaises(UserError):
            self.Briefing.get_catch_me_up('res.users', res_id=self.env.uid)

    def test_lead_past_closing_date(self):
        if 'crm.lead' not in self.env:
            self.skipTest('crm is not installed')
        lead = self.env['crm.lead'].create({
            'name': 'A4 paper annual contract', 'type': 'opportunity',
            'partner_id': self.company.id, 'expected_revenue': 50000,
            'date_deadline': self.today - timedelta(days=5),
        })
        brief = self.Briefing.get_catch_me_up('crm.lead', res_id=lead.id)

        self.assertEqual(brief['title'], lead.name)
        self.assertEqual(brief['risks'][0]['severity'], 'high')
        self.assertTrue(any(r['next_step'].startswith('Schedule') for r in brief['risks']))

    def test_project_with_late_tasks(self):
        if 'project.project' not in self.env:
            self.skipTest('project is not installed')
        project = self.env['project.project'].create({
            'name': 'Warehouse fit-out', 'partner_id': self.company.id})
        task = self.env['project.task'].create({
            'name': 'Install racks', 'project_id': project.id,
            'date_deadline': fields.Datetime.now() - timedelta(days=12)})
        brief = self.Briefing.get_catch_me_up('project.project', res_id=project.id)

        tasks = next(k for k in brief['kpis'] if k['key'] == 'tasks')
        self.assertEqual(tasks['tone'], 'danger')
        self.assertTrue(any('Install racks' in r['text'] for r in brief['risks']))
        rows = next(s for s in brief['sections'] if s['key'] == 'tasks')['rows']
        self.assertEqual(rows[0]['link'], {'res_model': 'project.task', 'res_id': task.id})

    # -- generic (field-whitelisted) models ------------------------------------

    def test_generic_record_only_returns_whitelisted_fields(self):
        order = self._order(fields.Datetime.now(), 500.0)
        brief = self.Briefing.get_catch_me_up('sale.order', res_id=order.id)

        self.assertEqual(brief['mode'], 'record')
        self.assertEqual(brief['res_model'], 'sale.order')
        self.assertEqual(brief['fields']['Customer'], self.contact.display_name)
        self.assertEqual(brief['fields']['Status'], 'Sales Order')
        self.assertNotIn('order_line', brief['fields'])
        self.assertNotIn('write_date', brief['fields'])

    def test_generic_list_returns_counts_and_a_bounded_sample(self):
        for _i in range(3):
            self._order(fields.Datetime.now(), 100.0)
        brief = self.Briefing.get_catch_me_up(
            'sale.order', domain=[('partner_id', '=', self.contact.id)])

        self.assertEqual(brief['mode'], 'list')
        self.assertEqual(brief['total'], 3)
        self.assertLessEqual(len(brief['sample']), 10)
        self.assertTrue(any(g['count'] for g in brief['groups']['state']))
        self.assertIn('at_risk', brief['sample'][0])

    def test_generic_list_names_at_risk_reason_and_top_contributors(self):
        for _i in range(3):
            self._order(fields.Datetime.now(), 100.0)
        brief = self.Briefing.get_catch_me_up(
            'sale.order', domain=[('partner_id', '=', self.contact.id)])

        self.assertIn('at_risk_reason', brief)
        self.assertTrue(brief['at_risk_reason'])
        top = brief['top_contributors']['top_by_value']
        self.assertEqual(top[0]['partner'], self.contact.display_name)
        self.assertEqual(top[0]['count'], 3)
        self.assertIn('total', top[0])

    def test_stock_move_has_no_partner_based_contributors(self):
        if 'stock.move' not in self.env:
            self.skipTest('stock is not installed')
        brief = self.Briefing.get_catch_me_up('stock.move', domain=[])
        self.assertNotIn('top_contributors', brief)

    def test_generic_model_respects_access_rights(self):
        self._order(fields.Datetime.now(), 500.0)
        user = new_test_user(self.env, login='cmu_generic_basic', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.Briefing.with_user(user).get_catch_me_up(
                'sale.order', domain=[('partner_id', '=', self.contact.id)])
