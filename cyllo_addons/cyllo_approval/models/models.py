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
from lxml import etree
from odoo import _, api, models

from odoo.exceptions import ValidationError


class BaseModel(models.AbstractModel):
    _inherit = 'base'

    def write(self, vals):
        """Expire the approvals of documents that are cancelled or reset to draft."""
        new_state = vals.get('state')
        if new_state in ('draft', 'cancel') and 'x_approval_request_ids' in self._fields:
            reset_records = self.filtered(lambda r: r.state != new_state)
            if reset_records:
                self.env['approval.request'].sudo().search([
                    ('res_model', '=', self._name),
                    ('res_id', 'in', reset_records.ids),
                    ('state', '=', 'approved'),
                    ('is_reset', '=', False),
                ]).write({'is_reset': True})
        return super().write(vals)

    def copy_data(self, default=None):
        """A duplicated document starts without the original's approval data."""
        vals_list = super().copy_data(default=default)
        if 'x_approval_request_ids' in self._fields:
            for vals in vals_list:
                for field_name in (
                    'x_approval_request_ids',
                    'x_approval_request_count',
                    'x_approval_comment',
                    'x_current_approver_id',
                    'x_current_group_id',
                    'x_is_state_approval',
                ):
                    vals.pop(field_name, None)
        return vals_list

    # Handle dynamic approve/reject actions globally
    def _get_current_approval_request(self, verb):
        """Return the request the current user acts on, or raise if not allowed."""
        self.ensure_one()
        request = self.x_approval_request_ids[:1]
        if not request:
            raise ValidationError(_("There is no pending approval request on this record."))
        if request.approver_id.id != self.env.uid:
            raise ValidationError(_("You are not allowed to %s this step.", verb))
        return request

    def _approval_post(self, body):
        """Log on the document's chatter, when the model has one.

        Approvals can target any model, and not every model inherits
        mail.thread -- a bare message_post() raised AttributeError there and
        rolled back the approval itself.
        """
        if hasattr(self, 'message_post'):
            self.sudo().message_post(body=body)

    def action_dynamic_approve(self):
        """Called when clicking the dynamically injected Approve button."""
        request = self._get_current_approval_request(_("approve"))
        request.sudo().action_approve()
        self._approval_post(_("Record Approved via dynamic approval flow."))

    def action_dynamic_reject(self):
        """Called when clicking the dynamically injected Reject button."""
        request = self._get_current_approval_request(_("reject"))
        request.sudo().action_reject()
        self._approval_post(_("Record Rejected via dynamic approval flow."))

    def action_dynamic_transfer(self):
        """Called when clicking the dynamically injected Transfer button."""
        request = self._get_current_approval_request(_("transfer"))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'approval.transfer.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_request_id': request.id,
                'default_current_user_id': self.env.uid,
            },
        }

    def action_request_approval(self):
        """Open wizard to request approval with sequencing support"""

        approval_rule = self.env['approval.rule'].sudo()
        approval_request = self.env['approval.request'].sudo()

        # Fetch all state rules for this model
        rules = approval_rule.search([
            ('model_name', '=', self._name),
            ('rule_type', '=', 'state'),
        ])

        if not rules:
            return

        ordered = rules.sorted(key=lambda r: r.sequence)

        # Find the NEXT rule that needs approval
        next_rule = None

        for rule in ordered:
            existing = approval_request.search([
                ('rule_id', '=', rule.id),
                ('res_model', '=', self._name),
                ('res_id', '=', self.id),
                ('is_reset', '=', False),
            ], order="id desc", limit=1)

            # Already approved → skip to next
            if existing and existing.state == 'approved':
                continue

            # Already pending → use this rule
            if existing and existing.state == 'pending':
                next_rule = rule
                break

            # No request yet or rejected/done → this is the next one
            next_rule = rule
            break

        # Fallback to first rule if none found (shouldn't happen)
        if not next_rule:
            next_rule = ordered[0]

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'approval.request.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_rule_id': next_rule.id,
                'default_res_model': self._name,
                'default_res_id': self.id,
            },
        }

    def action_open_approval_requests(self):
        """Open the approval request(s) related to the document."""
        self.ensure_one()
        domain = [
            ("res_model", "=", self._name),
            ("res_id", "=", self.id),
        ]
        action = {
            "type": "ir.actions.act_window",
            "name": "Approval Requests",
            "res_model": "approval.request",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": domain,
            "target": "current",
        }
        requests = self.env["approval.request"].search(domain)
        if len(requests) == 1:
            action.update(view_mode="form", views=[[False, "form"]], res_id=requests.id)
        return action

    @api.model
    def _approval_request_count(self):
        """Compute count for stat button."""
        approval_request = self.env["approval.request"]
        for rec in self:
            rec.x_approval_request_count = approval_request.search_count([
                ("res_model", "=", rec._name),
                ("res_id", "=", rec.id)
            ])

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        res = super().get_view(view_id=view_id, view_type=view_type, **options)

        if view_type != 'form':
            return res

        user = self.env.user
        model_name = res.get('model')
        approval_rule = self.env['approval.rule'].sudo()

        # Fetch ALL rules for this model (state or button)
        # Archived rules are included so that existing requests stay reachable
        # from their documents.
        rules = approval_rule.with_context(active_test=False).search(
            [('model_name', '=', model_name)])

        if not rules:
            return res

        ordered_rules = rules.filtered('active').sorted(key=lambda r: r.sequence)

        # Determine which rule applies to this user (for comment field and button rules)
        active_rule = next(
            (
                r for r in ordered_rules
                if (
                    (r.user_id and r.user_id.id == user.id) or
                    (r.group_id and r.group_id in user.all_group_ids)
                )
            ),
            None
        )

        arch = etree.fromstring(res['arch'])

        # Guard: only inject approval widgets if ALL core dynamic fields are
        # fully accessible to the client (fields_get = exactly what the browser
        # receives).
        core_dynamic_fields = [
            "x_approval_request_ids",
            "x_is_state_approval",
            "x_approval_comment",
            "x_current_approver_id",
            "x_current_group_id",
            "x_approval_request_count",
        ]
        try:
            available_fields = set(
                self.env[model_name].sudo().fields_get(
                    allfields=core_dynamic_fields, attributes=['string']
                ).keys()
            ) if model_name in self.env else set()
        except Exception:
            return res

        if not all(f in available_fields for f in core_dynamic_fields):
            return res

        # Ensure hidden dynamic fields exist in the arch (no x_approval_request_count!)
        def ensure_hidden_field(field_name):
            if not arch.xpath(f'//field[@name="{field_name}"]'):
                sheet_nodes = arch.xpath('//sheet')
                if sheet_nodes:
                    field = etree.Element('field', {
                        'name': field_name,
                        'invisible': '1'
                    })
                    sheet_nodes[0].insert(0, field)

        ensure_hidden_field("x_approval_request_ids")
        ensure_hidden_field("x_is_state_approval")
        ensure_hidden_field("x_approval_comment")
        ensure_hidden_field("x_current_approver_id")
        ensure_hidden_field("x_current_group_id")

        sheet_nodes = arch.xpath('//sheet')
        if sheet_nodes:
            sheet = sheet_nodes[0]

            warning_div = etree.Element(
                'div',
                {
                    'class': 'alert alert-warning o_form_label',
                    'role': 'alert',
                    'invisible': "not x_is_state_approval or "
                                 "x_approval_request_ids"
                }
            )
            warning_div.text = "Approval is required before changing the state. Please request approval."
            sheet.insert(0, warning_div)

            # Only show comment group if there's an active rule for this user and it allows comments
            if active_rule and active_rule.is_comment:
                comment_group = etree.Element(
                    "group",
                    {
                        "string": "Approval Comment",
                        "invisible": "not x_approval_request_ids"
                    }
                )
                comment_field = etree.Element("field", {
                    "name": "x_approval_comment",
                    "placeholder": "Enter your private approval comment"
                })
                comment_group.append(comment_field)
                sheet.append(comment_group)

        # Inject header buttons
        headers = arch.xpath('//header')
        if headers:
            header = headers[0]

            approve_btn = etree.Element('button', {
                'name': 'action_dynamic_approve',
                'string': 'Approve',
                'type': 'object',
                'class': 'oe_highlight cyllo_approval_btn',
                'invisible': "not (x_approval_request_ids and "
                             "x_current_approver_id == uid)"
            })
            reject_btn = etree.Element('button', {
                'name': 'action_dynamic_reject',
                'string': 'Reject',
                'type': 'object',
                'class': 'btn-secondary cyllo_approval_btn',
                'invisible': "not (x_approval_request_ids and "
                             "x_current_approver_id == uid)"
            })
            transfer_btn = etree.Element('button', {
                'name': 'action_dynamic_transfer',
                'string': 'Transfer',
                'type': 'object',
                'class': 'btn-info cyllo_approval_btn',
                'invisible': "not (x_approval_request_ids and "
                             "x_current_approver_id == uid)"
            })
            request_btn = etree.Element('button', {
                'name': 'action_request_approval',
                'string': 'Request Approval',
                'type': 'object',
                'class': 'btn-secondary',
                'invisible': "not x_is_state_approval or x_approval_request_ids"
            })

            header.append(approve_btn)
            header.append(reject_btn)
            header.append(request_btn)
            header.append(transfer_btn)

        # Smart button leading to the document's approval requests. It counts
        # all of them, so it stays available after a request is approved.
        if sheet_nodes:
            button_boxes = sheet_nodes[0].xpath('.//div[@name="button_box"]')
            if button_boxes:
                button_box = button_boxes[0]
            else:
                button_box = etree.Element(
                    "div", {"class": "oe_button_box", "name": "button_box"})
                sheet_nodes[0].insert(0, button_box)
            stat_btn = etree.SubElement(button_box, "button", {
                "name": "action_open_approval_requests",
                "type": "object",
                "class": "oe_stat_button",
                "icon": "fa-check-square-o",
                "invisible": "not x_approval_request_count",
            })
            etree.SubElement(stat_btn, "field", {
                "name": "x_approval_request_count",
                "widget": "statinfo",
                "string": "Approvals",
            })

        # === BUTTON RULE LOGIC ===
        # If there's an active button rule for this user, apply additional visibility logic
        if active_rule and active_rule.rule_type == "button":
            button_nodes = arch.xpath(
                f".//button[@name='{active_rule.button_id.name}']")

            if button_nodes:
                target_conditions = []
                for btn in button_nodes:
                    inv = btn.get("invisible")
                    if inv:
                        target_conditions.append(f"({inv})")

                if target_conditions:
                    combined_invisible = " and ".join(target_conditions)
                    approval_buttons = arch.xpath(
                        ".//button[contains(@class,'cyllo_approval_btn')]"
                    )

                    for btn in approval_buttons:
                        own_inv = btn.get("invisible")
                        if own_inv:
                            final = f"({own_inv}) or ({combined_invisible})"
                        else:
                            final = combined_invisible
                        btn.set("invisible", final)

        res['arch'] = etree.tostring(arch, encoding='unicode')

        # Odoo 19 stores res['models'] as frozendict({model: tuple(field_names)}).
        # It maps each model to the SET of field names the client needs to fetch.
        # Our arch modifications add new <field> nodes whose names aren't in that
        # set, so the client says "field is undefined" when parsing the arch.
        # Fix: rebuild res['models'] as a plain dict and add all injected names.
        try:
            rebuilt_models = {
                m: list(fields) for m, fields in res.get('models', {}).items()
            }
            if model_name in rebuilt_models:
                existing = set(rebuilt_models[model_name])
                for fname in core_dynamic_fields:
                    if fname not in existing:
                        rebuilt_models[model_name].append(fname)
            res['models'] = rebuilt_models
        except Exception:
            pass

        return res


