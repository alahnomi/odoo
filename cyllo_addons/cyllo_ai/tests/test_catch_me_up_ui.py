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
"""Browser test: the "Catch me up" nudges follow in-app navigation (no page
reload) — shown on a supported form view, gone on any other view."""
from odoo.tests import HttpCase, tagged

NAVIGATION_SCRIPT = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    async function waitFor(check, label, timeout = 20000) {
        const start = Date.now();
        while (Date.now() - start < timeout) {
            if (check()) {
                return;
            }
            await sleep(100);
        }
        throw new Error("Timed out waiting for: " + label);
    }
    const $ = (selector) => document.querySelector(selector);
    const launcherNudge = () => $(".cy_ai_chatbot_modal.cy_ai_minimized .cy_ai_cmu_nudge");
    const headerAnchor = () => $(".cy_ai_chatbot_modal.cy_ai_maximized .cy_ai_cmu_anchor");
    const onList = () => $(".o_list_view") && !$(".o_form_view");
    function clickBreadcrumb() {
        const link = $(".o_control_panel .breadcrumb-item a")
            || $(".o_back_button a") || $(".breadcrumb a");
        if (!link) {
            throw new Error("No breadcrumb link found");
        }
        link.click();
    }
    const env = odoo.__WOWL_DEBUG__.root.env;

    await env.services.action.doAction({
        type: "ir.actions.act_window", name: "Orders", res_model: "sale.order",
        views: [[false, "list"], [false, "form"]],
    });
    await waitFor(() => onList() && $(".o_data_row"), "the order list");
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_minimized"), "the AI launcher");
    await waitFor(launcherNudge, "launcher nudge on the supported list");
    // The bubble fades away by itself after a few seconds and stays away.
    await waitFor(() => !launcherNudge(), "the list nudge to fade away", 15000);

    $(".o_data_row .o_data_cell").click();
    await waitFor(() => $(".o_form_view"), "the order form");
    await waitFor(launcherNudge, "launcher nudge on the form (no reload)");

    clickBreadcrumb();
    await waitFor(onList, "back on the list");
    await waitFor(launcherNudge, "launcher nudge again on the list (new screen)");

    $(".o_data_row .o_data_cell").click();
    await waitFor(() => $(".o_form_view"), "the order form again");
    await waitFor(launcherNudge, "launcher nudge on the form again");

    const nudge = launcherNudge();
    const owlRect = $(".o_menu_systray .cy_ai_systray_owl").getBoundingClientRect();
    const nudgeRect = nudge.getBoundingClientRect();
    if (nudgeRect.right > owlRect.left + 1 || Math.abs((nudgeRect.top + nudgeRect.bottom) / 2
        - (owlRect.top + owlRect.bottom) / 2) > 12) {
        throw new Error("The nudge is not left of the navbar owl");
    }
    $(".o_menu_systray .cy_ai_systray_owl").click();
    await waitFor(headerAnchor, "header Catch me up icon with the chat open");
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_maximized .cy_ai_header_nudge"),
        "header 'Click to get a summary' bubble");

    clickBreadcrumb();
    await waitFor(onList, "back on the list with the chat open");
    await sleep(800);
    if (headerAnchor()) {
        throw new Error("Header Catch me up icon stayed after leaving the form");
    }
    console.log("test successful");
})().catch((error) => console.error(error.message || error));
"""


# Shared helpers for the scripts below. The chat's streaming request is
# answered locally, and its body recorded, so no LLM is needed.
COMMON_JS = """
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    async function waitFor(check, label, timeout = 20000) {
        const start = Date.now();
        while (Date.now() - start < timeout) {
            const value = check();
            if (value) {
                return value;
            }
            await sleep(100);
        }
        throw new Error("Timed out waiting for: " + label);
    }
    const $ = (selector) => document.querySelector(selector);
    const env = odoo.__WOWL_DEBUG__.root.env;
    const sent = [];
    const realFetch = window.fetch.bind(window);
    window.fetch = (url, options) => {
        if (String(url).includes("/chatbot/query/stream")) {
            sent.push(JSON.parse(options.body));
            const body = 'data: {"type": "delta", "text": "Briefing ready"}\\n\\n'
                + 'data: {"type": "done", "last_message": "Briefing ready"}\\n\\n';
            return Promise.resolve(new Response(body, {
                status: 200, headers: { "Content-Type": "text/event-stream" },
            }));
        }
        return realFetch(url, options);
    };
    async function clickListCatchMeUp() {
        const button = await waitFor(() => $(".o_control_panel .cy_ai_cmu_list_button"),
            "Catch me up button beside Split View");
        const split = $(".o_control_panel .o_list_split_toggle");
        if (split && split.nextElementSibling !== button) {
            throw new Error("Catch me up button is not right after Split View");
        }
        button.click();
        await waitFor(() => sent.length, "chat request from the list button");
        return sent.pop();
    }
    async function clickCogCatchMeUp(label) {
        const cog = await waitFor(() => $(".o_control_panel .o_cp_action_menus button"), "cog menu on " + label);
        cog.click();
        const item = await waitFor(() => $(".cy_ai_cmu_item"), "Catch me up item on " + label);
        item.click();
        await waitFor(() => sent.length, "chat request from the " + label + " cog item");
        return sent.pop();
    }
