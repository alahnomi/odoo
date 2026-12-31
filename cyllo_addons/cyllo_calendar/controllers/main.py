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
from odoo.http import request, route

from odoo.addons.calendar.controllers.main import CalendarController


class CylloCalendarController(CalendarController):
    """The e-mail buttons are plain links (GET), while Odoo 20 only accepts or
    declines on POST so that mail scanners cannot answer by opening a link.
    A GET shows the invitation page, whose buttons send the POST."""

    @route(methods=['GET', 'POST'])
    def accept_meeting(self, token, id, **kwargs):
        if request.httprequest.method == 'GET':
            return self.view_meeting(token, id)
        return super().accept_meeting(token, id, **kwargs)

    @route(methods=['GET', 'POST'])
    def decline_meeting(self, token, id, **kwargs):
        if request.httprequest.method == 'GET':
            return self.view_meeting(token, id)
        return super().decline_meeting(token, id, **kwargs)
