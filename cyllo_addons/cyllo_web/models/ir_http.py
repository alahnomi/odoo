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
from odoo import models
from odoo.http import request
from urllib.parse import urlsplit, urlunsplit

DARK_SCHEME = "dark"
LIGHT_SCHEME = "light"
VALID_COLOR_SCHEMES = (LIGHT_SCHEME, DARK_SCHEME)


class IrHttp(models.AbstractModel):

    _inherit = "ir.http"

    def color_scheme(self):
        if request.session.uid:
            user = request.env.user
            if not user._is_public():
                return DARK_SCHEME if user.cyllo_dark_mode else LIGHT_SCHEME

        scheme = request.httprequest.cookies.get("color_scheme")
        if scheme not in VALID_COLOR_SCHEMES:
            scheme = request.httprequest.headers.get("Sec-CH-Prefers-Color-Scheme")
            scheme = (scheme or "").strip().strip('"').lower()
        if scheme in VALID_COLOR_SCHEMES:
            return scheme
        return super().color_scheme()

    def session_info(self):
        info = super().session_info()
        info["color_scheme"] = self.color_scheme()
        return info

    @classmethod
    def _post_dispatch(cls, response):
        super()._post_dispatch(response)
        if response is not None:
            # Brand internal redirects (/ -> /odoo, login/logout, database
            # selector, ...) so the address bar never falls back to /odoo.
            # Only relative locations are rewritten: external redirects must
            # keep their own /odoo path.
            location = response.headers.get("Location")
            if location:
                parts = urlsplit(location)
                if (
                    not parts.scheme
                    and not parts.netloc
                    and (parts.path == "/odoo" or parts.path.startswith("/odoo/"))
                ):
                    response.headers["Location"] = urlunsplit(
                        parts._replace(path="/cyllo" + parts.path[len("/odoo"):])
                    )
            response.headers.add("Vary", "Sec-CH-Prefers-Color-Scheme")
            response.headers.add("Accept-CH", "Sec-CH-Prefers-Color-Scheme")
