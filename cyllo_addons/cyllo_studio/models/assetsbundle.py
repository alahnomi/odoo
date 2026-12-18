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
from odoo.addons.base.models.assetsbundle import AssetsBundle
from odoo.http import request

TRACKED_BUNDLES = [
    'web.assets_web',
    # cyllo_web replaces core's web.assets_web_dark with this bundle (xpath on
    # web.webclient_bootstrap) to serve dark mode. It pulls in
    # cyllo_studio.assets_backend the same way web.assets_web does, so it must
    # be stripped the same way -- otherwise every dark-mode page (Studio or
    # not, Studio *session* or not) permanently loads the ~330KB Studio editor
    # stylesheet on top of the real page, which is what was mangling the
    # NavBar app-menu dropdowns in dark mode only.
    'cyllo_web.assets_backend_dark',
]

_orig_assetsbundle_init = AssetsBundle.__init__


def __init__(self, name, files, external_assets=(), env=None, css=True, js=True,
             binary=False, debug_assets=False, rtl=False, assets_params=None, autoprefix=False):
    active_env = request.env if env is None else env
    # `request` is an unbound LocalProxy outside an HTTP request (shell, cron,
    # PDF rendering). Guard on the proxy's truthiness before reading session.
    session = getattr(request, 'session', None) if request else None
    studio = (session.get('studio') if session else None)
    is_pdf = active_env.context.get('report_type') == 'pdf'
    studio_mode = studio == '1' and name in TRACKED_BUNDLES and not is_pdf
    # Strip studio-only assets from TRACKED_BUNDLES outside Studio mode so they
    # do not bloat or conflict with the normal backend bundle.
    strip_studio_files = name in TRACKED_BUNDLES and not studio_mode
    if strip_studio_files:
        ir_asset = active_env['ir.asset']
        asset_params = ir_asset._get_asset_params()
        asset_paths = {asset[0] for asset in ir_asset._get_asset_paths('cyllo_studio.assets_backend', asset_params)}
        files = [f for f in files if f['url'] not in asset_paths]

    _orig_assetsbundle_init(
        self, name, files, external_assets=external_assets, env=env, css=css, js=js,
        binary=binary, debug_assets=debug_assets, rtl=rtl, assets_params=assets_params, autoprefix=autoprefix,
    )


AssetsBundle.__init__ = __init__
