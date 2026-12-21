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
"""Catch me up: a factual briefing on a customer, vendor, lead, project, or a
record/list of any of the other supported business models.

Facts are collected deterministically through the ORM as the current user, so
the briefing only ever shows what that user may read, and every figure carries
the record (or list) it came from. This model never calls an LLM itself: it is
consumed by the ``catch_me_up`` agent tool (see ``core/tools/catch_me_up.py``),
and the agent's own single chat-turn completion is what turns these facts into
a narrative — never a separate round trip.
"""
import logging
import re
import statistics
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.misc import format_amount, format_date

_logger = logging.getLogger(__name__)

# Rich, multi-source briefings (cross-model aggregation: sales, invoices,
# tickets, tasks, messages, activities) — one hand-written builder each.
RICH_MODELS = ('res.partner', 'crm.lead', 'project.project')
LIST_LIMIT = 5
MESSAGE_DAYS = 60
EXCERPT_CHARS = 400
TICKET_WAIT_DAYS = 3
STALE_STAGE_DAYS = 14
QUIET_DAYS = 14
SALES_DROP_PCT = 20
SALES_DROP_HIGH_PCT = 40
OVERDUE_HIGH_DAYS = 30
TASK_CLOSED_STATES = ('1_done', '1_canceled')
SEVERITY_ORDER = {'high': 0, 'medium': 1}

# Generic, field-whitelisted briefings — one declarative config per model, read
# through a single builder (_generic_record / _generic_list) instead of a
# hand-written one each. Keeps the tool cheap: only these fields are ever read.
GENERIC_SAMPLE_LIMIT = 10
# Top/at-risk partners shown per list (see _generic_top_partners) — enough to
# name the main contributors without turning into a full customer dump.
TOP_PARTNER_LIMIT = 5
# Model-specific list analysis (see _list_helpdesk / _list_leads / _list_sales /
# _list_purchase / _list_journal / _list_inventory) — bounds on how many
# flagged rows each focus bucket surfaces.
FOCUS_LIMIT = 10
ORDER_SCAN_LIMIT = 500
PAYMENT_STUCK_DAYS = 14
JOURNAL_SCAN_LIMIT = 300
JOURNAL_DRAFT_STALE_DAYS = 14
JOURNAL_DUPLICATE_WINDOW_DAYS = 3
GENERIC_CATCH_UP_MODELS = {
    'helpdesk.ticket': {
        'fields': [
            ('team_id', 'Team'), ('customer_id', 'Customer'), ('stage_id', 'Status'),
            ('priority', 'Priority'), ('source', 'Source'), ('date', 'Created'),
            ('company_id', 'Company'), ('user_id', 'Assigned to'),
            ('sla_deadline', 'SLA deadline'), ('sla_failed', 'SLA breached'),
        ],
        'group_by': ['stage_id', 'team_id'],
        'partner_field': 'customer_id',
        'value_field': None,
        'risk_domain': lambda now: ['|', ('sla_failed', '=', True),
                                    '&', ('sla_deadline', '<', now), ('closed_date', '=', False)],
        'risk_reason': "SLA breached, or its SLA deadline has passed while the ticket is still open",
        'order': 'sla_failed desc, date asc',
    },
    'sale.order': {
        'fields': [
            ('partner_id', 'Customer'), ('state', 'Status'), ('amount_total', 'Total'),
            ('date_order', 'Order date'), ('user_id', 'Salesperson'),
            ('team_id', 'Sales team'), ('company_id', 'Company'),
            ('invoice_status', 'Invoice status'),
        ],
        'group_by': ['state', 'team_id'],
        'partner_field': 'partner_id',
        'value_field': 'amount_total',
        'risk_domain': lambda now: [('state', '=', 'sale'), ('invoice_status', '=', 'to invoice')],
        'risk_reason': "Confirmed but not yet invoiced",
        'order': 'date_order desc',
    },
    'purchase.order': {
        'fields': [
            ('partner_id', 'Vendor'), ('state', 'Status'), ('amount_total', 'Total'),
            ('date_order', 'Order deadline'), ('date_planned', 'Expected arrival'),
            ('user_id', 'Buyer'), ('company_id', 'Company'),
            ('invoice_status', 'Invoice status'),
        ],
        'group_by': ['state'],
        'partner_field': 'partner_id',
        'value_field': 'amount_total',
        'risk_domain': lambda now: [('state', '=', 'purchase'), ('date_planned', '<', now)],
        'risk_reason': "Confirmed but the expected arrival date has already passed",
        'order': 'date_planned asc',
    },
    'account.move': {
        # List analysis is fully custom (_list_journal: overall summary +
        # anomalies) — only the record-mode field whitelist is used here.
        'fields': [
            ('move_type', 'Type'), ('partner_id', 'Partner'), ('state', 'Status'),
            ('amount_total', 'Total'), ('invoice_date', 'Invoice date'),
            ('invoice_date_due', 'Due date'), ('payment_state', 'Payment status'),
            ('journal_id', 'Journal'), ('company_id', 'Company'),
        ],
    },
    'stock.move': {
        'fields': [
            ('product_id', 'Product'), ('product_uom_qty', 'Quantity'), ('state', 'Status'),
            ('picking_id', 'Transfer'), ('location_id', 'From'), ('location_dest_id', 'To'),
            ('date', 'Scheduled date'), ('company_id', 'Company'),
        ],
        'group_by': ['state'],
        'partner_field': None,
        'value_field': None,
        'risk_domain': lambda now: [('state', 'not in', ('done', 'cancel')), ('date', '<', now)],
        'risk_reason': "Not yet done or cancelled, and its scheduled date has already passed",
        'order': 'date asc',
    },
}


