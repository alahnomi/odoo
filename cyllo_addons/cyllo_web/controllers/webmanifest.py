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
import base64
import hashlib
import json

from odoo import http
from odoo.http import request
from odoo.tools import file_open

from odoo.addons.web.controllers.webmanifest import WebManifest


# Cyllo brand colour: the title bar / splash of the installed web app (and of
# the POS window) uses it instead of the Odoo purple (#714B67).
CYLLO_THEME_COLOR = '#9ea600'


class CylloWebManifest(WebManifest):

    def _get_webmanifest(self):
        manifest = super()._get_webmanifest()
        manifest['background_color'] = CYLLO_THEME_COLOR
        manifest['theme_color'] = CYLLO_THEME_COLOR
        return manifest

    @http.route('/web/manifest.scoped_app_manifest', type='http', auth='public', methods=['GET'])
    def scoped_app_manifest(self, app_id, path, app_name=''):
        """The manifest of the scoped apps (POS, ...) with the Cyllo colours."""
        response = super().scoped_app_manifest(app_id, path, app_name=app_name)
        manifest = json.loads(response.get_data(as_text=True))
        manifest['background_color'] = CYLLO_THEME_COLOR
        manifest['theme_color'] = CYLLO_THEME_COLOR
        return request.make_json_response(manifest, {
            'Content-Type': 'application/manifest+json'
        })

    def _icon_path(self):
        return 'cyllo_web/static/src/img/cyllo_offline_icon.png'

    def _get_service_worker_content(self):
        content = super()._get_service_worker_content()
        view = request.env['ir.ui.view'].sudo().search(
            [('key', '=', 'web.webclient_offline')], limit=1)
        icon = file_open(self._icon_path(), 'rb').read()
        digest = hashlib.md5(view.get_combined_arch().encode() + icon).hexdigest()[:12]
        return f'{content}\n// Cyllo offline page: {digest}\n'

    @http.route(['/cyllo/offline', '/odoo/offline'], type='http',
                auth='public', methods=['GET'], readonly=True)
    def offline(self):
        return request.render('web.webclient_offline', {
            'cyllo_icon': base64.b64encode(
                file_open(self._icon_path(), 'rb').read()),
        })
