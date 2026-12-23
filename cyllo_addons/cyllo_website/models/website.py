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
from odoo import fields, models, tools
from odoo.tools import BinaryBytes


class Website(models.Model):
    """Use the Cyllo favicon for websites created after installation."""

    _inherit = 'website'

    def _default_favicon(self):
        with tools.file_open('cyllo_website/static/img/cyllo-favicon.ico', 'rb') as favicon:
            return BinaryBytes(favicon.read(), filename='favicon.ico')

    favicon = fields.Binary(
        string="Website Favicon",
        default=_default_favicon,
        help="This field holds the image used to display a favicon on the website.",
    )
