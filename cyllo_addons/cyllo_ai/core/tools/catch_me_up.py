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
"""Catch me up tool — one record, or a filtered list/queue."""
from .base import Tool, ToolContext


class CatchMeUpTool(Tool):
    name = "catch_me_up"
    label = "Catching you up"
    description = (
        "Get a compact factual snapshot to brief the user on one record or a "
        "filtered list/queue. One record (give res_id): res.partner, crm.lead, "
        "project.project, helpdesk.ticket, sale.order, purchase.order, "
        "account.move, stock.move. A list/queue (give domain instead): "
        "crm.lead, helpdesk.ticket, sale.order, purchase.order, account.move, "
        "stock.move — res.partner and project.project only support one record. "
        "If both res_id and domain are omitted, use the current screen's "
        "model/record/list from the context above. Each model's list result is "
        "tailored to what matters for it, not a plain record count — e.g. "
        "helpdesk.ticket: focus_tickets (which need attention, why, and the "
        "next step); crm.lead: activities_due_today, deadline_today, "
        "best_chance_to_convert, needs_activity, needs_followup; sale.order / "
        "purchase.order: unpaid_invoices, invoices_due_today, "
        "invoices_stuck_in_payment (each with how long, from payment terms), "
        "plus top_contributors (who contributes most) and needs_attention "
        "(who to focus on); account.move: an overall summary (totals, by "
        "type, posted vs draft) plus anomalies (outlier amounts, stale "
        "drafts, likely duplicates) — not a count; stock.move: "
        "scheduled_today (with each move's transfer type) and delayed (with "
        "how many days late). Use exactly the fields the result gives — never "
        "invent a reason or a number it didn't return. Returns facts only — "
        "YOU write the reply: first a detailed summary of what's going on, "
        "then concrete, specific suggestions to improve it. Never ask a "
        "clarifying question first. For one record (mode='record'): the user "
        "is already looking at it, usually on its form, so do NOT recite its "
        "field values back (team, status, dates, amounts, etc. are already on "
        "screen) — use them only to reason, and write the summary about what "
        "they mean: risks, context, patterns, what stands out."
    )
    is_read_only = True
    input_schema = {
        "type": "object",
        "properties": {
            "res_model": {
                "type": "string",
                "description": "Technical model name, e.g. 'helpdesk.ticket'.",
            },
            "res_id": {
                "type": "integer",
                "description": "Single record id — for 'catch me up on this record'.",
            },
            "domain": {
                "type": "array", "items": {},
                "description": "Odoo domain — for 'catch me up on this list/queue'. "
                               "Omit when giving res_id.",
            },
        },
        "required": ["res_model"],
    }

    def run(self, ctx: ToolContext, res_model, res_id=None, domain=None):
        return ctx.env['cyllo.ai.briefing'].get_catch_me_up(
            res_model, res_id=res_id, domain=domain)
