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

    @classmethod
    def _authenticate(cls, endpoint):
        """
        Capture session on successful authentication/capture for all interactive requests
        if session tracking is enabled, and log the HTTP request.
        """
        res = super()._authenticate(endpoint)
        # NB: use the *session's* user, not request.uid. The page routes that
        # serve the web client (/odoo, /cyllo/...) are auth='none', so request.uid
        # is still empty there even though the user is logged in.
        session_uid = getattr(getattr(request, 'session', None), 'uid', None) if request else None
        http_request = getattr(request, 'httprequest', None) if request else None
        if session_uid and http_request and getattr(request, 'env', None) is not None:
            # Register the session on interactive page loads (the first one after
            # a login or a sid rotation), but NOT on the 20+ concurrent asset/rpc
            # requests that follow: those would all race to create the same row.
            # A page load is recognised by its Accept header, which assets and rpc
            # calls never ask for as html.
            is_page_load = (
                http_request.method == 'GET'
                and 'text/html' in http_request.headers.get('Accept', '')
            )
            if is_page_load:
                env = request.env(user=session_uid)
                if env['audit.rule'].sudo().search_count(
                        [('active', '=', True), ('track_session', '=', True)]):
                    env['audit.session'].sudo().get_or_create_session()
        return res
