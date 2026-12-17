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
"""Conversation previews for the Cyllo Discuss sidebar.

The stock Discuss sidebar only needs channel names and counters. The redesigned
sidebar shows a message preview and a date for every conversation, so the
channel store payload is extended with two light computed values.

The values are only added for the current user (the web client always asks the
store on behalf of the connected user). The client prefers the last message it
already knows about, which keeps previews up to date when new messages arrive
without any additional request.
"""

from odoo import api, fields, models


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    cyllo_last_message_preview = fields.Char(
        string="Last Message Preview",
        compute="_compute_cyllo_last_message",
    )
    cyllo_last_message_dt = fields.Datetime(
        string="Last Message Date",
        compute="_compute_cyllo_last_message",
    )

    @api.depends("message_ids")
    def _compute_cyllo_last_message(self):
        messages_by_channel = {}
        channels = self.filtered("id")
        if channels:
            # Single query for the whole batch: the latest regular message of
            # each channel. `mail.message` is ordered by id desc, so the first
            # row for a channel is the most recent one.
            self.env.cr.execute(
                """
                SELECT DISTINCT ON (res_id) res_id, id
                  FROM mail_message
                 WHERE model = 'discuss.channel'
                   AND res_id IN %s
                   AND message_type != 'user_notification'
                 ORDER BY res_id, id DESC
                """,
                [tuple(channels.ids)],
            )
            message_ids = [message_id for _res_id, message_id in self.env.cr.fetchall()]
            messages = self.env["mail.message"].browse(message_ids)
            messages_by_channel = {message.res_id: message for message in messages}
        for channel in self:
            message = messages_by_channel.get(channel.id)
            channel.cyllo_last_message_preview = message.preview if message else False
            channel.cyllo_last_message_dt = message.date if message else False

    def _store_channel_fields(self, res):
        super()._store_channel_fields(res)
        if res.is_for_current_user():
            res.attr("cyllo_last_message_preview")
            res.attr("cyllo_last_message_dt")
