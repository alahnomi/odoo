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

from odoo import Command, api, models


class CommissionPlan(models.Model):
    """Commission of the sale orders on the commission plan"""
    _inherit = 'commission.plan'

    @api.depends(
        'team_id.order_ids.state',
        'team_id.order_ids.payment_state',
        'team_id.order_ids.order_line.price_subtotal_latest',
        'user_ids.user_id.order_ids.state',
        'user_ids.user_id.order_ids.payment_state',
        'user_ids.user_id.order_ids.order_line.price_subtotal_latest',
    )
    def _compute_commission_report_ids(self):
        """Add the sale order dependencies to the commission report
        computation."""
        return super()._compute_commission_report_ids()

    def _prepare_extra_commission_reports(self, members, salespeople, today,
                                          commission_reports):
        """Prepare the commission reports of the sale orders."""
        super()._prepare_extra_commission_reports(
            members, salespeople, today, commission_reports)
        self._prepare_sale_commission_reports(
            members, salespeople, today, commission_reports)

    def _prepare_sale_commission_reports(self, members, salespeople, today,
                                         commission_reports):
        """Append the commands creating the commission reports of the sale
        orders to ``commission_reports``."""
        self.ensure_one()
        record = self
        if not record.apply_sale_order:
            # Sale orders are not part of this plan.
            return
        plan = record
        period_type = record.frequency
        target_commissions = record.target_commission_ids
        sale_orders = record._get_related_order_lines_and_orders()
        all_orders = sale_orders['orders']
        all_order_lines = sale_orders['order_lines']
        for user in members:
            if user in record.duplicate_user_ids:
                continue
            user_salesperson = salespeople.filtered(
                lambda p: p.user_id == user) if salespeople else []
            user_date_from = user_salesperson.date_from if user_salesperson else None
            user_date_to = user_salesperson.date_to if user_salesperson else None
            for period in record.commission_frequency_ids:
                source_orders = []
                from_date = max(period.date_from,
                                user_date_from) if user_date_from else period.date_from
                to_date = min(period.date_to,
                              user_date_to) if user_date_to else period.date_to
                valid_period = self._is_valid_commission_period(period_type,
                                                                to_date,
                                                                today)
                if record.type == 'target':
                    source_orderlines = []
                    user_orders = all_orders.filtered(lambda
                                                          o: from_date <= o.order_date <= to_date and o.user_id == user)
                    periodic_order_lines = all_order_lines.search(
                        [('order_id', 'in',
                          user_orders.ids)]) if all_order_lines else \
                        self.env['sale.order.line']
                    order_ids = user_orders.mapped('id')
                    periodic_order_lines_ids = periodic_order_lines.mapped(
                        'id')
                    for id in order_ids:
                        source_orders.append(id)
                    for id in periodic_order_lines_ids:
                        source_orderlines.append(id)
                    total_amount = sum(
                        periodic_order_lines.mapped(
                            'price_subtotal_latest')) if periodic_order_lines else sum(
                        user_orders.mapped('amount_untaxed_latest'))
                    if period.amount:
                        achieved_pct = (total_amount / period.amount)
                        matched_rates = target_commissions.filtered(
                            lambda p: achieved_pct >= p.target_rate
                        )
                        if matched_rates:
                            commission_target_rate = max(
                                matched_rates.mapped('target_rate'))
                            commission_target = target_commissions.filtered(
                                lambda
                                    c: c.target_rate == commission_target_rate
                            )
                            if commission_target and commission_target.amount > 0 and valid_period:
                                target_rate = commission_target.target_rate
                                commission_amount = commission_target.amount
                                order = self.env['sale.order']
                                self.prepare_commission_reports(plan, user,
                                                                period,
                                                                total_amount,
                                                                target_rate,
                                                                commission_amount,
                                                                order,
                                                                commission_reports,
                                                                source_orders,
                                                                source_orderlines)
                elif record.type == 'contribution':
                    for contribution in record.contribution_ids:
                        target_rate = 0.0
                        self._process_contribution_commissions(
                            contribution.type_id.type,
                            contribution.rate,
                            contribution.order_ids,
                            contribution.order_line_ids,
                            user,
                            from_date, to_date,
                            valid_period, period_type, today,
                            plan, period, target_rate,
                            commission_reports, source_orders)

    def prepare_commission_reports(self, plan, user, period, total_amount,
                                   target_rate, commission_amount, order,
                                   commission_reports, source_orders,
                                   source_orderlines):
        report_vals = {
            'plan_id': plan.id,
            'user_id': user.id,
            'period_id': period.id,
            'achieve_amount': total_amount,
            'commission_amount': commission_amount,
            'achieve_rate': target_rate,
            'order_id': order.id,
            'order_ids': source_orders,
            'orderline_ids': source_orderlines,
            'date': order.order_date,
            'target_amount': period.amount if plan.type == 'target' else 0.0,
        }
        domain = [('plan_id', '=', plan.id), ('user_id', '=', user.id),
                  ('period_name', '=', period.name),
                  ('source', '=', 'sale'), ]
        if plan.type == 'contribution':
            domain.append(('order_id', '=', order.id))

        report_model = self.env['commission.report']
        existing_report = report_model.search(domain, limit=1)

        if existing_report:
            existing_report.write(report_vals)
        else:
            commission_reports.append(Command.create(report_vals))

    def _get_related_order_lines_and_orders(self):
        """Return order lines and corresponding orders based on the plan type and rules."""
        self.ensure_one()
        order_lines = self.env['sale.order.line']
        orders = self.env['sale.order']
        if self.type_id.type == 'sale':
            domain = []
            if self.type_id.sales_rule_to_apply:
                domain = eval(self.type_id.sales_rule_to_apply)
            domain.append(('order_id.is_paid', '=', True))
            order_lines = self.env['sale.order.line'].search(domain)
            orders = order_lines.mapped('order_id')
        return {
            'order_lines': order_lines,
            'orders': orders}

    def _process_contribution_commissions(self, contribution_type, rate,
                                          orders, order_lines, user,
                                          from_date, to_date, valid_period,
                                          period_type, today, plan, period,
                                          target_rate,
                                          commission_reports, source_orders):
        """Function which filter and pass data to create contribution commission reports"""

        if contribution_type == 'sale':
            user_order_lines = order_lines.filtered(
                lambda
                    o: from_date <= o.order_id.order_date <= to_date and o.order_id.user_id == user
            )
            user_orders = user_order_lines.mapped('order_id')
            for order in user_orders:
                source_orderlines = []
                lines = user_order_lines.filtered(lambda l: l.order_id == order)
                for line in lines:
                    source_orderlines.append(line.id)
                total_amount = sum(lines.mapped('price_subtotal_latest'))
                commission_amount = total_amount * rate
                valid_period = self._is_valid_commission_period(
                    period_type, to_date, today)
                if commission_amount >= 0 and valid_period:
                    self.prepare_commission_reports(plan, user, period,
                                                    total_amount,
                                                    target_rate,
                                                    commission_amount,
                                                    order,
                                                    commission_reports,
                                                    source_orders,
                                                    source_orderlines)
