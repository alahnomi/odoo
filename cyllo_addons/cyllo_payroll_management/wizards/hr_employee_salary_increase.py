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
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount, format_date


class HrEmployeeSalaryIncrease(models.TransientModel):
    """Wizard to configure and apply a salary increase for an employee."""
    _name = 'hr.employee.salary.increase'
    _description = 'Employee Salary Increase'

    @api.model
    def _default_employee_id(self):
        if self.env.context.get('active_model') in (False, 'hr.employee'):
            return self.env.context.get('active_id')
        return False

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        default=_default_employee_id,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id',
        store=True,
    )
    date_of_increase = fields.Date(
        string='Date of Salary Increase',
        required=True,
        default=fields.Date.context_today,
    )
    increase_rate = fields.Float(
        string='Increase Rate',
        default=0.0,
        help='Percentage rate by which the employee wage will be increased.',
    )
    applies_on = fields.Selection(
        [
            ('full', 'Full Wage'),
            ('capped', 'Capped Wage'),
        ],
        string='Applies on',
        required=True,
        default='full',
        help='Choose whether the increase rate applies to the full wage or up to a capped wage.',
    )
    capped_wage = fields.Monetary(
        string='Wage Cap',
        currency_field='currency_id',
        default=0.0,
        help='Maximum wage amount on which the percentage increase applies.',
    )
    extra_amount = fields.Monetary(
        string='Extra Amount',
        currency_field='currency_id',
        default=0.0,
    )

    @api.depends('employee_id', 'employee_id.currency_id')
    def _compute_currency_id(self):
        for wizard in self:
            wizard.currency_id = (
                wizard.employee_id.currency_id or self.env.company.currency_id
            )

    def _validate_inputs(self):
        """Ensure wizard input values are valid before updating the wage."""
        self.ensure_one()
        if self.increase_rate < 0 or self.extra_amount < 0:
            raise ValidationError(
                _('Increase Rate and Extra Amount cannot be negative.')
            )
        if self.applies_on == 'capped' and self.capped_wage <= 0:
            raise ValidationError(
                _('Wage Cap must be greater than zero when applying on Capped Wage.')
            )

    def _compute_new_wage(self, current_wage):
        """Return the updated wage based on rate, cap option, and extra amount."""
        self.ensure_one()
        applicable_wage = (
            current_wage
            if self.applies_on == 'full'
            else min(current_wage, self.capped_wage)
        )
        increase_amount = (
            applicable_wage * (self.increase_rate / 100.0) + self.extra_amount
        )
        currency = self.currency_id or self.env.company.currency_id
        return currency.round(current_wage + increase_amount)

    def _prepare_chatter_body(self, old_wage, new_wage):
        """Build the HTML chatter message summarizing the salary increase."""
        self.ensure_one()
        currency = self.currency_id or self.env.company.currency_id
        applies_on_label = dict(
            self._fields['applies_on'].selection
        ).get(self.applies_on, self.applies_on)

        lines = [
            Markup('<strong>%s</strong>') % _('Salary Increase Applied'),
            Markup('<li>%s: %s</li>') % (
                _('Date of Salary Increase'),
                format_date(self.env, self.date_of_increase),
            ),
            Markup('<li>%s: %s%%</li>') % (
                _('Increase Rate'),
                f'{self.increase_rate:g}',
            ),
            Markup('<li>%s: %s</li>') % (
                _('Applies on'),
                applies_on_label,
            ),
        ]
        if self.applies_on == 'capped':
            lines.append(
                Markup('<li>%s: %s</li>') % (
                    _('Wage Cap'),
                    format_amount(self.env, self.capped_wage, currency),
                )
            )
        lines.extend([
            Markup('<li>%s: %s</li>') % (
                _('Extra Amount'),
                format_amount(self.env, self.extra_amount, currency),
            ),
            Markup('<li>%s: %s &rarr; %s</li>') % (
                _('Wage'),
                format_amount(self.env, old_wage, currency),
                format_amount(self.env, new_wage, currency),
            ),
        ])
        return Markup('%s<ul>%s</ul>') % (lines[0], Markup('').join(lines[1:]))

    def action_confirm(self):
        """Apply the salary increase to the employee wage and log on chatter."""
        self.ensure_one()
        self._validate_inputs()
        employee = self.employee_id
        if not employee.version_id:
            raise UserError(
                _('No contract version found for employee %s.', employee.name)
            )

        old_wage = employee.wage or 0.0
        new_wage = self._compute_new_wage(old_wage)
        employee.write({'wage': new_wage})
        employee.message_post(
            body=self._prepare_chatter_body(old_wage, new_wage),
            subtype_xmlid='mail.mt_note',
        )
        return {'type': 'ir.actions.act_window_close'}
