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
#    (LGPL v3) along with this program.  If not, see
#    <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class IrModel(models.Model):

    _inherit = 'ir.model'

    list_split_view = fields.Boolean(
        string="Split View in List",
        help="Clicking a record in a list view of this model opens its form "
             "in a side pane beside the list instead of navigating away.",
    )

    @api.model
    def get_list_split_view(self, model_name):
        return bool(self.sudo().search(
            [('model', '=', model_name)], limit=1).list_split_view)

    @api.model
    def set_list_split_view(self, model_name, enable):
        self.sudo().search([('model', '=', model_name)]).write(
            {'list_split_view': bool(enable)})
