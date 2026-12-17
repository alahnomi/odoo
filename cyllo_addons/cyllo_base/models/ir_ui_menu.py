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
from odoo import api, models
from odoo.tools.convert import xml_import

from ..icons import MENU_ICONS


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("parent_id"):
                continue
            name = (values.get("name") or "").strip()
            if name in MENU_ICONS:
                values["web_icon"] = MENU_ICONS[name]
        return super().create(vals_list)

    def write(self, vals):
        if len(self) == 1 and ("name" in vals or "web_icon" in vals):
            name = (vals.get("name") or self.name or "").strip()
            if name in MENU_ICONS:
                vals = dict(vals, web_icon=MENU_ICONS[name])
        return super().write(vals)

    @api.model
    def get_action_home_id(self):
        """Root menu the Studio sidebar's Home button navigates to.

        Only cyllo_studio's menu_sidebar.js calls this, and that file lives in
        the Studio-only asset bundle, so nothing outside Studio is affected.
        Returns False when cyllo_dashboard is not installed -- the caller
        treats that as "no Home target" rather than navigating to nothing.
        """
        root = self.env.ref(
            "cyllo_dashboard.menu_cyllo_dashboard_root", raise_if_not_found=False
        )
        if not root:
            return False
        return {"id": root.id, "active": root.active}

    def _register_hook(self):
        res = super()._register_hook()
        for menu in self.sudo().search([("parent_id", "=", False)]):
            icon = MENU_ICONS.get((menu.name or "").strip())
            if icon and menu.web_icon != icon:
                menu.write({"web_icon": icon})
        return res


_original_tag_menuitem = xml_import._tag_menuitem


def _cyllo_tag_menuitem(self, rec, parent=None):
    _original_tag_menuitem(self, rec, parent)
    if parent is not None:
        return
    xml_id = self.make_xml_id(rec.attrib["id"])
    menu = self.env.ref(xml_id, raise_if_not_found=False)
    if not menu or menu.parent_id:
        return
    icon = MENU_ICONS.get((menu.name or "").strip())
    if icon and menu.web_icon != icon:
        menu.write({"web_icon": icon})


xml_import._tag_menuitem = _cyllo_tag_menuitem
