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
"""Tests for saving a chat chart to Cyllo Analytics ("Add to Analytics")."""
from odoo.tests.common import TransactionCase

from odoo.addons.cyllo_ai.core.profiles import DEFAULT_PROFILE

SOURCE = {"model": "res.partner", "group_by": "country_id", "measure": "color"}


class TestAddToAnalytics(TransactionCase):

    def setUp(self):
        super().setUp()
        self.chat_tools = self.env["chatbot.tools"]

    def test_chart_carries_its_source_when_valid(self):
        out = self.chat_tools.render_chart(
            "bar", "By country", ["A", "B"], [{"name": "Colour", "data": [1, 2]}],
            SOURCE, True)
        source = out["chart_config"]["cyllo_source"]
        self.assertEqual(source["model"], "res.partner")
        self.assertEqual(source["group_by"], "country_id")
        self.assertEqual(source["measure"], "color")
        self.assertEqual(source["chart_type"], "bar")

    def test_chart_has_no_source_when_it_is_not_valid(self):
        for bad in (None, {"model": "no.such.model", "group_by": "x", "measure": "y"},
                    {"model": "res.partner", "group_by": "name", "measure": "name"}):
            out = self.chat_tools.render_chart(
                "bar", "T", ["A"], [{"data": [1]}], bad, True)
            self.assertNotIn("cyllo_source", out["chart_config"])

    def test_date_granularity_is_kept(self):
        out = self.chat_tools.render_chart(
            "line", "By month", ["Jan", "Feb"], [{"data": [1, 2]}],
            {"model": "res.partner", "group_by": "create_date:month",
             "measure": "color"}, True)
        self.assertEqual(out["chart_config"]["cyllo_source"]["granularity"], "month")

    def test_recommend_chart_passes_the_source(self):
        out = self.env["cyllo.ai.analytics.tools"].recommend_chart(
            [{"name": "Colour", "data": [1, 2, 3]}], ["A", "B", "C"], "By country",
            user_asked_for_chart=True, source=SOURCE)
        self.assertEqual(out["chart_config"]["cyllo_source"]["measure"], "color")

    def test_render_chart_tool_takes_a_source(self):
        reg = self.env["chatbot.agent"]._ai_build_registry(DEFAULT_PROFILE)
        self.assertIn("source", reg.schema("render_chart")["properties"])
        self.assertIn("source", reg.schema("recommend_chart")["properties"])
