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
"""Browser test: the composer's hint, buttons and screen-context chip use
Remix Icons, the chip is as tall as the agent button, and the skill form
previews the icon typed in its Icon field."""
from odoo.tests import HttpCase, tagged

SCRIPT = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    async function waitFor(check, label, timeout = 20000) {
        const start = Date.now();
        while (Date.now() - start < timeout) {
            const value = check();
            if (value) { return value; }
            await sleep(100);
        }
        throw new Error("Timed out waiting for: " + label);
    }
    const $ = (selector) => document.querySelector(selector);
    const env = odoo.__WOWL_DEBUG__.root.env;
    await env.services.action.doAction({
        type: "ir.actions.act_window", name: "Orders", res_model: "sale.order",
        views: [[false, "list"], [false, "form"]],
    });
    await waitFor(() => $(".o_list_view .o_data_row") || $(".o_list_view"), "the list");
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_minimized"), "minimized chat");
    if ($(".cy_ai_toggle_icon")) { throw new Error("The floating owl launcher is still shown on desktop"); }
    const owl = await waitFor(() => $(".o_menu_systray .cy_ai_systray_owl"), "navbar owl");
    owl.click();
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_maximized .cy_ai_chat_input_editable"), "composer");

    const hint = await waitFor(() => $(".cy_ai_placeholder"), "placeholder overlay");
    if (!hint.querySelector(".ri-sparkling-2-line") || !hint.querySelector(".ri-tools-line")) {
        throw new Error("Placeholder has no Remix icons: " + hint.innerHTML);
    }
    if (/[\\u2728\\ud83d]/.test(hint.textContent)) { throw new Error("Placeholder still has an emoji"); }
    if (!$(".cy_ai_add_btn .ri-add-large-line")) { throw new Error("Add button is not ri-add-large-line"); }

    const chip = await waitFor(() => $(".cy_ai_context_chip"), "context chip");
    const agent = $(".cy_ai_agent_btn");
    if (agent && Math.abs(agent.getBoundingClientRect().height - chip.getBoundingClientRect().height) > 1) {
        throw new Error("Agent button and context chip heights differ: "
            + agent.getBoundingClientRect().height + " vs " + chip.getBoundingClientRect().height);
    }

    await env.services.action.doAction({
        type: "ir.actions.act_window", res_model: "cyllo.ai.skill", views: [[false, "form"]], target: "current",
    });
    const input = await waitFor(() => $(".o_cy_ai_icon_field input"), "icon field");
    if (!$(".o_cy_ai_icon_preview .ri-flashlight-line")) { throw new Error("Default icon not previewed"); }
    input.value = "bank";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await waitFor(() => $(".o_cy_ai_icon_preview .ri-bank-line"), "typed icon preview");
    console.log("test successful");
})().catch((error) => { console.error(error.message || error); });
"""


@tagged('post_install', '-at_install', 'cyllo_ai_composer_icons')
class TestComposerIconsUI(HttpCase):

    def test_composer_and_skill_icon(self):
        self.env['cyllo.ai.config'].search([]).write({'is_active': False})
        self.env['cyllo.ai.config'].create({
            'name': 'UI test', 'is_active': True, 'provider': 'OpenRouter',
            'api_key': 'test-key', 'openrouter_model': 'test/model',
        })
        self.browser_js('/web', SCRIPT, ready='odoo.isReady', login='admin', timeout=180)
