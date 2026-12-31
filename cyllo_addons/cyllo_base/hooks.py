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
import os
from datetime import datetime, timezone

import odoo.tools.translate as translate
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes, frozendict

from .icons import MENU_ICONS

translate.PYTHON_TRANSLATION_COMMENT = "cyllo-python"
translate.JAVASCRIPT_TRANSLATION_COMMENT = "cyllo-javascript"


def _cyllo_load_web_translations(self, module_name, lang):
    def filter_func(row):
        comments = row.get("comments", ())
        return row.get("value") and (
            "cyllo-javascript" in comments
            or "odoo-javascript" in comments
        )

    translations = translate.CodeTranslations._get_code_translations(
        module_name, lang, filter_func
    )
    self.web_translations[(module_name, lang)] = frozendict({
        "messages": tuple(
            frozendict({"id": src, "string": value})
            for src, value in translations.items()
        )
    })


def _cyllo_load_python_translations(self, module_name, lang):
    def filter_func(row):
        comments = row.get("comments", ())
        is_js = "cyllo-javascript" in comments or "odoo-javascript" in comments
        is_python = "cyllo-python" in comments or "odoo-python" in comments
        return row.get("value") and (is_python or not is_js)

    translations = translate.CodeTranslations._get_code_translations(
        module_name, lang, filter_func
    )
    self.python_translations[(module_name, lang)] = frozendict(translations)


translate.CodeTranslations._load_web_translations = _cyllo_load_web_translations
translate.CodeTranslations._load_python_translations = _cyllo_load_python_translations


def _cyllo_write_rows(self, rows):
    grouped_rows = {}
    modules = set()
    for module, row_type, name, res_id, src, trad, comments in rows:
        row = grouped_rows.setdefault(src, {})
        row.setdefault("modules", set()).add(module)
        if not row.get("translation") and trad != src:
            row["translation"] = trad
        row.setdefault("tnrs", []).append((row_type, name, res_id))
        row.setdefault("comments", set()).update(comments)
        modules.add(module)

    for src, row in sorted(grouped_rows.items()):
        if not self.lang:
            row["translation"] = ""
        elif not row.get("translation"):
            row["translation"] = ""
        self.add_entry(
            sorted(row["modules"]),
            sorted(row["tnrs"]),
            src,
            row["translation"],
            sorted(row["comments"]),
        )

    cyllo_description = "Cyllo Server"
    cyllo_version = "1.0"
    self.po.header = (
        "Translation of %s.\n"
        "This file contains the translation of the following modules:\n"
        "%s" % (cyllo_description, "".join("\t* %s\n" % m for m in modules))
    )
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M+0000")
    self.po.metadata = {
        "Project-Id-Version": "%s %s" % (cyllo_description, cyllo_version),
        "Report-Msgid-Bugs-To": "",
        "POT-Creation-Date": now,
        "PO-Revision-Date": now,
        "Last-Translator": "",
        "Language-Team": "",
        "MIME-Version": "1.0",
        "Content-Type": "text/plain; charset=UTF-8",
        "Content-Transfer-Encoding": "",
        "Plural-Forms": "",
    }

    self.buffer.write(str(self.po).encode())


translate.PoFileWriter.write_rows = _cyllo_write_rows


def change_icons(env):
    for menu in env["ir.ui.menu"].search([("parent_id", "=", False)]):
        icon = MENU_ICONS.get((menu.name or "").strip())
        if icon and menu.web_icon != icon:
            menu.write({"web_icon": icon})


def change_email_color(env):
    for company in env["res.company"].search([]):
        company.write({
            "primary_color": "#876BED",
            "secondary_color": "#17142A",
            "email_primary_color": "#FFFFFF",  # button text
            "email_secondary_color": "#876BED",  # button background
        })


def change_app_icons(env):
    env["ir.module.module"]._cyllo_apply_module_icons()


def change_user_name(env):
    current_directory = os.path.dirname(os.path.realpath(__file__))
    avatar_path = os.path.join(
        current_directory, "static/src/img/avatar.jpg"
    )
    with open(avatar_path, "rb") as avatar_file:
        avatar = BinaryBytes(avatar_file.read())

    bot = env.ref("base.partner_root", raise_if_not_found=False)
    if not bot:
        bot = env["res.partner"].search(
            [("active", "=", False), ("name", "=", "OdooBot")], limit=1
        )
    if bot:
        bot.write({"name": "dcabot", "image_1920": avatar})


def post_init_hook(env):
    change_icons(env)
    change_email_color(env)
    change_app_icons(env)
    change_user_name(env)


def uninstall_hook(env):
    raise UserError(
        "This module cannot be uninstalled as it contains critical system "
        "configurations."
    )
