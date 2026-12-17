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
from odoo.tests import common
from odoo.tests.common import new_test_user

from psycopg2 import IntegrityError
from odoo.tools import mute_logger


class TestIrUiMenuShortcut(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, login="cyllo_shortcut_user", groups="base.group_user"
        )
        cls.other_user = new_test_user(
            cls.env, login="cyllo_shortcut_other", groups="base.group_user"
        )
        cls.menu = cls.env["ir.ui.menu"].create({"name": "Shortcut Test Menu"})
        cls.action = cls.env["ir.actions.act_window"].create(
            {
                "name": "Shortcut Test Action",
                "res_model": "res.partner",
                "view_mode": "list,form",
            }
        )
        cls.action_2 = cls.env["ir.actions.act_window"].create(
            {
                "name": "Shortcut Test Action 2",
                "res_model": "res.partner",
                "view_mode": "kanban,form",
            }
        )
        cls.action_3 = cls.env["ir.actions.act_window"].create(
            {
                "name": "Shortcut Test Action 3",
                "res_model": "res.partner",
                "view_mode": "list,form",
            }
        )

    def test_create_forces_current_user_and_appends_sequence(self):
        Shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.user)
        first = Shortcut.create(
            {
                "name": "First",
                "menu_id": self.menu.id,
                "action_id": self.action.id,
            }
        )
        second = Shortcut.create(
            {
                "name": "Second",
                "action_id": self.action_2.id,
            }
        )
        self.assertEqual(first.user_id, self.user)
        self.assertEqual(second.user_id, self.user)
        self.assertEqual(first.sequence, 10)
        self.assertEqual(second.sequence, 20)

    def test_create_ignores_another_user_id(self):
        Shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.user)
        shortcut = Shortcut.create(
            {
                "name": "Mine",
                "user_id": self.other_user.id,
                "action_id": self.action_3.id,
            }
        )
        self.assertEqual(shortcut.user_id, self.user)

    def test_shortcuts_are_scoped_to_the_current_user(self):
        Shortcut = self.env["ir.ui.menu.shortcut"]
        mine = Shortcut.with_user(self.user).create(
            {"name": "Mine", "action_id": self.action.id}
        )
        Shortcut.with_user(self.other_user).create(
            {"name": "Theirs", "action_id": self.action_2.id}
        )
        self.assertEqual(Shortcut.with_user(self.user).search([]), mine)

    def test_same_action_allows_one_shortcut_per_view_type(self):
        Shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.user)
        list_shortcut = Shortcut.create(
            {
                "name": "Partners (list)",
                "menu_id": self.menu.id,
                "action_id": self.action.id,
                "view_type": "list",
            }
        )
        kanban_shortcut = Shortcut.create(
            {
                "name": "Partners (kanban)",
                "menu_id": self.menu.id,
                "action_id": self.action.id,
                "view_type": "kanban",
            }
        )
        action_shortcuts = Shortcut.search(
            [("action_id", "=", self.action.id)]
        )
        self.assertEqual(
            action_shortcuts.ids, (list_shortcut | kanban_shortcut).ids
        )
        self.assertEqual(
            Shortcut.search(
                [
                    ("action_id", "=", self.action.id),
                    ("view_type", "=", "list"),
                ]
            ),
            list_shortcut,
        )
        self.assertEqual(
            Shortcut.search(
                [
                    ("action_id", "=", self.action.id),
                    ("view_type", "=", "kanban"),
                ]
            ),
            kanban_shortcut,
        )

    def test_duplicate_action_view_type_shortcut_is_rejected(self):
        Shortcut = self.env["ir.ui.menu.shortcut"].with_user(self.user)
        Shortcut.create(
            {
                "name": "Partners (list)",
                "action_id": self.action.id,
                "view_type": "list",
            }
        )
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            Shortcut.create(
                {
                    "name": "Partners (list) again",
                    "action_id": self.action.id,
                    "view_type": "list",
                }
            )
