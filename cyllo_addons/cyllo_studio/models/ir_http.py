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

class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def color_scheme(self):
        """Match the Odoo 17 Studio behaviour in dark mode.

        The Studio shell stays dark/green, but the editing canvas must use
        the light asset bundle so lists, forms and reports stay readable
        inside Studio. Outside Studio the normal backend keeps the user's
        own dark/light preference (resolved by cyllo_web).
        """
        if request.session.get("studio") == "1":
            return "light"
        return super().color_scheme()

    def session_info(self):
        """Publish the server-side Studio flag to the web client.

        Studio is enabled in the session, not only by the `?studio=1` query
        string. Odoo 19's PWA service worker (and some full-page navigations)
        can reload the web client without that query string while the session
        still has Studio enabled. In that case the Studio wrapper is rendered,
        but `isStudioMode()` sees no query flag and compiles the form with the
        normal side-chatter layout. Exposing the session flag lets the client
        keep using the Studio layout after those reloads.
        """
        info = super().session_info()
        info["studio"] = request.session.get("studio") == "1"
        env = getattr(request, "env", None)
        info["cyllo_launchpad_background"] = False
        if env:
            company = env.company
            if company:
                info["cyllo_launchpad_background"] = bool(
                    env["ir.attachment"].sudo().search_count(
                        [
                            ("res_model", "=", "res.company"),
                            ("res_id", "=", company.id),
                            ("res_field", "=", "cyllo_launchpad_background"),
                        ],
                        limit=1,
                    )
                )
        return info

    @classmethod
    def _handle_debug(cls):
        """Override to handle 'studio' mode in debug session."""
        super()._handle_debug()
        # Like core's own _handle_debug, act ONLY on an explicit parameter --
        # this runs on every single request. Stored as '1' or None so the flag
        # has exactly two states wherever it is read (see controllers/home.py).
        studio = request.httprequest.args.get('studio')
        if studio is not None:
            if not request.session.uid or not request.env['res.users'].sudo().browse(request.session.uid).has_group('cyllo_studio.group_cyllo_studio_user'):
                studio = '0'
            request.session['studio'] = '1' if studio == '1' else None