"""

COG_MENU_SCRIPT = """
(async () => {
""" + COMMON_JS + """
    await env.services.action.doAction({
        type: "ir.actions.act_window", name: "Orders", res_model: "sale.order",
        domain: [["partner_id", "=", CMU_PARTNER_ID]],
        views: [[false, "list"], [false, "form"]],
    });
    await waitFor(() => $(".o_list_view .o_data_row"), "the order list");
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_minimized"), "the AI launcher");
    if ($(".o_control_panel .o_cp_action_menus .cy_ai_cmu_item")) {
        throw new Error("Unexpected cog item on a list view");
    }
    let request = await clickListCatchMeUp();
    const listHint = request.ui_context && request.ui_context.catch_me_up;
    if (!listHint || listHint.res_model !== "sale.order" || !listHint.domain
            || listHint.domain[0][0] !== "id" || listHint.domain[0][2].length !== 2) {
        throw new Error("Bad list hint: " + JSON.stringify(listHint));
    }
    await waitFor(() => $(".cy_ai_chatbot_modal.cy_ai_maximized"), "chat opened by the list item");
    await waitFor(() => document.body.innerText.includes("Briefing ready"), "the reply in the chat");

    // Layout: the composer stays inside the panel and the conversation scrolls.
    const modal = $(".cy_ai_chatbot_modal.cy_ai_maximized");
    const composer = $(".cy_ai_chatbot_modal .cy_ai_bottom_chatbot");
    const scroller = $(".cy_ai_chatbot_modal .cy_ai_upper_chatbot");
    for (let i = 0; i < 40; i++) {
        const filler = document.createElement("p");
        filler.textContent = "filler line " + i;
        filler.style.height = "40px";
        $(".cy_ai_chatbot_modal .cy_ai_chat_messages").appendChild(filler);
    }
    await sleep(300);
    const panel = modal.getBoundingClientRect();
    const bar = composer.getBoundingClientRect();
    if (bar.bottom > panel.bottom + 1 || bar.top < panel.top) {
        throw new Error("Composer left the panel: " + JSON.stringify([panel.top, panel.bottom, bar.top, bar.bottom]));
    }
    if (scroller.scrollHeight <= scroller.clientHeight) {
        throw new Error("Conversation is not scrollable");
    }
    scroller.scrollTop = 0;
    if (scroller.scrollTop !== 0 || panel.height > window.innerHeight) {
        throw new Error("Unexpected panel size");
    }

    await env.services.action.doAction({
        type: "ir.actions.act_window", res_model: "res.partner",
        res_id: CMU_PARTNER_ID, views: [[false, "form"]],
    });
    await waitFor(() => $(".o_form_view"), "the partner form");
    request = await clickCogCatchMeUp("form");
    const formHint = request.ui_context && request.ui_context.catch_me_up;
    if (!formHint || formHint.res_model !== "res.partner" || formHint.res_id !== CMU_PARTNER_ID) {
        throw new Error("Bad form hint: " + JSON.stringify(formHint));
    }
    console.log("test successful");
})().catch((error) => console.error(error.message || error));
"""

REGISTRY_VIEWS_SCRIPT = """
(async () => {
""" + COMMON_JS + """
    const steps = [
        ["cyllo_ai.action_cyllo_ai_agent", ".o_kanban_record:not(.o_kanban_ghost)"],
        ["cyllo_ai.action_cyllo_ai_skill", ".o_kanban_record:not(.o_kanban_ghost)"],
        ["cyllo_ai.action_cyllo_ai_tool", ".o_data_row .o_data_cell"],
    ];
    for (const [action, recordSelector] of steps) {
        await env.services.action.doAction(action);
        if (action.endsWith("_tool")) {
            // Grouped by module by default: open the first group.
            const group = await waitFor(() => $(".o_group_header"), "tool groups");
            group.click();
        }
        const record = await waitFor(() => $(recordSelector), "a record in " + action);
        record.click();
        await waitFor(() => $(".o_form_view .o_form_sheet"), "the form of " + action);
        for (const tab of document.querySelectorAll(".o_notebook .nav-link")) {
            tab.click();
            await sleep(150);
        }
        await sleep(300);
    }
    console.log("test successful");
})().catch((error) => console.error(error.message || error));
"""


@tagged('post_install', '-at_install')
class TestCatchMeUpUi(HttpCase):

    def test_nudges_follow_in_app_navigation(self):
        self.env['cyllo.ai.config'].search([]).write({'is_active': False})
        self.env['cyllo.ai.config'].create({
            'name': 'UI test', 'is_active': True, 'provider': 'OpenRouter',
            'api_key': 'test-key', 'openrouter_model': 'test/model',
        })
        partner = self.env['res.partner'].create({'name': 'Catch Me Up UI Customer'})
        self.env['sale.order'].create([{'partner_id': partner.id} for _i in range(2)])
        self.browser_js('/web', NAVIGATION_SCRIPT, ready='odoo.isReady',
                        login='admin', timeout=180)

    def _activate_ai(self):
        self.env['cyllo.ai.config'].search([]).write({'is_active': False})
        self.env['cyllo.ai.config'].create({
            'name': 'UI test', 'is_active': True, 'provider': 'OpenRouter',
            'api_key': 'test-key', 'openrouter_model': 'test/model',
        })

    def test_cog_menu_sends_catch_me_up_hint(self):
        """The cog-menu entry on a list and on a form hands its target to the
        chat, which sends it as the catch_me_up hint."""
        self._activate_ai()
        partner = self.env['res.partner'].create({'name': 'Catch Me Up Cog Customer'})
        self.env['sale.order'].create([{'partner_id': partner.id} for _i in range(2)])
        script = COG_MENU_SCRIPT.replace('CMU_PARTNER_ID', str(partner.id))
        self.browser_js('/web', script, ready='odoo.isReady', login='admin', timeout=180)

    def test_registry_views_render(self):
        """Agents, skills and tools: kanban/list, form and every notebook tab
        render without an Owl error."""
        self._activate_ai()
        self.browser_js('/web', REGISTRY_VIEWS_SCRIPT, ready='odoo.isReady',
                        login='admin', timeout=180)
