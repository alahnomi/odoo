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
"""
Contribute analytics tools to the Cyllo AI assistant via its tool seam.

Inheriting ``chatbot.agent`` and overriding ``_ai_tool_classes`` is the entire
integration — no changes to cyllo_ai are required.
"""
import dataclasses
import inspect

from odoo import models

from odoo.addons.cyllo_ai_analytics.core.tools import (
    RenderChartSourceTool,
    RecommendChartTool,
    SuggestSheetChartsTool,
    EditCurrentChartTool,
    OpenQuickDashboardTool,
    EditQuickDashboardTool,
    EditLiveDashboardTool,
    WritePresetFormulaTool,
)


class ChatbotAgent(models.AbstractModel):
    _inherit = "chatbot.agent"

    def _ai_tool_classes(self, profile):
        """Append the analytics tools to the assistant's belt, and swap the
        built-in ``render_chart`` for one that takes the chart's data source
        when ``cyllo_ai`` has not got that argument itself."""
        tools = [
            RenderChartSourceTool
            if t.name == "render_chart" and "source" not in t.input_schema["properties"]
            else t
            for t in super()._ai_tool_classes(profile)
        ]
        return tools + [
            RecommendChartTool,
            SuggestSheetChartsTool,
            EditCurrentChartTool,
            OpenQuickDashboardTool,
            EditQuickDashboardTool,
            EditLiveDashboardTool,
            WritePresetFormulaTool,
        ]

    def _orchestrator(self, ui_context=None, session_id=None):
        """While the preset dialog's AI helper is in use, add its context and
        formula rules to the system prompt for this turn."""
        orchestrator = super()._orchestrator(ui_context, session_id)
        tools = self.env["cyllo.ai.analytics.tools"]
        preset = tools._preset_context(ui_context)
        if preset:
            orchestrator.profile = dataclasses.replace(
                orchestrator.profile,
                system_prompt=(orchestrator.profile.system_prompt + "\n\n"
                               + tools._preset_prompt(preset)))
        return orchestrator

class ChatbotTools(models.AbstractModel):
    _inherit = "chatbot.tools"

    def render_chart(self, chart_type="bar", title="", categories=None,
                     series=None, source=None, user_asked_for_chart=False):
        """Draw the chart and, when its data source is a valid one, attach it as
        ``cyllo_source`` so the chat chart can be saved to Cyllo Analytics.

        A ``cyllo_ai`` whose ``render_chart`` already takes the source and the
        chart-intent flag is called with both; an older one is called with the
        four chart arguments and the source is attached here.
        """
        base = super().render_chart
        if "source" in inspect.signature(base).parameters:
            return base(chart_type, title, categories, series, source,
                        user_asked_for_chart)
        rendered = base(chart_type, title, categories, series)
        config = rendered.get("chart_config") if isinstance(rendered, dict) else None
        chart_source = self._chart_source(source)
        if config and chart_source:
            config["cyllo_source"] = dict(
                chart_source, chart_type=(chart_type or "bar").lower())
        return rendered

    def _valid_chart_source(self, source):
        """The ``{model, group_by, measure, dashboard_name}`` a chart was built
        from when it names one stored group-by field and one stored number,
        else None."""
        if not isinstance(source, dict):
            return None
        model = source.get("model")
        if not model or model not in self.env:
            return None
        flds = self.env[model]._fields
        group_by = (source.get("group_by") or "").split(":")[0]
        measure = source.get("measure") or ""
        gb, ms = flds.get(group_by), flds.get(measure)
        if not (gb and gb.store and ms and ms.store
                and ms.type in ("integer", "float", "monetary")):
            return None
        return {"model": model, "group_by": group_by, "measure": measure,
                "dashboard_name": (source.get("dashboard_name") or "").strip()}

    def _chart_source(self, source):
        """Keep the date granularity of the chart's group-by (``date_order:month``
        -> ``month``) so a chat chart saved to Analytics groups the same way."""
        parent = getattr(super(), "_chart_source", None)
        res = parent(source) if parent else self._valid_chart_source(source)
        if res and isinstance(source, dict):
            granularity = (source.get("group_by") or "").partition(":")[2]
            if granularity:
                res["granularity"] = granularity
        return res
