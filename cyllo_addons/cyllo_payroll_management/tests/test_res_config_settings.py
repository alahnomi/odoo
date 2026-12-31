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
from datetime import date
import logging
from odoo.exceptions import ValidationError
from odoo.addons.cyllo_payroll_management.tests.common import \
    TestPayrollManagementBase

_logger = logging.getLogger(__name__)


class TestResConfigSettings(TestPayrollManagementBase):
    """Test for settings"""
    def test_onchange_batch_move_line_true(self):
        _logger.info('Test for onchange batch move line')
        self.config_settings_model = self.env['res.config.settings']
        config_settings = self.config_settings_model.create({})
        config_settings.batch_move_line = True
        config_settings._onchange_batch_move_line()
        self.assertTrue(self.env.user.company_id.batch_move_line)
        _logger.info('Test success for onchange batch move line')

    def test_onchange_batch_move_line_false(self):
        _logger.info('Test for onchange batch move line')
        self.config_settings_model = self.env['res.config.settings']
        config_settings = self.config_settings_model.create({})
        config_settings.batch_move_line = False
        config_settings._onchange_batch_move_line()
        self.assertFalse(self.env.user.company_id.batch_move_line)
        _logger.info('Test success for onchange batch move line false')

    def test_ytd_reset_date_defaults_and_persistence(self):
        """YTD reset day and month default to Jan 1 and persist on res.company."""
        company = self.env.company
        self.assertEqual(company.ytd_reset_day, 1)
        self.assertEqual(company.ytd_reset_month, '1')

        settings = self.env['res.config.settings'].create({
            'ytd_reset_day': 6,
            'ytd_reset_month': '4',
        })
        settings.execute()
        self.assertEqual(company.ytd_reset_day, 6)
        self.assertEqual(company.ytd_reset_month, '4')

    def test_ytd_reset_day_validation(self):
        """Invalid day-of-month combinations raise ValidationError."""
        with self.assertRaises(ValidationError):
            self.env.company.write({'ytd_reset_day': 31, 'ytd_reset_month': '2'})
        with self.assertRaises(ValidationError):
            self.env.company.write({'ytd_reset_day': 0, 'ytd_reset_month': '1'})
        # Feb 29 is allowed
        self.env.company.write({'ytd_reset_day': 29, 'ytd_reset_month': '2'})
        self.assertEqual(self.env.company._get_ytd_start_date(date(2025, 3, 15)), date(2025, 2, 28))
        self.assertEqual(self.env.company._get_ytd_start_date(date(2024, 3, 15)), date(2024, 2, 29))

    def test_get_ytd_start_date_across_reset_boundary(self):
        """_get_ytd_start_date rolls back to the prior year before reset date."""
        self.env.company.write({'ytd_reset_day': 1, 'ytd_reset_month': '4'})
        self.assertEqual(self.env.company._get_ytd_start_date(date(2026, 3, 31)), date(2025, 4, 1))
        self.assertEqual(self.env.company._get_ytd_start_date(date(2026, 4, 1)), date(2026, 4, 1))

