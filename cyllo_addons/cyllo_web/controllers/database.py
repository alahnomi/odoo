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
from lxml import html

import odoo
import odoo.modules.db
from odoo.http import request
from odoo.tools.misc import file_open
from odoo.addons.base.models.ir_qweb import render as qweb_render
from odoo.addons.web.controllers import database as web_database


def _render_cyllo_template(**d):
    d.setdefault('manage', True)
    d['insecure'] = odoo.tools.config.verify_admin_password('admin')
    d['list_db'] = odoo.tools.config['list_db']
    d['langs'] = web_database.scan_languages()
    d['countries'] = web_database.list_countries()
    d['pattern'] = odoo.modules.db.DB_NAME_RE.pattern
    try:
        d['databases'] = web_database.db_list()
        d['incompatible_databases'] = web_database.list_db_incompatible(d['databases'])
    except odoo.exceptions.AccessDenied:
        d['databases'] = [request.db] if request.db else []
    templates = {}
    with file_open("cyllo_web/static/src/public/database_manager.qweb.html", "r") as fd:
        templates['database_manager'] = fd.read()
    with file_open("cyllo_web/static/src/public/database_manager.master_input.qweb.html", "r") as fd:
        templates['master_input'] = fd.read()
    with file_open("cyllo_web/static/src/public/database_manager.create_form.qweb.html", "r") as fd:
        templates['create_form'] = fd.read()

    def load(template_name):
        fromstring = html.document_fromstring if template_name == 'database_manager' else html.fragment_fromstring
        return (fromstring(templates[template_name]), template_name)

    return qweb_render('database_manager', d, load)


# Odoo's database routes call this module-level helper directly; they do not
# dispatch through a controller method that can be overridden by inheritance.
# Replace it so both the manager and database operation errors use Cyllo UI.
web_database._render_template = _render_cyllo_template
