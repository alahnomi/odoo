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


class ProductCategory(models.Model):
    _inherit = "product.category"

    @api.onchange('property_valuation')
    def _onchange_property_valuation(self):
        """Materialize the company-level defaults on the category when
        switching to perpetual (real time) valuation"""
        if self.property_valuation == 'real_time':
            if not self.property_stock_valuation_account_id:
                self.property_stock_valuation_account_id = \
                    self._get_default_property_account(
                        'property_stock_valuation_account_id')
            if not self.property_stock_journal:
                self.property_stock_journal = \
                    self._get_default_property_journal()

    def _get_default_property_account(self, property_field):
        """Get the company-level default account from ir.default"""
        account_id = self.env['ir.default'].sudo()._get(
            'product.category', property_field,
            company_id=self.env.company.id)
        if account_id:
            return self.env['account.account'].browse(account_id)
        return False

    def _get_default_property_journal(self):
        """Get the company-level default stock journal from ir.default"""
        journal_id = self.env['ir.default'].sudo()._get(
            'product.category', 'property_stock_journal',
            company_id=self.env.company.id)
        if journal_id:
            return self.env['account.journal'].browse(journal_id)
        return False

    @api.model_create_multi
    def create(self, vals_list):
        """Ensure stock accounting defaults are properly set on creation"""
        categories = super().create(vals_list)
        for category in categories:
            if category.property_valuation == 'real_time':
                category._onchange_property_valuation()
        return categories

    def write(self, vals):
        """Ensure stock accounting defaults are maintained on write"""
        res = super().write(vals)
        if vals.get('property_valuation') == 'real_time':
            for category in self:
                category._onchange_property_valuation()
        return res
