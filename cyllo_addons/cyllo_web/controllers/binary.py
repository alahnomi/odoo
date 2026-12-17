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
import logging

import odoo
from odoo import api, http
from odoo.http import request
from odoo.http.stream import Stream
from odoo.tools import SQL, file_path
from odoo.addons.web.controllers.binary import Binary

_logger = logging.getLogger(__name__)


class Binary(Binary):
    @http.route([
        '/web/binary/company_logo',
        '/logo',
        '/logo.png',
    ], type='http', auth="none", cors="*")
    def company_logo(self, dbname=None, **kw):
        imgname = 'logo'
        imgext = '.png'
        dbname = request.db

        if not dbname:
            response = Stream.from_path(file_path('cyllo_web/static/src/img/cyllo_logo.svg')).get_response()
        else:
            try:
                # ``logo_web`` is stored as an attachment (not as a column of
                # res_company) since Odoo 20, like every other Binary field.
                attachment = request.env(user=request.session.uid or api.SUPERUSER_ID, su=True)['ir.attachment']
                if company_id := kw.get('company'):
                    company_ids = [int(company_id)]
                else:
                    company_ids = attachment.env.user._as_query(ordered=False).subselect(SQL('company_id'))
                attachment = attachment.search_fetch([
                    ('res_model', '=', 'res.company'),
                    ('res_field', '=', 'logo_web'),
                    ('res_id', 'in', company_ids),
                ], limit=1)
                if attachment:
                    stream = attachment._to_http_stream()
                    imgext = '.' + (attachment.mimetype or 'image/png').split('/')[1]
                    if imgext == '.svg+xml':
                        imgext = '.svg'
                    stream.download_name = imgname + imgext
                    stream.public = True
                    response = stream.get_response()
                else:
                    response = Stream.from_path(file_path('cyllo_web/static/src/img/cyllo_logo.svg')).get_response()
            except Exception:
                _logger.warning("While retrieving the company logo, using the Odoo logo instead", exc_info=True)
                response = Stream.from_path(file_path(f'web/static/img/{imgname}{imgext}')).get_response()

        return response
