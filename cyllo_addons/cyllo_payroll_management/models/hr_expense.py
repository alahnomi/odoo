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
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class HrExpense(models.Model):
    """Payroll integration on expenses.

    Odoo 19 removed `hr.expense.sheet`: the sheet/report layer was folded into
    `hr.expense` itself, so what used to extend the sheet now extends the
    expense. Its lifecycle also changed - `state` is a stored COMPUTE derived
    from `approval_state` and the linked account move, and the approval value
    is now 'approved' rather than 'approve'.
    """
    _inherit = 'hr.expense'

    report_to_payslip = fields.Boolean(
        string='Report to Payslip',
        copy=False,
        help='If checked, this expense will be included in the next payslip calculation'
    )
    payslip_id = fields.Many2one(
        'employee.payslip',
        string='Payslip',
        copy=False,
        readonly=True,
        help='The payslip where this expense was included'
    )

    @api.depends('payslip_id', 'payslip_id.state')
    def _compute_state(self):
        """Reflect payroll settlement status when an expense is paid via payslip."""
        super()._compute_state()
        for expense in self:
            if expense.payslip_id and not expense.account_move_id:
                if expense.payslip_id.state == 'paid':
                    expense.state = 'paid'
                elif expense.payslip_id.state == 'done':
                    expense.state = 'posted'

    def action_report_to_payslip(self):
        """Mark expense to be reported in next payslip"""
        for expense in self:
            if expense.state != 'approved':
                raise UserError(_('Only approved expenses can be reported to payslip.'))
            if expense.report_to_payslip:
                raise UserError(_('This expense is already reported to payslip.'))
            expense.sudo().write({'report_to_payslip': True})
        return True
