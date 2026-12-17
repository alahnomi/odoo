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
from odoo.tests.common import TransactionCase


class TestResConfigSettings(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Settings = cls.env['res.config.settings']
        cls.IrDefault = cls.env['ir.default']
        cls.Account = cls.env['account.account']
        cls.Journal = cls.env['account.journal']
        cls.Company = cls.env.company

        # Minimal accounts (safe types)
        cls.income_account = cls.Account.create({
            'name': 'Test Income',
            'code': 'TINCOME',
            'account_type': 'income',
        })

        cls.expense_account = cls.Account.create({
            'name': 'Test Expense',
            'code': 'TEXPENSE',
            'account_type': 'expense',
        })

        cls.stock_account = cls.Account.create({
            'name': 'Stock Valuation',
            'code': 'TSTOCK',
            'account_type': 'asset_current',
        })

        cls.stock_journal = cls.Journal.create({
            'name': 'Stock Journal',
            'code': 'STK',
            'type': 'general',
            'company_id': cls.Company.id,
        })

    # ---------------------------------------------------------
    # TEST 01: Account domain excludes unwanted account types
    # ---------------------------------------------------------
    def test_01_get_account_domain(self):
        domain = self.Settings._get_account_domain()


        self.assertIn(
            ('account_type', 'not in', [
                'asset_receivable',
                'liability_payable',
                'asset_cash',
                'liability_credit_card',
                'off_balance'
            ]),
            domain
        )

    # ---------------------------------------------------------
    # TEST 02: default_get reads ir.default values
    # ---------------------------------------------------------
    def test_02_default_get_reads_defaults(self):
        self.IrDefault.set(
            'product.category',
            'property_account_income_categ_id',
            self.income_account.id,
            company_id=self.Company.id,
        )

        self.IrDefault.set(
            'product.category',
            'property_account_expense_categ_id',
            self.expense_account.id,
            company_id=self.Company.id,
        )

        res = self.Settings.default_get([
            'property_account_income_categ_id',
            'property_account_expense_categ_id'
        ])

        self.assertEqual(
            res['property_account_income_categ_id'],
            self.income_account.id
        )
        self.assertEqual(
            res['property_account_expense_categ_id'],
            self.expense_account.id
        )

    # ---------------------------------------------------------
    # TEST 03: set_values stores ir.default values
    # ---------------------------------------------------------
    def test_03_set_values_sets_defaults(self):
        settings = self.Settings.create({
            'property_account_income_categ_id': self.income_account.id,
            'property_account_expense_categ_id': self.expense_account.id,
            'property_stock_valuation_account_id': self.stock_account.id,
            'property_stock_journal': self.stock_journal.id,
        })

        settings.set_values()

        self.assertEqual(
            self.IrDefault._get(
                'product.category',
                'property_account_income_categ_id',
                company_id=self.Company.id,
            ),
            self.income_account.id
        )
        self.assertEqual(
            self.IrDefault._get(
                'product.category',
                'property_stock_journal',
                company_id=self.Company.id,
            ),
            self.stock_journal.id
        )

    # ---------------------------------------------------------
    # TEST 04: set_values then default_get round-trips
    # ---------------------------------------------------------
    def test_04_set_values_default_get_round_trip(self):
        settings = self.Settings.create({
            'property_account_income_categ_id': self.income_account.id,
            'property_account_expense_categ_id': self.expense_account.id,
            'property_stock_valuation_account_id': self.stock_account.id,
            'property_stock_journal': self.stock_journal.id,
        })

        settings.set_values()

        res = self.Settings.default_get([
            'property_stock_valuation_account_id',
            'property_stock_journal',
        ])

        self.assertEqual(
            res['property_stock_valuation_account_id'],
            self.stock_account.id
        )
        self.assertEqual(
            res['property_stock_journal'],
            self.stock_journal.id
        )
