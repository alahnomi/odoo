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
from odoo.addons.base.models.ir_module import IrModuleModule as BaseIrModuleModule
from odoo.modules import module as module_tools
from odoo.tools.safe_eval import safe_eval

from ..icons import BASE_MODULE_ICONS, DEFAULT_MODULE_ICON, MODULE_ICONS


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    @staticmethod
    def get_values_from_terp(terp):
        values = BaseIrModuleModule.get_values_from_terp(terp)
        icon = MODULE_ICONS.get((values.get("shortdesc") or "").strip())
        if icon:
            values["icon"] = icon
        elif values.get("icon") in (False, "", *BASE_MODULE_ICONS):
            values["icon"] = DEFAULT_MODULE_ICON
        return values

    @api.model
    def _cyllo_apply_module_icons(self):
        fallback_modules = self.browse()
        for module in self.with_context(lang=None).search([]):
            icon = MODULE_ICONS.get(module.name) or MODULE_ICONS.get(
                (module.shortdesc or "").strip()
            )
            if not icon:
                if module.icon in (False, "") or module.icon in BASE_MODULE_ICONS:
                    fallback_modules |= module
                continue
            if module.icon != icon:
                module.write({"icon": icon})
        if fallback_modules:
            fallback_modules.write({"icon": DEFAULT_MODULE_ICON})

    @api.model
    def _cyllo_hide_enterprise_apps(self):
        action = self.env.ref("base.open_module_tree", raise_if_not_found=False)
        if not action:
            return
        try:
            domain = safe_eval(action.domain or "[]")
        except Exception:
            return
        if any(
            isinstance(term, (list, tuple)) and len(term) == 3 and term[0] == "to_buy"
            for term in domain
        ):
            return
        term = ("to_buy", "=", False)
        domain = ["&"] + domain + [term] if domain else [term]
        action.write({"domain": str(domain)})

    @api.model
    def update_list(self):
        res = super().update_list()
        self._cyllo_apply_module_icons()
        return res

    @api.model
    def _register_hook(self):
        res = super()._register_hook()
        self._cyllo_apply_module_icons()
        self._cyllo_hide_enterprise_apps()
        return res

    def button_immediate_install(self):
        """Open the installed app when the install comes from the Apps screen.

        Once installed, Odoo sends the user back to /odoo, which is Home in
        Cyllo. The Apps screen buttons set ``cyllo_open_installed_app`` in
        their context (see views/ir_module_views.xml), so the user lands in the
        app that was just installed instead. Other callers (Settings toggles,
        onboarding, ...) do not set it and keep the standard behavior.
        """
        action = super().button_immediate_install()
        if self.env.context.get("cyllo_open_installed_app"):
            action = self._cyllo_open_installed_app(action)
        return action

    def _cyllo_open_installed_app(self, action):
        """Make the post-install ``action`` open the app of the modules in ``self``.

        Odoo ends an installation either with a redirect to ``/odoo`` (the
        default, see ``ir.module.module.next``) or with a client reload. Both
        end on Home in Cyllo: the router turns a bare /odoo URL into the
        launchpad and ignores a lone ``menu_id``. They are pointed at the app's
        own action instead.

        Anything else is returned unchanged, notably the setup wizard that
        ``next`` returns while an ``ir.actions.todo`` is still open: it must be
        completed first. The action is also unchanged when no visible app with
        an action is found.
        """
        if not isinstance(action, dict):
            return action
        is_home_redirect = (
            action.get("type") == "ir.actions.act_url"
            and action.get("target") == "self"
            and action.get("url") in ("/odoo", "/odoo/")
        )
        is_reload = action.get("tag") == "reload"
        if not (is_home_redirect or is_reload):
            return action
        menu = self._cyllo_get_installed_app_root_menu()
        if not menu:
            return action
        # Same rule as the web client: the action of an app is the one of its
        # first (sub)child that has one.
        app = self.env["ir.ui.menu"].load_web_menus(False).get(menu.id)
        if not app or not (app["actionPath"] or app["actionID"]):
            return action
        if is_home_redirect:
            path = app["actionPath"] or f"action-{app['actionID']}"
            return {**action, "url": f"/odoo/{path}"}
        return {**action, "params": {"action_id": app["actionPath"] or app["actionID"]}}

    def _cyllo_get_installed_app_root_menu(self):
        """Root menu (app) of the first module in ``self`` that has a menu the
        current user can see; applications are looked at first.

        Only visible menus are considered: the client cannot open a menu it
        does not know, which would leave a blank page instead of Home.
        """
        Menu = self.env["ir.ui.menu"]
        for module in self.sorted(key=lambda m: not m.application):
            menu_ids = (
                self.env["ir.model.data"]
                .sudo()
                .search([("model", "=", "ir.ui.menu"), ("module", "=", module.name)])
                .mapped("res_id")
            )
            menus = Menu.browse(menu_ids).exists()._filter_visible_menus()
            # The module's own app if it has one, else the app(s) its menus extend.
            roots = menus.filtered(lambda m: not m.parent_id) or Menu.browse(
                {int(m.parent_path.split("/")[0]) for m in menus}
            )
            if roots:
                return roots.sorted(lambda m: (m.sequence, m.id))[0]
        return Menu


_original_get_module_icon = module_tools.get_module_icon


def _cyllo_get_module_icon(module):
    icon = MODULE_ICONS.get(module)
    if icon:
        return icon
    icon = _original_get_module_icon(module)
    if not icon or icon in BASE_MODULE_ICONS:
        return DEFAULT_MODULE_ICON
    return icon


module_tools.get_module_icon = _cyllo_get_module_icon
