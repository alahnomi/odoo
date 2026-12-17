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
from odoo import fields, models


class LoginUserDetail(models.Model):

    _name = 'login.user.detail'
    _description = 'Login Details'
    _order = 'date_time desc, id desc'
    _rec_name = 'name'

    name = fields.Char(string="User Name")
    date_time = fields.Datetime(
        string="Login Date And Time",
        default=fields.Datetime.now,
    )
    ip_address = fields.Char(string="IP Address")
    res_user_id = fields.Integer(string="User Id")
