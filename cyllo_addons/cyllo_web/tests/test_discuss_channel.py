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

from odoo import Command
from odoo.tests import common

from odoo.addons.mail.tools.discuss import Store


class TestDiscussSidebarPreview(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.correspondent = cls.env.ref('base.partner_admin')
        cls.channel = cls.env['discuss.channel'].create({
            'channel_type': 'chat',
            'name': 'Sidebar Preview Chat',
            'channel_member_ids': [
                Command.create({'partner_id': cls.env.user.partner_id.id}),
                Command.create({'partner_id': cls.correspondent.id}),
            ],
        })

    def test_last_message_preview_and_date(self):
        self.channel.message_post(body='First message', message_type='comment')
        self.channel.message_post(body='Latest & greatest', message_type='comment')
        self.channel.invalidate_recordset()
        self.assertEqual(self.channel.cyllo_last_message_preview, 'Latest & greatest')
        self.assertTrue(self.channel.cyllo_last_message_dt)

    def test_preview_is_sent_in_store_for_current_user(self):
        self.channel.message_post(body='Hello sidebar', message_type='comment')
        self.channel.invalidate_recordset()
        store = Store()
        store.add(self.channel, "_store_channel_fields")
        payload = store._build_result()['discuss.channel'][0]
        self.assertEqual(payload['cyllo_last_message_preview'], 'Hello sidebar')
        self.assertTrue(payload['cyllo_last_message_dt'])
