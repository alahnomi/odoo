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
"""
Chatbot agent entry point (thin).

This AbstractModel is the Odoo-idiomatic boundary the controller calls into
(``request.env['chatbot.agent']``). It does no heavy lifting — it delegates to
the framework-free engine in ``core/``, passing ``self.env`` in.
"""
from odoo import models

from odoo.addons.cyllo_ai.core.tools.documents import DocumentSummaryTool, SearchDocumentsTool
from odoo.addons.cyllo_ai.core.orchestrator import Orchestrator
from odoo.addons.cyllo_ai.core.profiles import resolve_profile
from odoo.addons.cyllo_ai.core.tools.builtins import (
    DEFAULT_TOOL_CLASSES,
    build_registry_from,
)


class ChatbotAgent(models.AbstractModel):
    _name = "chatbot.agent"
    _description = "Chatbot Agent"

    # -- tool seam ----------------------------------------------------------
    # These two methods are the extension point: another module inherits
    # chatbot.agent and overrides _ai_tool_classes to contribute tools, without
    # editing cyllo_ai. Example:
    #
    #     def _ai_tool_classes(self, profile):
    #         return super()._ai_tool_classes(profile) + [RecommendChartTool]

    def _ai_tool_classes(self, profile):
        """Return the Tool classes available for ``profile`` (a list).

        Base = the built-in belt. Override to append module tools. ``profile``
        is passed so contributions can be scoped per profile later.
        """
        return list(DEFAULT_TOOL_CLASSES) + [DocumentSummaryTool, SearchDocumentsTool]

    def _ai_build_registry(self, profile, ui_context=None, agent=None):
        """Assemble the per-turn ToolRegistry from :meth:`_ai_tool_classes`,
        narrowed to the tools ``agent`` and the user may use, and to
        read-only tools if any skill selected for this turn
        (``ui_context['skill_ids']``) has ``tool_mode == 'read_only'``."""
        registry = build_registry_from(self._ai_tool_classes(profile))
        skills = self.env['cyllo.ai.skill']._selectable_for_turn(
            (ui_context or {}).get('skill_ids'))
        agent = agent if agent is not None else self.env['cyllo.ai.agent']
        allowed = agent._allowed_tool_names(registry.tools(), skills)
        registry = registry.subset(lambda tool: tool.name in allowed)
        if any(skill.tool_mode == 'read_only' for skill in skills):
            registry = registry.subset(lambda tool: tool.is_read_only)
        return registry

    def _orchestrator(self, ui_context=None, session_id=None):
        """Build an Orchestrator for this turn — profile resolved
        deterministically from the (untrusted) client ui_context hint, and
        the agent from the session (see cyllo.ai.agent._resolve_for_session)."""
        ui = ui_context if isinstance(ui_context, dict) else {}
        agent = self.env['cyllo.ai.agent']._resolve_for_session(
            session_id, ui.get('agent_id'))
        env = self.with_context(**self._agent_context(agent)).env
        profile = resolve_profile(env, ui_context)
        registry = self.with_env(env)._ai_build_registry(profile, ui_context, agent=agent)
        return Orchestrator(env, profile=profile, ui_context=ui_context,
                            registry=registry)

    def _agent_context(self, agent):
        """Context keys the engine reads for ``agent``: its id (skills,
        instructions) and its model override when it fits the active provider."""
        if not agent:
            return {}
        ctx = {'cyllo_ai_agent_id': agent.id}
        llm = agent.sudo().llm_model_id
        if llm:
            provider = self.env['cyllo.ai.config'].sudo()._get_config()['provider']
            if llm.wrapper == provider:
                ctx['cyllo_ai_llm_model'] = llm.name
        return ctx

    def _access_blocked_message(self, ui_context, session_id):
        """Reply telling the user which picked agent/skill/tool they may not
        use (see cyllo.ai.agent._selection_problems), or ``False``."""
        return self.env['cyllo.ai.agent']._selection_problems_message(ui_context, session_id)

    def process_query(self, text, session_id, company_ids=None, interrupted=False,
                      ui_context=None):
        """Process one user turn. Returns ``{response, last_message}``."""
        blocked = self._access_blocked_message(ui_context, session_id)
        if blocked:
            return {'response': 'none', 'last_message': blocked}
        return self._orchestrator(ui_context, session_id).run(
            text, session_id, company_ids=company_ids, interrupted=interrupted
        )

    def process_query_stream(self, text, session_id, company_ids=None, interrupted=False,
                             ui_context=None):
        """Stream one user turn as typed events (generator). See Orchestrator.run_stream."""
        blocked = self._access_blocked_message(ui_context, session_id)
        if blocked:
            yield {'type': 'delta', 'text': blocked}
            yield {'type': 'done', 'last_message': blocked}
            return
        yield from self._orchestrator(ui_context, session_id).run_stream(
            text, session_id, company_ids=company_ids, interrupted=interrupted
        )
