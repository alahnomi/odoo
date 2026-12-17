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


class AccountTaxGroup(models.Model):
    """Odoo 20 dropped the tax closing accounts from tax groups; the tax return
    settlement (account.return) still posts against them, so keep them here."""
    _inherit = 'account.tax.group'

    tax_payable_account_id = fields.Many2one(
        comodel_name='account.account',
        check_company=True,
        string='Tax Payable Account',
        help="Tax current account used as a counterpart to the Tax Closing Entry when in favor of the authorities.")
    tax_receivable_account_id = fields.Many2one(
        comodel_name='account.account',
        check_company=True,
        string='Tax Receivable Account',
        help="Tax current account used as a counterpart to the Tax Closing Entry when in favor of the company.")
    advance_tax_payment_account_id = fields.Many2one(
        comodel_name='account.account',
        check_company=True,
        string='Tax Advance Account',
        help="Downpayments posted on this account will be considered by the Tax Closing Entry.")


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        res = super()._post_load_data(template_code, company, template_data)
        self._fill_tax_group_closing_accounts(company or self.env.company)
        return res

    @api.model
    def _fill_tax_group_closing_accounts(self, companies=None):
        """Default the tax groups' payable/receivable accounts to the chart's
        "Tax Payable"/"Tax Receivable" accounts, where they are not set yet."""
        if companies is None:
            companies = self.env['res.company'].search([('chart_template', '!=', False)])
        for company in companies:
            chart = self.with_company(company)
            payable = chart.ref('tax_payable', raise_if_not_found=False)
            receivable = chart.ref('tax_receivable', raise_if_not_found=False)
            groups = self.env['account.tax.group'].search([('company_id', '=', company.id)])
            if payable:
                groups.filtered(lambda g: not g.tax_payable_account_id).tax_payable_account_id = payable
            if receivable:
                groups.filtered(lambda g: not g.tax_receivable_account_id).tax_receivable_account_id = receivable
