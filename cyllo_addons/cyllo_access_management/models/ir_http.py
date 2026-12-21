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
import re
from odoo import models
from odoo.exceptions import AccessDenied
from odoo.http import request
from odoo.http.session import logout


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _authenticate(cls, endpoint):
        """
        Force immediate logout if the user's login is blocked.
        This occurs on every request that requires authentication.
        """
        super()._authenticate(endpoint)

        if request.session.uid and endpoint.routing.get('auth') != 'none':
            try:
                user = request.env.user.sudo()
                if hasattr(user, '_check_profile_management'):
                    user._check_profile_management()
            except AccessDenied:
                logout(request.session, keep_db=True)

    @classmethod
    def _handle_debug(cls):
        """Disable debug mode based on profile management restrictions."""
        super()._handle_debug()
        if not getattr(request.session, 'debug', False):
            return
        if not request.db or not getattr(request.session, 'uid', False):
            return
        try:
            cids_raw = (request.httprequest.args.get('cids')
                        or request.httprequest.cookies.get('cids'))
            active_company_ids = []
            if cids_raw:
                try:
                    for part in re.split(r'[,-]', str(cids_raw)):
                        if part.strip().isdigit():
                            active_company_ids.append(int(part.strip()))
                except Exception:
                    pass

            env = request.env
            user = env['res.users'].sudo().browse(request.session.uid)
            if not active_company_ids:
                active_company_ids = [user.company_id.id]
            if user.profile_ids:
                access_mgmt = env['profile.management'].sudo().search([
                    ('profile_ids', 'in', user.profile_ids.ids),
                    ('is_activated', '=', True),
                    ('disable_debug_mode', '=', True),
                    "|",
                    ('company_ids', '=', False),
                    ('company_ids', 'in', active_company_ids)
                ], limit=1)
                if access_mgmt:
                    request.session.debug = ""
                    request.session['debug_denied'] = True   # Session has __slots__: no new attributes
        except Exception:
            pass

    def session_info(self):
        """Add the debug_denied flag to session_info."""
        res = super().session_info()
        if hasattr(request, 'session'):
            res['debug_denied'] = bool(request.session.pop('debug_denied', False))
        return res
