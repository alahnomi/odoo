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
"""Tests for the catch_me_up agent tool — it must delegate to
cyllo.ai.briefing.get_catch_me_up with exactly the arguments it was given."""
from odoo.tests.common import TransactionCase

from odoo.addons.cyllo_ai.core.tools.base import ToolContext
from odoo.addons.cyllo_ai.core.tools.builtins import DEFAULT_TOOL_CLASSES
from odoo.addons.cyllo_ai.core.tools.catch_me_up import CatchMeUpTool


class TestCatchMeUpTool(TransactionCase):

    def setUp(self):
        super().setUp()
        self.tool = CatchMeUpTool()
        self.ctx = ToolContext(env=self.env)
        self.partner = self.env['res.partner'].create({'name': 'Catch Me Up Co'})

    def test_registered_in_the_default_belt(self):
        self.assertIn(CatchMeUpTool, DEFAULT_TOOL_CLASSES)
        self.assertEqual(self.tool.name, "catch_me_up")
        self.assertTrue(self.tool.is_read_only)

    def test_run_delegates_to_the_briefing_model_record_mode(self):
        out = self.tool.run(self.ctx, res_model='res.partner', res_id=self.partner.id)
        expected = self.env['cyllo.ai.briefing'].get_catch_me_up(
            'res.partner', res_id=self.partner.id)
        self.assertEqual(out['title'], expected['title'])
        self.assertEqual(out['mode'], 'record')

    def test_run_delegates_to_the_briefing_model_list_mode(self):
        out = self.tool.run(self.ctx, res_model='sale.order', domain=[])
        self.assertEqual(out['mode'], 'list')
        self.assertIn('total', out)
