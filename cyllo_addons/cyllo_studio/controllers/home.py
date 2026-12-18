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
from odoo import http
from odoo.http import request

from odoo.addons.web.controllers.home import Home

class ExtendedHome(Home):

    # Re-declaring @http.route on an overridden controller method REPLACES the
    # parent's route list, it does not extend it. In 17 core registered
    # web_client on '/web' alone, so overriding with '/web' was harmless. Odoo 19
    # registers it on FOUR paths (addons/web/controllers/home.py:46), so the old
    # single-path override silently deleted /odoo, /odoo/<subpath> and
    # /scoped_app/<subpath> -- which is why /odoo 404s once this module is
    # installed. The list below must stay in sync with core's, and `readonly`
    # has to be carried over too.
    @http.route(
        ['/web', '/odoo', '/odoo/<path:subpath>', '/scoped_app/<path:subpath>',
         # Cyllo-branded backend path. /odoo stays registered so that deep links,
         # bookmarks and core's own redirects keep working.
         '/cyllo', '/cyllo/<path:subpath>'],
        type='http', auth="none", readonly=Home._web_client_readonly,
    )
    def web_client(self, s_action=None, **kw):
        """
            Overrides the default web client route to handle the 'studio' query parameter.

            This method checks for the 'studio' parameter in the URL and, if present, verifies if the user belongs to
            the 'base.group_erp_manager' group before enabling or disabling studio mode in the user's session.

            Parameters:
                s_action (str, optional): The ID of the action to execute. Defaults to None.
                **kw (dict): Additional keyword arguments.

            Returns:
                http.Response: The response from the parent class's `web_client` method.
            """
        # Only an EXPLICIT ?studio= may change the flag.
        #
        # This used to read `args.get('studio', '0')`, so a webclient page load
        # without the parameter meant "leave Studio". Odoo 19 registers a PWA
        # service worker (web/static/src/service_worker.js) whose install
        # handler fetches '/odoo' and '/odoo/offline' -- no query string -- on
        # every boot. Those land here about a second AFTER Studio was entered
        # and reset the flag, so the session silently left Studio while the
        # browser kept the Studio bundle it had already been served.
        # Everything server-side that keys off session['studio'] then reverted:
        # most visibly get_view() stopped stripping js_class, so any view
        # carrying one (sale.order's quotation list/kanban, and ~100 more in
        # core) rendered with its own registered renderer instead of Cyllo's
        # editable one -- no header click, no side panel. Views without a
        # js_class were unaffected, which is why only some apps looked broken.
        studio = request.httprequest.args.get('studio')
        if studio is not None:
            if not request.session.uid or not request.env['res.users'].sudo().browse(request.session.uid).has_group('cyllo_studio.group_cyllo_studio_user'):
                studio = '0'
            request.session['studio'] = '1' if studio == '1' else None

        return super().web_client(s_action=s_action, **kw)
