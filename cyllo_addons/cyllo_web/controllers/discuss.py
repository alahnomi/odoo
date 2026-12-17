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
from odoo import http
from odoo.http import request
from odoo.addons.mail.tools.discuss import Store


class CylloDiscussController(http.Controller):

    @http.route("/cyllo_web/discuss/threads", type="jsonrpc", auth="user")
    def discuss_threads(self):
        """Threads of all channels the current user takes part in.

        The Cyllo sidebar is a flat list, so its "Thread" filter needs every
        thread at once instead of loading them channel by channel as the
        stock Discuss sidebar does when a channel is expanded.
        """
        partner = request.env.user.partner_id
        followed_channels = request.env["discuss.channel"].search(
            [
                ("channel_type", "in", ("channel", "group")),
                ("parent_channel_id", "=", False),
                ("channel_member_ids.partner_id", "in", partner.ids),
            ]
        )
        threads = request.env["discuss.channel"].search(
            [
                ("parent_channel_id", "!=", False),
                "|",
                ("parent_channel_id", "in", followed_channels.ids),
                ("channel_member_ids.partner_id", "in", partner.ids),
            ],
            order="id desc",
        )
        store = Store()
        store.add(threads).add(threads._get_last_messages())
        return {
            "store_data": store.get_result(),
            "thread_ids": threads.ids,
        }
