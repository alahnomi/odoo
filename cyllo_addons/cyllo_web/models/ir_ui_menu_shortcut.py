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
#    You should have received a copy of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class IrUiMenuShortcut(models.Model):

    _name = "ir.ui.menu.shortcut"
    _description = "Menu Shortcut"
    _order = "sequence, id"

    name = fields.Char(required=True)
    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        ondelete="cascade",
        index=True,
    )
    menu_id = fields.Many2one(
        "ir.ui.menu",
        ondelete="cascade",
        help="Menu the shortcut was created from, used to restore the app context.",
    )
    action_id = fields.Many2one(
        "ir.actions.actions",
        ondelete="cascade",
        help="Action opened by the shortcut.",
    )
    view_type = fields.Char(
        help="View type active when the shortcut was created (list, kanban, ...).",
    )
    sequence = fields.Integer(default=10, index=True)

    _user_action_uniq = models.Constraint(
        "unique(user_id, action_id, view_type)",
        "A shortcut for this action and view type already exists for this user.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        last = self.sudo().search(
            [("user_id", "=", self.env.uid)], order="sequence desc", limit=1
        )
        next_sequence = (last.sequence or 0) + 10
        for vals in vals_list:
            vals["user_id"] = self.env.uid
            if not vals.get("sequence"):
                vals["sequence"] = next_sequence
                next_sequence += 10
        return super().create(vals_list)
