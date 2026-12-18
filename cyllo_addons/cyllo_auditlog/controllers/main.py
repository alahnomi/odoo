# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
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
from odoo import SUPERUSER_ID, api, fields
from odoo.http import request, route
from odoo.addons.web.controllers.session import Session


class AuditSessionController(Session):
    """Stamp the logout time of the audit session on both logout routes.

    The overrides use a bare ``@route()`` so they inherit the core routing unchanged. Core marks both routes read-only, hence the write is made
    in a transaction of its own instead of on the request's read-only cursor.
    """

    @staticmethod
    def _audit_mark_logout():
        sid = getattr(getattr(request, 'session', None), 'sid', None) if request else None
        if not sid:
            return
        with request.env.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            env['audit.session'].search(
                [('name', '=', sid), ('logout_time', '=', False)]
            ).write({'logout_time': fields.Datetime.now()})

    @route()
    def logout(self, redirect='/odoo'):
        self._audit_mark_logout()
        return super().logout(redirect=redirect)

    @route()
    def destroy(self):
        self._audit_mark_logout()
        return super().destroy()
