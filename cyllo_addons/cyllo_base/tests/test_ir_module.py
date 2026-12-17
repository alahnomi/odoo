# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.addons.base.models.ir_module import IrModuleModule
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOpenInstalledApp(TransactionCase):
    """After an install started from the Apps screen, the client reload must
    open the installed app (through its action) instead of Home, without
    skipping a pending setup wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Menu = cls.env["ir.ui.menu"]
        cls.module = cls.env["ir.module.module"].create({
            "name": "test_open_app_module",
            "shortdesc": "Test Open App",
            "application": True,
            "state": "uninstalled",
        })
        # What ir.module.module.next() returns when nothing has to be configured.
        cls.home_redirect = {"type": "ir.actions.act_url", "target": "self", "url": "/odoo"}

    def _action(self, name):
        return self.env["ir.actions.act_window"].create({
            "name": name,
            "res_model": "res.partner",
        })

    def _menu(self, name, parent=None, action=None):
        """Create a menu; give it its own action unless ``action`` is False."""
        if action is None:
            action = self._action(name)
        return self.Menu.create({
            "name": name,
            "parent_id": parent.id if parent else False,
            "action": f"ir.actions.act_window,{action.id}" if action else False,
        }), action

    def _owned_by_module(self, menu, name):
        self.env["ir.model.data"].create({
            "module": self.module.name,
            "name": name,
            "model": "ir.ui.menu",
            "res_id": menu.id,
        })

    def _install(self, context=None, result=None):
        """Run button_immediate_install with the standard installation mocked."""
        result = dict(self.home_redirect if result is None else result)
        with patch.object(IrModuleModule, "button_immediate_install", return_value=result):
            return self.module.with_context(**(context or {})).button_immediate_install()

    def _assert_opens(self, action, expected_action):
        self.assertEqual(action, {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/odoo/action-{expected_action.id}",
        })

    def test_01_opens_the_action_of_the_installed_app(self):
        app, act = self._menu("Own App")
        self._owned_by_module(app, "menu_own_app")
        self._assert_opens(self._install({"cyllo_open_installed_app": True}), act)

    def test_02_app_without_own_action_uses_its_first_child_action(self):
        # Like most apps: the root menu is only a container.
        app, _ = self._menu("Own App", action=False)
        _, first_act = self._menu("First Entry", parent=app)
        self._menu("Second Entry", parent=app)
        self._owned_by_module(app, "menu_own_app")
        self._assert_opens(self._install({"cyllo_open_installed_app": True}), first_act)

    def test_03_without_the_flag_the_standard_reload_is_kept(self):
        app, _ = self._menu("Own App")
        self._owned_by_module(app, "menu_own_app")
        self.assertEqual(self._install(), self.home_redirect)

    def test_04_module_without_menu_keeps_the_standard_reload(self):
        self.assertEqual(self._install({"cyllo_open_installed_app": True}), self.home_redirect)

    def test_05_module_extending_an_app_opens_that_app(self):
        existing_app, existing_act = self._menu("Existing App")
        child, _ = self._menu("Added Entry", parent=existing_app)
        self._owned_by_module(child, "menu_added_entry")
        self._assert_opens(self._install({"cyllo_open_installed_app": True}), existing_act)

    def test_06_own_app_wins_over_extended_app(self):
        existing_app, _ = self._menu("Existing App")
        child, _ = self._menu("Added Entry", parent=existing_app)
        own_app, own_act = self._menu("Own App")
        self._owned_by_module(child, "menu_added_entry")
        self._owned_by_module(own_app, "menu_own_app")
        self._assert_opens(self._install({"cyllo_open_installed_app": True}), own_act)

    def test_07_invisible_menu_is_not_opened(self):
        # A menu without action nor children is not visible: the client would
        # not know it and show a blank page.
        hidden, _ = self._menu("Hidden App", action=False)
        self._owned_by_module(hidden, "menu_hidden_app")
        self.assertEqual(self._install({"cyllo_open_installed_app": True}), self.home_redirect)

    def test_08_pending_setup_wizard_is_not_replaced(self):
        # ir.module.module.next() returns the next open setup step (an
        # ir.actions.todo) instead of the /odoo redirect: it must stay.
        app, _ = self._menu("Own App")
        self._owned_by_module(app, "menu_own_app")
        wizard = {"type": "ir.actions.act_window", "res_model": "res.config", "target": "new"}
        self.assertEqual(self._install({"cyllo_open_installed_app": True}, wizard), wizard)

    def test_09_other_redirects_are_not_replaced(self):
        app, _ = self._menu("Own App")
        self._owned_by_module(app, "menu_own_app")
        other = {"type": "ir.actions.act_url", "target": "self", "url": "/odoo/somewhere"}
        self.assertEqual(self._install({"cyllo_open_installed_app": True}, other), other)

    def test_10_client_reload_gets_the_app_action(self):
        app, act = self._menu("Own App")
        self._owned_by_module(app, "menu_own_app")
        reload_action = {"type": "ir.actions.client", "tag": "reload", "params": {"menu_id": 1}}
        action = self._install({"cyllo_open_installed_app": True}, reload_action)
        self.assertEqual(action["tag"], "reload")
        self.assertEqual(action["params"], {"action_id": act.id})

    def test_11_apps_screen_buttons_carry_the_flag(self):
        for xmlid in ("base.module_view_kanban", "base.module_tree", "base.module_form"):
            view = self.env.ref(xmlid)
            arch = self.env["ir.module.module"].get_view(view.id)["arch"]
            self.assertIn("cyllo_open_installed_app", arch, xmlid)
