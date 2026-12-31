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
import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

MONTH_SELECTION = [
    ('1', 'January'),
    ('2', 'February'),
    ('3', 'March'),
    ('4', 'April'),
    ('5', 'May'),
    ('6', 'June'),
    ('7', 'July'),
    ('8', 'August'),
    ('9', 'September'),
    ('10', 'October'),
    ('11', 'November'),
    ('12', 'December'),
]


class ResCompany(models.Model):
    """Extends the `res.company` model to add payroll configuration fields."""
    _inherit = 'res.company'

    batch_move_line = fields.Boolean(string='Batch Move', help='To get the value from the settings')
    advance_salary_account_id = fields.Many2one('account.account', string='Advance Salary Account',
                                               help='Account to be used for Advance Salary bill creation (Debit Account)')
    advance_salary_payment_account_id = fields.Many2one('account.account', string='Advance Salary Payment Account',
                                                       help='Account to be used for Advance Salary payment (Credit Account)')
    payslip_send_mode = fields.Selection(
        [
            ('when_paid', 'When Paid'),
            ('manual', 'Manually'),
        ],
        string='Send Payslips by Mail',
        default='manual',
        help='Choose whether payslips are sent to employees automatically when paid or manually.',
    )
    ytd_reset_day = fields.Integer(
        string='YTD Reset Day',
        default=1,
        required=True,
        help='Day of the month on which Year-To-Date (YTD) payroll totals reset.',
    )
    ytd_reset_month = fields.Selection(
        MONTH_SELECTION,
        string='YTD Reset Month',
        default='1',
        required=True,
        help='Month in which Year-To-Date (YTD) payroll totals reset.',
    )

    @api.constrains('ytd_reset_day', 'ytd_reset_month')
    def _check_ytd_reset_day(self):
        """Ensure YTD reset day is valid for the selected month."""
        for rec in self:
            if not rec.ytd_reset_month:
                continue
            if rec.ytd_reset_day == 29 and rec.ytd_reset_month == '2':
                continue
            max_day = calendar.monthrange(2001, int(rec.ytd_reset_month))[1]
            if rec.ytd_reset_day < 1 or rec.ytd_reset_day > max_day:
                raise ValidationError(_(
                    "Invalid YTD reset day %(day)s for the selected month. "
                    "Please enter a day between 1 and %(max_day)s.",
                    day=rec.ytd_reset_day,
                    max_day=max_day,
                ))

    def _get_ytd_start_date(self, reference_date):
        """Return the YTD period start date containing `reference_date`."""
        self.ensure_one()
        ref_date = fields.Date.to_date(reference_date)
        month = int(self.ytd_reset_month or '1')
        day = self.ytd_reset_day or 1
        candidate_day = min(day, calendar.monthrange(ref_date.year, month)[1])
        candidate = date(ref_date.year, month, candidate_day)
        if candidate <= ref_date:
            return candidate
        prev_year = ref_date.year - 1
        prev_day = min(day, calendar.monthrange(prev_year, month)[1])
        return date(prev_year, month, prev_day)
