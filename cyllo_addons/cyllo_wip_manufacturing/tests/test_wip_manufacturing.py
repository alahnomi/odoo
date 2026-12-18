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
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestWipSettings(AccountTestInvoicingCommon):
    """Tests of the manufacturing WIP account settings."""

    def test_settings_write_through_to_company(self):
        """The settings screen writes the WIP accounts to the company."""
        wip = self.env['account.account'].create({
            'name': 'Test WIP', 'code': 'TWIP01',
            'account_type': 'asset_current', 'reconcile': True,
        })
        overhead = self.env['account.account'].create({
            'name': 'Test WIP Overhead', 'code': 'TWIP02',
            'account_type': 'expense',
        })
        journal = self.company_data['default_journal_misc']
        self.env['res.config.settings'].create({
            'wip_journal_id': journal.id,
            'account_production_wip_account_id': wip.id,
            'account_production_wip_overhead_account_id': overhead.id,
        }).execute()
        company = self.env.company
        self.assertEqual(company.account_production_wip_account_id, wip)
        self.assertEqual(
            company.account_production_wip_overhead_account_id, overhead)
        self.assertEqual(company.wip_journal_id, journal)
