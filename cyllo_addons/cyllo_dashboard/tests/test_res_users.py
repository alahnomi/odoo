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
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestResUsers(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_password = "Dashboard-Old-123"
        cls.User = cls.env["res.users"].create({
            "name": "Dashboard Test User",
            "login": "dashboard_test_user",
            "password": cls.test_password,
            "idle_timer": True,
            "idle_time": 72,
        })

    def test_get_change_pwd_view_id(self):
        self.assertEqual(
            self.User.get_change_pwd_view_id(),
            self.env.ref("cyllo_dashboard.view_change_password_own_form").id,
        )

    def test_get_groups(self):
        self.assertEqual(
            self.User.with_user(self.User).get_groups(), self.User.group_ids.ids
        )

    def test_get_current_user_details(self):
        details = self.User.with_user(self.User).get_current_user_details()
        self.assertEqual(details["id"], self.User.id)
        self.assertEqual(details["name"], self.User.name)
        self.assertEqual(details["work_email"], self.User.email)
        self.assertIn("active_lang", details)
        self.assertIn("timezone", details)
        self.assertIn("notif_type", details)

    def test_get_non_admin_user_details(self):
        details = self.User.with_user(self.User).get_non_admin_user_details()
        self.assertEqual(details["groups_id"], self.User.group_ids.ids)
        self.assertEqual(details["model_access"], self.User.group_ids.access_ids.ids)
        self.assertEqual(details["default_company"]["id"], self.User.company_id.id)

    def test_quick_access_shortcuts_and_reorder(self):
        menu = self.env.ref("base.menu_users", raise_if_not_found=False)
        if not menu:
            self.skipTest("The base users menu is not available.")
        Shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.User)
        first = Shortcut.create({
            "name": "First shortcut",
            "menu_id": menu.id,
            "sequence": 10,
        })
        second = Shortcut.create({
            "name": "Second shortcut",
            "menu_id": menu.id,
            "sequence": 20,
        })
        shortcuts = self.User.with_user(self.User).get_quick_access_shortcuts()
        self.assertEqual({row["id"] for row in shortcuts}, {first.id, second.id})

        self.User.with_user(self.User).reorder_quick_access([second.id, first.id])
        self.assertLess(second.sequence, first.sequence)
        self.assertEqual(
            [
                row["id"]
                for row in self.User.with_user(self.User).get_quick_access_shortcuts()
            ],
            [second.id, first.id],
        )

        self.User.reorder_quick_access([first.id])
        self.assertEqual(first.sequence, 20)

    def test_quick_access_shortcuts_keep_view_type(self):
        menu = self.env.ref("base.menu_users", raise_if_not_found=False)
        if not menu:
            self.skipTest("The base users menu is not available.")
        shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.User).create({
            "name": "Users (kanban)",
            "menu_id": menu.id,
            "view_type": "kanban",
        })
        shortcuts = self.User.with_user(self.User).get_quick_access_shortcuts()
        row = next(row for row in shortcuts if row["id"] == shortcut.id)
        self.assertEqual(row["view_type"], "kanban")
        self.assertIn("res_model", row)
        self.assertIn("can_create", row)

    def test_get_user_presence_kpi(self):
        kpi = self.User.get_user_presence_kpi()
        self.assertIn("total", kpi)
        self.assertIn("online", kpi)
        self.assertIn("users", kpi)
        self.assertIn(self.User.id, kpi["total_ids"])

    def test_get_user_presence_kpi_keeps_portal_users_separate(self):
        portal_user = self.env["res.users"].with_context(
            no_reset_password=True
        ).create({
            "name": "Dashboard Portal User",
            "login": "dashboard_portal_user",
            "email": "dashboard_portal_user@example.com",
            "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
        })
        kpi = self.User.get_user_presence_kpi()
        self.assertIn(portal_user.id, kpi["portal_ids"])
        self.assertNotIn(portal_user.id, kpi["online_ids"])
        self.assertNotIn(portal_user.id, kpi["away_ids"])
        self.assertNotIn(portal_user.id, kpi["offline_ids"])
        self.assertEqual(
            kpi["online"] + kpi["away"] + kpi["offline"], kpi["internal"]
        )

    def test_get_dashboard_activities(self):
        groups = self.User.get_dashboard_activities()
        self.assertIsInstance(groups, list)

    def test_get_latest_chats(self):
        self.assertIsInstance(self.User.get_latest_chats(), list)

    def test_weather_setup_wizard(self):
        wizard = self.env["weather.setup.wizard"].create({
            "api_key": "test-api-key",
            "location_set": "manual",
            "city": "Kochi",
        })
        self.assertEqual(
            wizard.action_save_weather(), {"type": "ir.actions.act_window_close"}
        )
        self.assertEqual(self.env.user.api_key, "test-api-key")
        self.assertEqual(self.env.user.location_set, "manual")
        self.assertEqual(self.env.user.city, "Kochi")

    def test_action_change_password_dashboard(self):
        chg_pwd_own = self.env["change.password.own"].with_user(self.User).create({
            "old_password": self.test_password,
            "new_password": "Dashboard-New-456",
            "confirm_password": "Dashboard-New-456",
        })
        self.assertEqual(
            chg_pwd_own.action_change_password_dashboard(),
            {"type": "ir.actions.client", "tag": "reload"},
        )
        self.assertTrue(self.User.with_user(self.User)._check_credentials(
            {"type": "password", "password": "Dashboard-New-456"},
            {"interactive": True},
        ))

    def test_action_change_password_dashboard_wrong_password(self):
        chg_pwd_own = self.env["change.password.own"].with_user(self.User).create({
            "old_password": "definitely-wrong",
            "new_password": "Dashboard-New-456",
            "confirm_password": "Dashboard-New-456",
        })
        with self.assertRaises(ValidationError):
            chg_pwd_own.action_change_password_dashboard()