class CylloAiBriefing(models.AbstractModel):
    _name = 'cyllo.ai.briefing'
    _description = 'Cyllo AI Catch Me Up Briefing'

    @api.model
    def get_catch_me_up(self, res_model, res_id=None, domain=None):
        """Facts for the ``catch_me_up`` tool: one record (``res_id``) or a
        filtered list/queue (``domain``) — never both at once for a model.

        Returns facts only (kpis/risks/sections, or a field snapshot, or list
        counts + a bounded sample) — no narrative. The agent's own chat-turn
        completion is what writes the summary and suggestions from this.
        """
        if not self.env.user.has_group('cyllo_ai.group_cyllo_ai_user'):
            raise AccessError(_("Catch me up is only available to Cyllo AI users."))
        if res_model not in self.env:
            raise UserError(_("Catch me up is not available for this record."))

        if res_model in RICH_MODELS:
            if res_id:
                record = self.env[res_model].browse(int(res_id)).exists()
                if not record:
                    raise UserError(_("This record no longer exists."))
                record.check_access('read')

                brief = {'kpis': [], 'risks': [], 'sections': []}
                today = fields.Date.context_today(self)
                builders = {
                    'res.partner': self._build_partner,
                    'crm.lead': self._build_lead,
                    'project.project': self._build_project,
                }
                brief.update(builders[res_model](record, today, brief))
                brief['risks'].sort(key=lambda r: SEVERITY_ORDER.get(r['severity'], 9))
                brief.pop('role', None)
                brief['mode'] = 'record'
                brief['generated_at'] = fields.Datetime.to_string(fields.Datetime.now())
                return brief
            if res_model == 'crm.lead':
                self.env[res_model].check_access('read')
                return self._list_leads(domain or [])
            raise UserError(_("Catch me up needs a specific record for %s.", res_model))

        config = GENERIC_CATCH_UP_MODELS.get(res_model)
        if not config:
            raise UserError(_("Catch me up is not available for this record."))
        if res_id:
            return self._generic_record(res_model, int(res_id), config)
        builder = {
            'helpdesk.ticket': self._list_helpdesk,
            'sale.order': self._list_sales,
            'purchase.order': self._list_purchase,
            'account.move': self._list_journal,
            'stock.move': self._list_inventory,
        }.get(res_model)
        if builder:
            return builder(domain or [], config)
        return self._generic_list(res_model, domain or [], config)

    # -- generic (field-whitelisted) builders ----------------------------------

    def _generic_record(self, res_model, res_id, config):
        """Compact, whitelisted field snapshot of one record."""
        Model = self.env[res_model]
        record = Model.browse(res_id).exists()
        if not record:
            raise UserError(_("This record no longer exists."))
        record.check_access('read')
        field_names = [name for name, _label in config['fields']]
        data = record.read(field_names)[0]
        facts = {}
        for name, label in config['fields']:
            value = self._format_generic_value(Model, name, data.get(name))
            if value is not None:
                facts[label] = value
        return {
            'mode': 'record',
            'res_model': res_model,
            'res_id': res_id,
            'title': record.display_name,
            'fields': facts,
        }

    def _generic_list(self, res_model, domain, config):
        """Fallback list briefing for a generic model with no dedicated list
        builder (see ``_list_overview``) — kept so a future entry added to
        ``GENERIC_CATCH_UP_MODELS`` without one still works."""
        Model = self.env[res_model]
        Model.check_access('read')
        brief = self._list_overview(Model, domain, config)
        brief.update({'mode': 'list', 'res_model': res_model})
        return brief

    def _list_overview(self, Model, domain, config):
        """Shared core of every list briefing: counts, a group-by breakdown, a
        small at-risk-flagged sample and the main contributing partners —
        never a full dump of every matching record. Each model's dedicated
        list builder (_list_helpdesk, _list_sales, ...) layers its own
        specific sections on top of this."""
        total = Model.search_count(domain)
        groups = {}
        for gfield in config.get('group_by', []):
            groups[gfield] = [
                {'group': self._group_label(Model, gfield, value), 'count': count}
                for value, count in Model._read_group(domain, groupby=[gfield], aggregates=['__count'])
            ]
        at_risk = 0
        risk_ids = set()
        risk_domain_fn = config.get('risk_domain')
        full_risk_domain = None
        if risk_domain_fn:
            full_risk_domain = Domain.AND([domain, risk_domain_fn(fields.Datetime.now())])
            at_risk = Model.search_count(full_risk_domain)
        field_names = [name for name, _label in config['fields']]
        sample_recs = Model.search(domain, order=config.get('order', 'id desc'),
                                    limit=GENERIC_SAMPLE_LIMIT)
        if full_risk_domain and sample_recs:
            risk_ids = set(Model.search(Domain.AND(
                [[('id', 'in', sample_recs.ids)], full_risk_domain])).ids)
        sample = []
        for data in sample_recs.read(['display_name'] + field_names):
            row = {'name': data['display_name']}
            if full_risk_domain:
                row['at_risk'] = data['id'] in risk_ids
            for name, label in config['fields']:
                value = self._format_generic_value(Model, name, data.get(name))
                if value is not None:
                    row[label] = value
            sample.append(row)
        brief = {'total': total, 'at_risk': at_risk, 'groups': groups, 'sample': sample}
        if full_risk_domain and config.get('risk_reason'):
            brief['at_risk_reason'] = config['risk_reason']
        top_contributors = self._generic_top_partners(Model, domain, config, full_risk_domain)
        if top_contributors:
            brief['top_contributors'] = top_contributors
        return brief

    def _generic_top_partners(self, Model, domain, config, full_risk_domain):
        """The partners (customers/vendors) that matter most in this list: the
        top contributors by value (or by count, where there is no monetary
        field) and, separately, the ones with the most at-risk records — the
        "who contributes most / who needs attention" view a plain record count
        in the list view can't show. ``None`` for models with no partner field
        (e.g. stock.move)."""
        partner_field = config.get('partner_field')
        if not partner_field or partner_field not in Model._fields:
            return None
        value_field = config.get('value_field')
        aggregates = ['__count'] + ([f'{value_field}:sum'] if value_field else [])
        order = f'{value_field}:sum desc' if value_field else '__count desc'
        top = []
        for row in Model._read_group(domain, groupby=[partner_field], aggregates=aggregates,
                                      order=order, limit=TOP_PARTNER_LIMIT):
            partner, count = row[0], row[1]
            if not partner or not count:
                continue
            entry = {'partner': partner.display_name, 'count': count}
            if value_field:
                entry['total'] = self._money(row[2])
            top.append(entry)

        focus = []
        if full_risk_domain:
            for partner, count in Model._read_group(
                    full_risk_domain, groupby=[partner_field], aggregates=['__count'],
                    order='__count desc', limit=TOP_PARTNER_LIMIT):
                if partner and count:
                    focus.append({'partner': partner.display_name, 'at_risk_count': count})

        out = {}
        if top:
            out['top_by_value' if value_field else 'top_by_count'] = top
        if focus:
            out['needs_attention'] = focus
        return out or None

    # -- model-specific list builders -------------------------------------------

    def _list_helpdesk(self, domain, config):
        """Ticket overview plus the open tickets actually worth concentrating
        on now, each with why and a concrete next step."""
        Model = self.env['helpdesk.ticket']
        Model.check_access('read')
        brief = self._list_overview(Model, domain, config)
        brief.update({'mode': 'list', 'res_model': 'helpdesk.ticket',
                      'focus_tickets': self._helpdesk_focus_tickets(Model, domain)})
        return brief

    def _helpdesk_focus_tickets(self, Ticket, domain):
        """Open tickets that need attention: SLA breached or about to be,
        waiting too long, or high priority — with the reason and next step."""
        today = fields.Date.context_today(self)
        now = fields.Datetime.now()
        is_closed_field = 'is_closed' in self.env['helpdesk.stage']._fields
        open_domain = Domain.AND([domain, [('stage_id.is_closed', '=', False)]]) \
            if is_closed_field else domain
        tickets = Ticket.search(open_domain, order='sla_failed desc, date asc',
                                limit=FOCUS_LIMIT * 3)
        focus = []
        for ticket in tickets:
            waited = self._days_since(ticket.date or ticket.create_date, today) or 0
            missed_sla = bool(ticket.sla_failed) or bool(
                ticket.sla_deadline and ticket.sla_deadline < now)
            reasons = []
            if ticket.sla_failed:
                reasons.append(_("SLA already breached"))
            elif ticket.sla_deadline and ticket.sla_deadline < now:
                reasons.append(_("past its SLA deadline"))
            if waited >= TICKET_WAIT_DAYS:
                reasons.append(_("waiting %s days", waited))
            if ticket.priority in ('2', '3'):
                reasons.append(_("high priority"))
            if not reasons:
                continue
            if missed_sla:
                next_step = _("Resolve it or give the customer a firm update today.")
            elif waited >= TICKET_WAIT_DAYS:
                next_step = _("Follow up now — it has been waiting too long.")
            else:
                next_step = _("Prioritise it before its SLA deadline.")
            focus.append({
                'ticket': self._ticket_label(ticket),
                'customer': ticket.customer_id.display_name if ticket.customer_id else None,
                'team': ticket.team_id.name if ticket.team_id else None,
                'assigned_to': ticket.user_id.name if ticket.user_id else _("Unassigned"),
                'waiting_days': waited,
                'reason': ", ".join(reasons),
                'next_step': next_step,
                'link': {'res_model': 'helpdesk.ticket', 'res_id': ticket.id},
            })
            if len(focus) >= FOCUS_LIMIT:
                break
        return focus

    def _list_leads(self, domain):
        """Lead/opportunity list briefing: what's due today, who is most
        likely to convert, who needs an activity, and who has gone quiet."""
        Lead = self.env['crm.lead']
        today = fields.Date.context_today(self)
        total = Lead.search_count(domain)
        open_domain = Domain.AND([domain, [('probability', '<', 100), ('active', '=', True)]])
        open_total = Lead.search_count(open_domain)
        leads = Lead.search(open_domain, order='expected_revenue desc', limit=FOCUS_LIMIT * 5)
        lead_ids = leads.ids

        activities = self.env['mail.activity'].search(
            [('res_model', '=', 'crm.lead'), ('res_id', 'in', lead_ids)]) if lead_ids \
            else self.env['mail.activity']
        activities_by_lead = {}
        for act in activities:
            activities_by_lead.setdefault(act.res_id, []).append(act)

        due_today, deadline_today = [], []
        for act in activities:
            if act.date_deadline == today and len(due_today) < FOCUS_LIMIT:
                lead = Lead.browse(act.res_id)
                due_today.append({
                    'lead': lead.name,
                    'activity': act.summary or act.activity_type_id.name or _("Activity"),
                    'assigned_to': act.user_id.name,
                    'link': {'res_model': 'crm.lead', 'res_id': lead.id},
                })
        for lead in leads:
            if lead.date_deadline == today and len(deadline_today) < FOCUS_LIMIT:
                deadline_today.append({
                    'lead': lead.name,
                    'customer': lead.partner_id.display_name if lead.partner_id
                    else (lead.partner_name or lead.contact_name),
                    'expected_revenue': self._money(lead.expected_revenue, lead.company_currency),
                    'link': {'res_model': 'crm.lead', 'res_id': lead.id},
                })

        best_chance = [{
            'lead': lead.name,
            'probability': round(lead.probability),
            'expected_revenue': self._money(lead.expected_revenue, lead.company_currency),
            'stage': lead.stage_id.name or '',
            'link': {'res_model': 'crm.lead', 'res_id': lead.id},
        } for lead in leads.sorted(key=lambda r: r.probability, reverse=True)[:FOCUS_LIMIT]
            if lead.probability]

        needs_activity = []
        for lead in leads:
            if lead.id not in activities_by_lead and len(needs_activity) < FOCUS_LIMIT:
                needs_activity.append({
                    'lead': lead.name,
                    'stage': lead.stage_id.name or '',
                    'probability': round(lead.probability),
                    'link': {'res_model': 'crm.lead', 'res_id': lead.id},
                })

        messages = self.env['mail.message'].search([
            ('model', '=', 'crm.lead'), ('res_id', 'in', lead_ids),
            ('message_type', 'in', ('email', 'comment')),
        ], order='date desc') if lead_ids else self.env['mail.message']
        last_message_by_lead = {}
        for msg in messages:
            last_message_by_lead.setdefault(msg.res_id, msg.date)

        needs_followup = []
        for lead in leads:
            if len(needs_followup) >= FOCUS_LIMIT:
                break
            stage_days = self._days_since(lead.date_last_stage_update, today)
            last_msg = last_message_by_lead.get(lead.id)
            quiet_days = self._days_since(last_msg, today) if last_msg else None
            stale_stage = stage_days is not None and stage_days > STALE_STAGE_DAYS
            quiet = quiet_days is not None and quiet_days > QUIET_DAYS
            if not (stale_stage or quiet):
                continue
            reason = []
            if quiet:
                reason.append(_("no messages for %s days", quiet_days))
            if stale_stage:
                reason.append(_("in %(stage)s for %(days)s days",
                                stage=lead.stage_id.name or '', days=stage_days))
            needs_followup.append({
                'lead': lead.name,
                'reason': ", ".join(reason),
                'link': {'res_model': 'crm.lead', 'res_id': lead.id},
            })

        return {
            'mode': 'list', 'res_model': 'crm.lead',
            'total': total, 'open_total': open_total,
            'activities_due_today': due_today,
            'deadline_today': deadline_today,
            'best_chance_to_convert': best_chance,
            'needs_activity': needs_activity,
            'needs_followup': needs_followup,
        }

    def _list_sales(self, domain, config):
        """Sales order overview plus the customer invoices that actually need
        action: unpaid, due today, or stuck in payment too long."""
        Model = self.env['sale.order']
        Model.check_access('read')
        brief = self._list_overview(Model, domain, config)
        brief.update({'mode': 'list', 'res_model': 'sale.order'})
        orders = Model.search(domain, order='date_order desc', limit=ORDER_SCAN_LIMIT)
        brief.update(self._order_invoice_breakdown(orders, 'out_invoice'))
        return brief

    def _list_purchase(self, domain, config):
        """Purchase order overview plus the vendor bills that actually need
        action: unpaid, due today, or stuck in payment too long."""
        Model = self.env['purchase.order']
        Model.check_access('read')
        brief = self._list_overview(Model, domain, config)
        brief.update({'mode': 'list', 'res_model': 'purchase.order'})
        orders = Model.search(domain, order='date_order desc', limit=ORDER_SCAN_LIMIT)
        brief.update(self._order_invoice_breakdown(orders, 'in_invoice'))
        return brief

    def _order_invoice_breakdown(self, orders, move_type):
        """Unpaid / due-today / stuck-in-payment invoices or bills behind a
        set of sale or purchase orders — split out because each needs a
        different action, unlike a single "unpaid" count."""
        if not orders or not self._can_read('account.move'):
            return {}
        today = fields.Date.context_today(self)
        moves = orders.invoice_ids.filtered(
            lambda m: m.move_type == move_type and m.state == 'posted')
        unpaid, due_today, stuck = [], [], []
        for move in moves:
            due = move.invoice_date_due or move.invoice_date
            if move.payment_state in ('not_paid', 'partial') and due:
                if due == today:
                    due_today.append(self._invoice_row(move, 0))
                elif due < today:
                    unpaid.append(self._invoice_row(move, self._days_since(due, today)))
            if move.payment_state in ('in_payment', 'partial'):
                since = self._days_since(move.invoice_date, today) or 0
                if since >= PAYMENT_STUCK_DAYS:
                    stuck.append(self._invoice_row(move, since))
        unpaid.sort(key=lambda r: r['days'], reverse=True)
        stuck.sort(key=lambda r: r['days'], reverse=True)
        out = {}
        if unpaid:
            out['unpaid_invoices'] = unpaid[:FOCUS_LIMIT]
        if due_today:
            out['invoices_due_today'] = due_today[:FOCUS_LIMIT]
        if stuck:
            out['invoices_stuck_in_payment'] = stuck[:FOCUS_LIMIT]
        return out

    def _invoice_row(self, move, days):
        """One linked invoice/bill row with how many days it has been in the
        state its bucket (unpaid / due today / stuck in payment) is about."""
        amount = abs(move.amount_residual_signed) if move.amount_residual_signed \
            else move.amount_total
        return {
            'invoice': move.name,
            'partner': move.partner_id.display_name if move.partner_id else '',
            'amount': self._money(amount, move.currency_id),
            'due_date': self._fmt_date(move.invoice_date_due or move.invoice_date),
            'days': days,
            'link': {'res_model': 'account.move', 'res_id': move.id},
        }

    def _list_journal(self, domain, config):
        """Overall summary of the journal entries in view (not a raw count)
        plus anomaly entries: unusually large amounts, stale drafts, and
        likely-duplicate postings."""
        Model = self.env['account.move']
        Model.check_access('read')
        today = fields.Date.context_today(self)
        total = Model.search_count(domain)
        posted_domain = Domain.AND([domain, [('state', '=', 'posted')]])
        draft_domain = Domain.AND([domain, [('state', '=', 'draft')]])
        posted_total = Model.search_count(posted_domain)
        draft_total = Model.search_count(draft_domain)
        by_type = [
            {'group': self._group_label(Model, 'move_type', value), 'count': count}
            for value, count in Model._read_group(domain, groupby=['move_type'], aggregates=['__count'])
        ]
        posted_moves = Model.search(posted_domain, order='invoice_date desc, id desc',
                                    limit=JOURNAL_SCAN_LIMIT)
        amounts = [m.amount_total for m in posted_moves if m.amount_total]

        anomalies = []
        if len(amounts) >= 5:
            mean = statistics.mean(amounts)
            stdev = statistics.pstdev(amounts)
            if stdev:
                threshold = max(mean + 2 * stdev, mean * 1.5)
                for move in posted_moves:
                    if move.amount_total > threshold:
                        anomalies.append({
                            'entry': move.name,
                            'partner': move.partner_id.display_name if move.partner_id else '',
                            'amount': self._money(move.amount_total, move.currency_id),
                            'reason': _("Amount is far above the typical entry (avg %s)",
                                       self._money(mean)),
                            'link': {'res_model': 'account.move', 'res_id': move.id},
                        })

        stale_cutoff = fields.Datetime.now() - timedelta(days=JOURNAL_DRAFT_STALE_DAYS)
        stale_drafts = Model.search(Domain.AND([draft_domain, [('create_date', '<', stale_cutoff)]]),
                                    order='create_date asc', limit=FOCUS_LIMIT)
        for move in stale_drafts:
            days = self._days_since(move.create_date, today) or 0
            anomalies.append({
                'entry': move.name,
                'partner': move.partner_id.display_name if move.partner_id else '',
                'amount': self._money(move.amount_total, move.currency_id),
                'reason': _("Still in draft %s days after creation", days),
                'link': {'res_model': 'account.move', 'res_id': move.id},
            })

        buckets = {}
        for move in posted_moves:
            if move.partner_id and move.amount_total:
                buckets.setdefault((move.partner_id.id, round(move.amount_total, 2)), []).append(move)
        for moves in buckets.values():
            if len(moves) < 2:
                continue
            ordered = sorted(moves, key=lambda m: m.invoice_date or m.date or today)
            for first, second in zip(ordered, ordered[1:]):
                d1, d2 = (first.invoice_date or first.date), (second.invoice_date or second.date)
                if d1 and d2 and abs((d2 - d1).days) <= JOURNAL_DUPLICATE_WINDOW_DAYS:
                    anomalies.append({
                        'entry': f'{first.name} & {second.name}',
                        'partner': first.partner_id.display_name,
                        'amount': self._money(first.amount_total, first.currency_id),
                        'reason': _("Same partner and amount, %s day(s) apart — possible "
                                   "duplicate entry", abs((d2 - d1).days)),
                        'link': {'res_model': 'account.move',
                                'domain': [('id', 'in', [first.id, second.id])]},
                    })
                    break

        return {
            'mode': 'list', 'res_model': 'account.move',
            'total': total, 'posted_total': posted_total, 'draft_total': draft_total,
            'total_value': self._money(sum(amounts)),
            'by_type': by_type,
            'anomalies': anomalies[:FOCUS_LIMIT],
        }

    def _list_inventory(self, domain, config):
        """Movement overview plus what's scheduled today (with its transfer
        type) and what's overdue (with how many days it has been delayed)."""
        Model = self.env['stock.move']
        Model.check_access('read')
        brief = self._list_overview(Model, domain, config)
        today = fields.Date.context_today(self)
        today_start = fields.Datetime.to_datetime(today)
        today_end = today_start + timedelta(days=1)

        today_domain = Domain.AND([domain, [
            ('date', '>=', today_start), ('date', '<', today_end),
            ('state', 'not in', ('done', 'cancel')),
        ]])
        overdue_domain = Domain.AND([domain, [
            ('state', 'not in', ('done', 'cancel')), ('date', '<', today_start),
        ]])
        brief.update({
            'mode': 'list', 'res_model': 'stock.move',
            'scheduled_today': [self._move_row(m) for m in
                                Model.search(today_domain, limit=FOCUS_LIMIT)],
            'delayed': [self._move_row(m, today) for m in
                       Model.search(overdue_domain, order='date asc', limit=FOCUS_LIMIT)],
        })
        return brief

    @staticmethod
    def _move_row(move, today=None):
        """One linked stock move row; ``today`` adds how many days it is
        delayed (overdue-list rows only)."""
        row = {
            'product': move.product_id.display_name,
            'quantity': move.product_uom_qty,
            'transfer': move.picking_id.name if move.picking_id else None,
            'type': move.picking_id.picking_type_id.name
            if move.picking_id and move.picking_id.picking_type_id else None,
            'from': move.location_id.display_name,
            'to': move.location_dest_id.display_name,
            'link': {'res_model': 'stock.move', 'res_id': move.id},
        }
        if today is not None and move.date:
            row['delay_days'] = (today - move.date.date()).days
        return row

    @staticmethod
    def _group_label(model, field_name, value):
        """Human label of a ``read_group`` group value."""
        field = model._fields[field_name]
        if field.type == 'many2one':
            return value.display_name if value else _('None')
        if field.type == 'selection':
            selection = dict(field._description_selection(model.env))
            return selection.get(value, value) if value not in (None, False) else _('None')
        return value if value not in (None, False) else _('None')

    def _format_generic_value(self, model, field_name, value):
        """A ``read()`` value formatted for the briefing; ``None`` if empty."""
        if value in (None, False):
            return None
        field = model._fields[field_name]
        if field.type == 'many2one':
            return value[1] if isinstance(value, (list, tuple)) else value
        if field.type == 'selection':
            selection = dict(field._description_selection(self.env))
            return selection.get(value, value)
        if field.type == 'monetary':
            return self._money(value)
        if field.type in ('date', 'datetime'):
            return self._fmt_date(value)
        return value

    # -- record builders ------------------------------------------------------

    def _build_partner(self, record, today, brief):
        """Customer / vendor briefing on the commercial entity of ``record``."""
        partner = record.commercial_partner_id
        roles = []
        if self._safe(self._add_sales, partner, today, brief):
            roles.append(_("Customer"))
        if self._safe(self._add_purchases, partner, today, brief):
            roles.append(_("Vendor"))
        self._safe(self._add_invoices, partner, today, brief, 'out')
        self._safe(self._add_invoices, partner, today, brief, 'in')
        tickets = self._safe(self._add_tickets, partner, today, brief) or []
        leads = self._safe(self._add_opportunities, partner, brief) or []
        family = self._family(partner)
        self._safe(self._add_messages, brief, today,
                   [('author_id', 'in', family.ids)], _("Recent messages from them"))
        targets = [('res.partner', family.ids), ('crm.lead', leads),
                   ('helpdesk.ticket', tickets)]
        self._safe(self._add_activities, targets, today, brief)
        if not roles:
            roles.append(_("Contact"))
        return {'title': partner.display_name, 'subtitle': " & ".join(roles),
                'role': 'sales or purchase manager'}

    def _build_lead(self, lead, today, brief):
        """Lead / opportunity briefing, plus the partner's money and tickets."""
        currency = lead.company_currency or self.env.company.currency_id
        stage_days = self._days_since(lead.date_last_stage_update, today)
        brief['kpis'].append(self._kpi(
            'expected', _("Expected revenue"), self._money(lead.expected_revenue, currency),
            _("%(prob)s %% probability · %(stage)s",
              prob=round(lead.probability or 0), stage=lead.stage_id.name or _("No stage")),
            'muted', 'crm.lead', res_id=lead.id))
        if stage_days is not None:
            brief['kpis'].append(self._kpi(
                'stage_days', _("In this stage"), _("%s days", stage_days),
                _("Since %s", self._fmt_date(lead.date_last_stage_update)),
                'warning' if stage_days > STALE_STAGE_DAYS else 'muted',
                'crm.lead', res_id=lead.id))
        if lead.date_deadline and lead.date_deadline < today and lead.probability < 100:
            late = (today - lead.date_deadline).days
            self._risk(brief, 'high', _(
                "The expected closing date (%(date)s) passed %(days)s days ago.",
                date=self._fmt_date(lead.date_deadline), days=late),
                _("Agree a new closing date with the customer and update the opportunity."),
                'crm.lead', res_id=lead.id)
        if stage_days is not None and stage_days > STALE_STAGE_DAYS and lead.probability < 100:
            self._risk(brief, 'medium', _(
                "It has been in %(stage)s for %(days)s days without moving.",
                stage=lead.stage_id.name or _("the same stage"), days=stage_days),
                _("Find out what is blocking the decision and agree the next step."),
                'crm.lead', res_id=lead.id)

        last_message = self._safe(self._add_messages, brief, today,
                                  [('model', '=', 'crm.lead'), ('res_id', '=', lead.id)],
                                  _("Conversation on this lead"))
        if last_message:
            quiet = (today - last_message).days
            if quiet > QUIET_DAYS and lead.probability < 100:
                self._risk(brief, 'medium', _(
                    "No messages have been exchanged for %s days.", quiet),
                    _("Reach out today so the opportunity does not go cold."),
                    'crm.lead', res_id=lead.id)
        pending = self._safe(self._add_activities, [('crm.lead', [lead.id])], today, brief)
        if pending == 0 and lead.probability < 100 and lead.active:
            self._risk(brief, 'medium', _("Nothing is scheduled as the next step."),
                       _("Schedule the next activity before the call ends."),
                       'crm.lead', res_id=lead.id)

        partner = lead.partner_id.commercial_partner_id
        if partner:
            self._safe(self._add_sales, partner, today, brief)
            self._safe(self._add_invoices, partner, today, brief, 'out')
            self._safe(self._add_tickets, partner, today, brief)
        kind = _("Opportunity") if lead.type == 'opportunity' else _("Lead")
        subtitle = " · ".join(filter(None, [kind, partner.display_name if partner else
                                            lead.contact_name or lead.partner_name]))
        return {'title': lead.name, 'subtitle': subtitle, 'role': 'salesperson'}

    def _build_project(self, project, today, brief):
        """Project briefing: deadlines, late tasks, budget, status and client."""
        Task = self.env['project.task']
        task_ids = []
        if Task.has_access('read'):
            task_ids = self._safe(self._add_tasks, project, today, brief) or []

        if 'last_update_status' in project._fields and \
                project.last_update_status in ('at_risk', 'off_track'):
            label = dict(project._fields['last_update_status']._description_selection(
                self.env)).get(project.last_update_status)
            self._risk(brief, 'high' if project.last_update_status == 'off_track' else 'medium',
                       _("The last project update marked it %s.", label),
                       _("Review the last update with the project manager and agree recovery steps."),
                       'project.project', res_id=project.id)
        if project.date:
            days_left = (project.date - today).days
            brief['kpis'].append(self._kpi(
                'deadline', _("Deadline"), self._fmt_date(project.date),
                _("%s days left", days_left) if days_left >= 0
                else _("%s days late", -days_left),
                'danger' if days_left < 0 else 'warning' if days_left <= 7 else 'muted',
                'project.project', res_id=project.id))
        if {'allocated_hours', 'effective_hours'} <= set(project._fields) and project.allocated_hours:
            used = project.effective_hours / project.allocated_hours * 100
            brief['kpis'].append(self._kpi(
                'hours', _("Hours used"), "%d %%" % round(used),
                _("%(spent)s h of %(budget)s h",
                  spent=round(project.effective_hours, 1), budget=round(project.allocated_hours, 1)),
                'danger' if used > 100 else 'warning' if used > 85 else 'muted',
                'project.project', res_id=project.id))
            if used > 100:
                self._risk(brief, 'medium', _(
                    "Hours spent are over budget: %(spent)s h of %(budget)s h.",
                    spent=round(project.effective_hours, 1), budget=round(project.allocated_hours, 1)),
                    _("Discuss the extra effort with the client before more hours are logged."),
                    'project.project', res_id=project.id)

        message_domain = Domain.OR([
            [('model', '=', 'project.project'), ('res_id', '=', project.id)],
            [('model', '=', 'project.task'), ('res_id', 'in', task_ids)],
        ])
        self._safe(self._add_messages, brief, today, message_domain, _("Recent conversation"))
        self._safe(self._add_activities,
                   [('project.project', [project.id]), ('project.task', task_ids)], today, brief)

        partner = project.partner_id.commercial_partner_id
        if partner:
            self._safe(self._add_invoices, partner, today, brief, 'out')
            self._safe(self._add_tickets, partner, today, brief)
        subtitle = " · ".join(filter(None, [_("Project"), partner.display_name if partner else '',
                                            project.user_id.name]))
        return {'title': project.name, 'subtitle': subtitle, 'role': 'project manager'}

    # -- fact blocks ----------------------------------------------------------

    def _add_sales(self, partner, today, brief):
        """Quarter-to-date sales against the same point of last quarter."""
        if not self._can_read('sale.order'):
            return False
        q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        prev_start = q_start - relativedelta(months=3)
        prev_same = prev_start + timedelta(days=(today - q_start).days)
        orders = self.env['sale.order'].search([
            ('partner_id', 'child_of', partner.id), ('state', '=', 'sale'),
            ('date_order', '>=', fields.Datetime.to_datetime(prev_start)),
        ], order='date_order desc')
        this_q = last_same = last_total = 0.0
        for order in orders:
            day = order.date_order.date()
            amount = self._to_company(order.amount_untaxed, order.currency_id,
                                      order.company_id, day)
            if day >= q_start:
                this_q += amount
            else:
                last_total += amount
                if day <= prev_same:
                    last_same += amount
        if not orders and not partner.customer_rank:
            return False

        hint = _("Last quarter in total: %s", self._money(last_total))
        tone = 'muted'
        if last_same:
            change = (this_q - last_same) / last_same * 100
            hint = _("%(sign)s%(pct)s %% vs %(prev)s at this point last quarter",
                     sign='+' if change >= 0 else '−', pct=abs(round(change)),
                     prev=self._money(last_same))
            if change <= -SALES_DROP_PCT:
                tone = 'danger'
                self._risk(brief, 'high' if change <= -SALES_DROP_HIGH_PCT else 'medium', _(
                    "Orders are down %(pct)s %% this quarter (%(now)s vs %(prev)s at the same "
                    "point last quarter).", pct=abs(round(change)), now=self._money(this_q),
                    prev=self._money(last_same)),
                    _("Ask what has changed in their demand and offer something to win the volume back."),
                    'sale.order', domain=[('partner_id', 'child_of', partner.id), ('state', '=', 'sale')],
                    name=_("Sales orders"))
            elif change >= SALES_DROP_PCT:
                tone = 'success'
        brief['kpis'].append(self._kpi(
            'sales', _("Sales this quarter"), self._money(this_q), hint, tone, 'sale.order',
            domain=[('partner_id', 'child_of', partner.id), ('state', '=', 'sale')],
            name=_("Sales orders")))
        if orders:
            brief['sections'].append(self._section('orders', _("Recent orders"), [
                self._row(o.name, self._fmt_date(o.date_order),
                          self._money(o.amount_total, o.currency_id), 'muted', 'sale.order', o.id)
                for o in orders[:3]]))
        return True

    def _add_purchases(self, partner, today, brief):
        """Purchases from a vendor this quarter and open purchase orders."""
        if 'purchase.order' not in self.env or not self._can_read('purchase.order'):
            return False
        q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        orders = self.env['purchase.order'].search([
            ('partner_id', 'child_of', partner.id), ('state', 'in', ('purchase', 'done')),
            ('date_approve', '>=', fields.Datetime.to_datetime(q_start)),
        ])
        if not orders and not partner.supplier_rank:
            return False
        total = sum(self._to_company(o.amount_untaxed, o.currency_id, o.company_id,
                                     (o.date_approve or o.date_order).date()) for o in orders)
        late = self.env['purchase.order'].search([
            ('partner_id', 'child_of', partner.id), ('state', '=', 'purchase'),
            ('receipt_status', 'in', ('pending', 'partial')),
            ('date_planned', '<', fields.Datetime.to_datetime(today)),
        ], order='date_planned asc') if 'receipt_status' in self.env['purchase.order']._fields \
            else self.env['purchase.order']
        brief['kpis'].append(self._kpi(
            'purchases', _("Purchased this quarter"), self._money(total),
            _("%s orders", len(orders)), 'muted', 'purchase.order',
            domain=[('partner_id', 'child_of', partner.id), ('state', 'in', ('purchase', 'done'))],
            name=_("Purchase orders")))
        if late:
            oldest = (today - late[0].date_planned.date()).days
            self._risk(brief, 'medium', _(
                "%(count)s purchase orders are late for delivery, the oldest by %(days)s days.",
                count=len(late), days=oldest),
                _("Ask for a firm delivery date on the late purchase orders."),
                'purchase.order', domain=[('id', 'in', late.ids)], name=_("Late purchase orders"))
            brief['sections'].append(self._section('late_po', _("Late deliveries"), [
                self._row(o.name, _("Expected %(date)s · %(days)s days late",
                                    date=self._fmt_date(o.date_planned),
                                    days=(today - o.date_planned.date()).days),
                          self._money(o.amount_total, o.currency_id), 'danger',
                          'purchase.order', o.id)
                for o in late[:LIST_LIMIT]]))
        return True

    def _add_invoices(self, partner, today, brief, direction):
        """Unpaid customer invoices (``out``) or vendor bills (``in``)."""
        if not self._can_read('account.move'):
            return
        move_type = 'out_invoice' if direction == 'out' else 'in_invoice'
        domain = [('commercial_partner_id', '=', partner.id), ('state', '=', 'posted'),
                  ('move_type', '=', move_type), ('payment_state', 'in', ('not_paid', 'partial'))]
        moves = self.env['account.move'].search(domain, order='invoice_date_due asc, id asc')
        if not moves:
            return
        overdue = moves.filtered(lambda m: (m.invoice_date_due or m.invoice_date or today) < today)
        unpaid_total = sum(abs(m.amount_residual_signed) for m in moves)
        overdue_total = sum(abs(m.amount_residual_signed) for m in overdue)
        oldest = (today - (overdue[0].invoice_date_due or overdue[0].invoice_date)).days \
            if overdue else 0
        is_out = direction == 'out'
        list_name = _("Unpaid invoices") if is_out else _("Unpaid bills")
        brief['kpis'].append(self._kpi(
            'receivable' if is_out else 'payable',
            _("They owe us") if is_out else _("We owe them"), self._money(unpaid_total),
            _("%(count)s overdue (%(amount)s), oldest %(days)s days",
              count=len(overdue), amount=self._money(overdue_total), days=oldest)
            if overdue else _("%s unpaid, none overdue", len(moves)),
            ('danger' if is_out else 'warning') if overdue else 'muted',
            'account.move', domain=domain, name=list_name))
        if overdue:
            if is_out:
                self._risk(brief, 'high' if oldest > OVERDUE_HIGH_DAYS else 'medium', _(
                    "%(count)s invoices are overdue, total %(amount)s, the oldest %(days)s days.",
                    count=len(overdue), amount=self._money(overdue_total), days=oldest),
                    _("Ask for a payment date on the overdue invoices."),
                    'account.move', domain=[('id', 'in', overdue.ids)], name=_("Overdue invoices"))
            else:
                self._risk(brief, 'medium', _(
                    "We have %(count)s overdue bills to them, total %(amount)s, the oldest "
                    "%(days)s days.", count=len(overdue), amount=self._money(overdue_total),
                    days=oldest),
                    _("Check the overdue bills with accounts before the call."),
                    'account.move', domain=[('id', 'in', overdue.ids)], name=_("Overdue bills"))
        rows = []
        for move in moves[:LIST_LIMIT]:
            due = move.invoice_date_due or move.invoice_date
            late = (today - due).days if due else 0
            rows.append(self._row(
                move.name,
                _("Due %(date)s · %(days)s days overdue", date=self._fmt_date(due), days=late)
                if late > 0 else _("Due %s", self._fmt_date(due)),
                self._money(abs(move.amount_residual_signed)),
                'danger' if late > 0 else 'muted', 'account.move', move.id))
        brief['sections'].append(self._section(
            'invoices_' + direction, list_name, rows,
            self._list_action('account.move', domain, list_name) if len(moves) > LIST_LIMIT else None))

    def _add_tickets(self, partner, today, brief):
        """Open helpdesk tickets of the partner; returns their ids."""
        if 'helpdesk.ticket' not in self.env or not self._can_read('helpdesk.ticket'):
            return []
        Ticket = self.env['helpdesk.ticket']
        domain = [('customer_id', 'child_of', partner.id)]
        if 'is_closed' in self.env['helpdesk.stage']._fields:
            domain.append(('stage_id.is_closed', '=', False))
        tickets = Ticket.search(domain, order='date asc, id asc')
        if not tickets:
            return []
        rows = []
        worst = None
        for ticket in tickets:
            waited = self._days_since(ticket.date or ticket.create_date, today) or 0
            urgent = waited >= TICKET_WAIT_DAYS or ticket.sla_failed or ticket.priority in ('2', '3')
            if urgent and (worst is None or waited > worst[1]):
                worst = (ticket, waited)
            if len(rows) < LIST_LIMIT:
                rows.append(self._row(
                    self._ticket_label(ticket),
                    _("Waiting %(days)s days · %(stage)s · %(user)s", days=waited,
                      stage=ticket.stage_id.name or '', user=ticket.user_id.name or _("Unassigned")),
                    '', 'danger' if urgent else 'muted', 'helpdesk.ticket', ticket.id,
                    excerpt=self._excerpt(ticket.description)))
        oldest_wait = self._days_since(tickets[0].date or tickets[0].create_date, today) or 0
        brief['kpis'].append(self._kpi(
            'tickets', _("Open tickets"), str(len(tickets)),
            _("Oldest waiting %s days", oldest_wait),
            'danger' if worst else 'muted', 'helpdesk.ticket', domain=domain, name=_("Open tickets")))
        if worst:
            ticket, waited = worst
            self._risk(brief, 'high', _(
                "%(ticket)s has been waiting %(days)s days%(sla)s.",
                ticket=self._ticket_label(ticket), days=waited,
                sla=_(" and has missed its SLA") if ticket.sla_failed else ''),
                _("Resolve or give a firm update on %s first.", self._ticket_label(ticket)),
                'helpdesk.ticket', res_id=ticket.id)
        brief['sections'].append(self._section('tickets', _("Open tickets"), rows))
        return tickets.ids

    def _add_opportunities(self, partner, brief):
        """Open opportunities of the partner; returns their ids."""
        if 'crm.lead' not in self.env or not self._can_read('crm.lead'):
            return []
        domain = [('partner_id', 'child_of', partner.id), ('type', '=', 'opportunity'),
                  ('probability', '<', 100)]
        leads = self.env['crm.lead'].search(domain, order='expected_revenue desc')
        if not leads:
            return []
        brief['kpis'].append(self._kpi(
            'pipeline', _("Open pipeline"), self._money(sum(leads.mapped('expected_revenue'))),
            _("%s opportunities", len(leads)), 'muted', 'crm.lead', domain=domain,
            name=_("Opportunities")))
        brief['sections'].append(self._section('pipeline', _("Open opportunities"), [
            self._row(lead.name, _("%(stage)s · %(prob)s %%", stage=lead.stage_id.name or '',
                                   prob=round(lead.probability)),
                      self._money(lead.expected_revenue, lead.company_currency),
                      'muted', 'crm.lead', lead.id)
            for lead in leads[:LIST_LIMIT]]))
        return leads.ids

    def _add_tasks(self, project, today, brief):
        """Open tasks of the project with the late ones first; returns task ids."""
        Task = self.env['project.task']
        domain = [('project_id', '=', project.id)]
        if 'state' in Task._fields:
            domain.append(('state', 'not in', TASK_CLOSED_STATES))
        tasks = Task.search(domain, order='date_deadline asc, priority desc, id asc')
        if not tasks:
            return []
        now = fields.Datetime.now()
        late = tasks.filtered(lambda t: t.date_deadline and t.date_deadline < now)
        waiting = tasks.filtered(lambda t: getattr(t, 'state', '') == '04_waiting_normal')
        hint = _("%(late)s late, %(waiting)s waiting", late=len(late), waiting=len(waiting))
        brief['kpis'].append(self._kpi(
            'tasks', _("Open tasks"), str(len(tasks)), hint,
            'danger' if late else 'muted', 'project.task', domain=domain, name=_("Open tasks")))
        if late:
            oldest = (today - late[0].date_deadline.date()).days
            self._risk(brief, 'high' if oldest > 7 or len(late) > 3 else 'medium', _(
                "%(count)s tasks are past their deadline, the oldest by %(days)s days (%(task)s).",
                count=len(late), days=oldest, task=late[0].name),
                _("Go through the late tasks with their owners and reset realistic dates."),
                'project.task', domain=[('id', 'in', late.ids)], name=_("Late tasks"))
        if project.date and project.date < today:
            self._risk(brief, 'high', _(
                "The project end date (%(date)s) has passed with %(count)s tasks still open.",
                date=self._fmt_date(project.date), count=len(tasks)),
                _("Agree a new end date with the client and update the plan."),
                'project.project', res_id=project.id)
        rows = []
        for task in (late | tasks)[:LIST_LIMIT]:
            if task.date_deadline:
                days = (today - task.date_deadline.date()).days
                detail = _("Due %(date)s · %(days)s days late", date=self._fmt_date(task.date_deadline),
                           days=days) if days > 0 else _("Due %s", self._fmt_date(task.date_deadline))
            else:
                detail = _("No deadline")
            owners = ", ".join(task.user_ids.mapped('name')) if 'user_ids' in task._fields else ''
            rows.append(self._row(task.name, " · ".join(filter(None, [detail, owners])), '',
                                  'danger' if task in late else 'muted', 'project.task', task.id))
        brief['sections'].append(self._section(
            'tasks', _("Tasks needing attention"), rows,
            self._list_action('project.task', domain, _("Open tasks")) if len(tasks) > LIST_LIMIT else None))
        return tasks.ids

    def _add_messages(self, brief, today, domain, title):
        """Latest e-mails and chatter messages; returns the newest message date."""
        since = fields.Datetime.now() - timedelta(days=MESSAGE_DAYS)
        messages = self.env['mail.message'].search(Domain.AND([domain, [
            ('message_type', 'in', ('email', 'comment')),
            ('date', '>=', since),
        ]]), order='date desc', limit=LIST_LIMIT)
        messages = messages.filtered(lambda m: m.model and m.res_id)
        if not messages:
            return None
        brief['sections'].append(self._section('messages', title, [
            self._row(msg.subject or msg.record_name or _("Message"),
                      _("%(date)s · %(author)s", date=self._fmt_date(msg.date),
                        author=msg.author_id.name or msg.email_from or ''),
                      '', 'muted', msg.model, msg.res_id, excerpt=self._excerpt(msg.body))
            for msg in messages]))
        return fields.Datetime.context_timestamp(self, messages[0].date).date()

    def _add_activities(self, targets, today, brief):
        """Pending activities on the given ``[(model, ids)]``; returns their count."""
        clauses = [[('res_model', '=', model), ('res_id', 'in', ids)]
                   for model, ids in targets if ids]
        if not clauses:
            return 0
        activities = self.env['mail.activity'].search(Domain.OR(clauses),
                                                      order='date_deadline asc')
        if not activities:
            return 0
        overdue = activities.filtered(lambda a: a.date_deadline < today)
        brief['kpis'].append(self._kpi(
            'activities', _("Pending activities"), str(len(activities)),
            _("%s overdue", len(overdue)) if overdue else _("Next on %s",
                                                            self._fmt_date(activities[0].date_deadline)),
            'warning' if overdue else 'muted', 'mail.activity',
            domain=[('id', 'in', activities.ids)], name=_("Pending activities")))
        if overdue:
            first = overdue[0]
            self._risk(brief, 'medium', _(
                "%(count)s follow-ups are overdue, the oldest is \"%(name)s\" due %(date)s.",
                count=len(overdue), name=first.summary or first.activity_type_id.name or '',
                date=self._fmt_date(first.date_deadline)),
                _("Complete or reschedule the overdue follow-ups."),
                first.res_model, res_id=first.res_id)
        brief['sections'].append(self._section('activities', _("Pending activities"), [
            self._row(act.summary or act.activity_type_id.name or _("Activity"),
                      " · ".join(filter(None, [_("Due %s", self._fmt_date(act.date_deadline)),
                                               act.user_id.name, act.res_name])),
                      '', 'danger' if act in overdue else 'muted', act.res_model, act.res_id)
            for act in activities[:LIST_LIMIT]]))
        return len(activities)

    # -- helpers --------------------------------------------------------------

    def _safe(self, func, *args):
        """Run a fact block, skipping it when the user may not read its data."""
        try:
            with self.env.cr.savepoint():
                return func(*args)
        except AccessError:
            _logger.debug("[cyllo_ai] catch me up skipped %s: no access", func.__name__)
            return None

    def _can_read(self, model):
        """True if the current user may read ``model``."""
        return self.env[model].has_access('read')

    def _family(self, partner):
        """The commercial partner and all its contacts."""
        return self.env['res.partner'].with_context(active_test=False).search(
            [('id', 'child_of', partner.id)])

    def _to_company(self, amount, currency, company, day):
        """Convert ``amount`` into the current company's currency."""
        target = self.env.company.currency_id
        if not currency or currency == target:
            return amount
        return currency._convert(amount, target, company or self.env.company, day)

    def _money(self, amount, currency=None):
        """Format ``amount`` in ``currency`` (default: company currency)."""
        return format_amount(self.env, amount or 0.0, currency or self.env.company.currency_id)

    def _fmt_date(self, value):
        """Format a date or datetime in the user's language and timezone."""
        if not value:
            return ''
        if isinstance(value, datetime):
            value = fields.Datetime.context_timestamp(self, value).date()
        return format_date(self.env, value)

    def _days_since(self, value, today):
        """Whole days from ``value`` (date or datetime) to ``today``."""
        if not value:
            return None
        if isinstance(value, datetime):
            value = fields.Datetime.context_timestamp(self, value).date()
        return (today - value).days

    @staticmethod
    def _excerpt(html):
        """Plain-text excerpt of an HTML body."""
        text = re.sub(r'\s+', ' ', html2plaintext(html or '')).strip()
        return text[:EXCERPT_CHARS] + ('…' if len(text) > EXCERPT_CHARS else '')

    @staticmethod
    def _ticket_label(ticket):
        """Human reference of a ticket, e.g. ``Ticket TCK0012 (Damaged delivery)``."""
        return _("Ticket %(ref)s (%(name)s)", ref=ticket.ticket or '#%s' % ticket.id,
                 name=ticket.name or '')

    @staticmethod
    def _list_action(res_model, domain, name):
        """Link payload that opens a filtered list of records."""
        return {'res_model': res_model, 'domain': domain, 'name': name}

    def _kpi(self, key, label, value, hint, tone, res_model, res_id=None, domain=None, name=None):
        """One key-figure card with the record or list it links to."""
        return {'key': key, 'label': label, 'value': value, 'hint': hint or '', 'tone': tone,
                'link': {'res_model': res_model, 'res_id': res_id} if res_id
                else self._list_action(res_model, domain or [], name or label)}

    def _risk(self, brief, severity, text, next_step, res_model, res_id=None, domain=None, name=None):
        """Record a risk with its suggested next step and its source link."""
        brief['risks'].append({
            'severity': severity, 'text': text, 'next_step': next_step,
            'link': {'res_model': res_model, 'res_id': res_id} if res_id
            else self._list_action(res_model, domain or [], name or text),
        })

    @staticmethod
    def _section(key, title, rows, more=None):
        """A titled list of linked rows."""
        return {'key': key, 'title': title, 'rows': rows, 'more': more}

    @staticmethod
    def _row(label, detail, amount, tone, res_model, res_id, excerpt=''):
        """One linked row of a section."""
        return {'label': label, 'detail': detail, 'amount': amount, 'tone': tone,
                'excerpt': excerpt, 'link': {'res_model': res_model, 'res_id': res_id}}
