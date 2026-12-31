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
from unittest.mock import patch

from odoo.addons.cyllo_payroll_management.tests.common import (
    TestPayrollManagementBase,
)
from odoo.exceptions import UserError


class TestPayslipSendMail(TestPayrollManagementBase):
    """Tests for payslip email sending modes in configuration settings."""

    def test_settings_persists_payslip_send_mode(self):
        settings = self.env['res.config.settings'].create({
            'payslip_send_mode': 'when_paid',
        })
        settings.execute()
        self.assertEqual(self.env.company.payslip_send_mode, 'when_paid')

        settings_manual = self.env['res.config.settings'].create({
            'payslip_send_mode': 'manual',
        })
        settings_manual.execute()
        self.assertEqual(self.env.company.payslip_send_mode, 'manual')

    def test_when_paid_auto_sends_email_on_action_paid(self):
        self.employee_01.work_email = 'john@example.com'
        self.employee_payslip.company_id.payslip_send_mode = 'when_paid'
        self.employee_payslip.state = 'done'

        with patch.object(
            type(self.env['mail.template']), 'send_mail', return_value=1
        ) as mock_send:
            self.employee_payslip.action_paid()

        self.assertEqual(self.employee_payslip.state, 'paid')
        mock_send.assert_called_once()

    def test_manual_mode_does_not_auto_send_on_paid(self):
        self.employee_01.work_email = 'john@example.com'
        self.employee_payslip.company_id.payslip_send_mode = 'manual'
        self.employee_payslip.state = 'done'

        with patch.object(
            type(self.env['mail.template']), 'send_mail', return_value=1
        ) as mock_send:
            self.employee_payslip.action_paid()
            mock_send.assert_not_called()

            self.employee_payslip.action_send_payslip_mail()
            mock_send.assert_called_once()

    def test_manual_send_requires_done_or_paid_and_email(self):
        self.employee_payslip.state = 'draft'
        with self.assertRaises(UserError):
            self.employee_payslip.action_send_payslip_mail()

        self.employee_payslip.state = 'done'
        self.employee_01.work_email = False
        self.employee_01.private_email = False
        with self.assertRaises(UserError):
            self.employee_payslip.action_send_payslip_mail()
