# -*- coding: utf-8 -*-
import re

from odoo import Command
from odoo.tests.common import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerTzNormalization(TransactionCase):
    """Legacy timezone aliases (e.g. ``Asia/Calcutta``) are no longer shipped
    by the OS tzdata of recent Ubuntu releases, so they must never be stored.
    They are replaced by their canonical name on res.partner / res.users."""

    def test_create_partner_legacy_tz(self):
        partner = self.env["res.partner"].create({"name": "Legacy TZ", "tz": "Asia/Calcutta"})
        self.assertEqual(partner.tz, "Asia/Kolkata")

    def test_create_partner_batch_mixed_tz(self):
        partners = self.env["res.partner"].create([
            {"name": "Legacy", "tz": "Asia/Calcutta"},
            {"name": "Modern", "tz": "Europe/Brussels"},
            {"name": "No tz"},
        ])
        self.assertEqual(partners[0].tz, "Asia/Kolkata")
        self.assertEqual(partners[1].tz, "Europe/Brussels")
        self.assertFalse(partners[2].tz)

    def test_write_partner_legacy_tz(self):
        partner = self.env["res.partner"].create({"name": "Writer"})
        partner.write({"tz": "Asia/Calcutta"})
        self.assertEqual(partner.tz, "Asia/Kolkata")

    def test_write_user_legacy_tz(self):
        """res.users inherits tz from its partner: both must be normalized."""
        user = self.env["res.users"].create({"name": "Tz User", "login": "tz_user_write"})
        user.write({"tz": "Asia/Calcutta"})
        self.assertEqual(user.tz, "Asia/Kolkata")
        self.assertEqual(user.partner_id.tz, "Asia/Kolkata")

    def test_create_user_legacy_tz(self):
        user = self.env["res.users"].create({
            "name": "Tz User", "login": "tz_user_create", "tz": "Asia/Calcutta",
        })
        self.assertEqual(user.tz, "Asia/Kolkata")

    def test_other_values_untouched(self):
        partner = self.env["res.partner"].create({"name": "Keep", "tz": "Europe/Brussels"})
        partner.write({"tz": "Asia/Kolkata"})
        self.assertEqual(partner.tz, "Asia/Kolkata")
        partner.write({"tz": False})
        self.assertFalse(partner.tz)
        partner.write({"name": "Keep 2"})  # no tz in vals
        self.assertEqual(partner.name, "Keep 2")

    def test_caller_vals_normalized_in_place(self):
        """Modules wrapping write (e.g. HR) reuse the same dict afterwards, so
        they must see the canonical name too."""
        vals = {"name": "Shared vals", "tz": "Asia/Calcutta"}
        self.env["res.partner"].create(vals)
        self.assertEqual(vals["tz"], "Asia/Kolkata")


@tagged("post_install", "-at_install")
class TestLoginTzNormalization(HttpCase):
    """The web client stores the browser timezone in a ``tz`` cookie and the
    first login copies it into ``user.tz``. Browsers may report the legacy
    ``Asia/Calcutta``."""

    def test_first_login_with_legacy_tz_cookie(self):
        password = "Tz-Login-Pass-2026!"
        user = self.env["res.users"].create({
            "name": "First Login",
            "login": "tz_first_login",
            "password": password,
            "group_ids": [Command.link(self.env.ref("base.group_user").id)],
        })
        user.partner_id.tz = False
        self.assertFalse(user.login_date)

        self.opener.cookies.set("tz", "Asia/Calcutta")
        page = self.url_open("/web/login")
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text)
        self.assertTrue(csrf, "CSRF token not found on the login page")
        self.url_open(
            "/web/login",
            data={
                "login": user.login,
                "password": password,
                "csrf_token": csrf.group(1),
                "redirect": "/odoo",
            },
            allow_redirects=False,
        )

        self.env.invalidate_all()
        self.assertTrue(user.login_date, "The login did not go through")
        self.assertEqual(user.tz, "Asia/Kolkata")
