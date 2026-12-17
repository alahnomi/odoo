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

PROPERTY_FIELDS = [
    'property_stock_journal',
    'property_account_income_categ_id',
    'property_account_expense_categ_id',
    'property_stock_valuation_account_id',
]


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    property_account_expense_categ_id = fields.Many2one(
        'account.account', "Expense Account",
        check_company=True,
        domain=lambda self: self._get_account_domain())
    property_account_income_categ_id = fields.Many2one(
        'account.account', "Income Account",
        check_company=True,
        domain=lambda self: self._get_account_domain())
    property_stock_valuation_account_id = fields.Many2one(
        'account.account', "Stock Valuation Account",
        check_company=True)
    property_stock_journal = fields.Many2one(
        'account.journal', "Stock Journal",
        check_company=True)

    @api.model
    def _get_account_domain(self):
        excluded_types = [
            'asset_receivable',
            'liability_payable',
            'asset_cash',
            'liability_credit_card',
            'off_balance'
        ]
        return [
            ('account_type', 'not in', excluded_types)
        ]

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ir_default = self.env['ir.default'].sudo()
        category_fields = self.env['product.category']._fields
        for field_name in PROPERTY_FIELDS:
            if field_name not in fields_list:
                continue
            res_id = ir_default._get(
                'product.category', field_name,
                company_id=self.env.company.id)
            if res_id:
                comodel = category_fields[field_name].comodel_name
                if record := self.env[comodel].browse(res_id).exists():
                    res[field_name] = record.id
        return res

    def set_values(self):
        super().set_values()
        ir_default = self.env['ir.default']
        for field_name in PROPERTY_FIELDS:
            ir_default.set(
                'product.category', field_name,
                self[field_name].id or False,
                company_id=self.company_id.id)
