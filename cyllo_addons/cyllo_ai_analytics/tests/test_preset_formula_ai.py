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
"""Tests for writing a preset formula from the chat."""
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TransactionCase

from odoo.addons.cyllo_ai.core.profiles import DEFAULT_PROFILE

FIELDS = [
    {"column": "sale_order.amount_total", "label": "Total", "type": "monetary"},
    {"column": "sale_order.amount_untaxed", "label": "Untaxed", "type": "monetary"},
    {"column": "sale_order.name", "label": "Reference", "type": "char"},
]
UI_CONTEXT = {"preset": {"mode": "create", "calculation_type": "aggregate",
                         "formula": "", "name": "", "fields": FIELDS}}


class TestPresetFormulaAi(TransactionCase):

    def setUp(self):
        super().setUp()
        self.tools = self.env["cyllo.ai.analytics.tools"]
        self.ctx = self.tools._preset_context(UI_CONTEXT)

    def test_context_keeps_numeric_fields_only(self):
        self.assertEqual([f["column"] for f in self.ctx["fields"]],
                         ["sale_order.amount_total", "sale_order.amount_untaxed"])
        self.assertIsNone(self.tools._preset_context({}))
        dirty = self.tools._preset_context({"preset": {
            "formula": "{a}\n<script>", "fields": [], "calculation_type": "x"}})
        self.assertEqual(dirty["formula"], "{a} script")
        self.assertEqual(dirty["calculation_type"], "aggregate")

    def test_good_formulas_pass(self):
        for formula, calc in (("({revenue} - {cost}) / {revenue} * 100", "aggregate"),
                              ("{qty} * {price}", "row"),
                              ("if({qty} > 10, {price} * 0.9, {price})", "row"),
                              ("round({a} / nullif({b}, 0), 2)", "aggregate")):
            names, error = self.tools._check_preset_formula(formula, calc)
            self.assertIsNone(error, formula)
            self.assertTrue(names)

    def test_bad_formulas_are_refused(self):
        for formula, calc in (("", "row"),
                              ("revenue - cost", "row"),
                              ("{revenue} - {cost", "row"),
                              ("{my value} * 2", "row"),
                              ("sum({revenue})", "aggregate"),
                              ("{a} + 'x'", "row"),
                              ("pow({a}, 2)", "row"),
                              ("{a} +* 2", "row")):
            _names, error = self.tools._check_preset_formula(formula, calc)
            self.assertTrue(error, formula)

    def test_preview_runs_the_formula(self):
        formula = "({revenue} - {cost}) / {revenue} * 100"
        names, _error = self.tools._check_preset_formula(formula, "aggregate")
        preview = self.tools._preview_preset_formula(
            formula, names, {"revenue": 1000, "cost": 600})
        self.assertEqual(preview["result"], 40.0)
        zero = self.tools._preview_preset_formula(
            "{a} / {b}", ["a", "b"], {"a": 5, "b": 0})
        self.assertIsNone(zero["result"])

    def test_write_without_dialog_still_gives_the_formula(self):
        out = self.tools.write_preset_formula("{a} * 2", "row")
        self.assertNotIn("apply_edit", out)
        self.assertIn("dialog is not open", out["message"])
        self.assertIn("```\n{a} * 2\n```", out["message"])

    def test_write_returns_formula_mapping_and_preview(self):
        out = self.tools.write_preset_formula(
            "({revenue} - {cost}) / {revenue} * 100", "aggregate", "Margin %",
            "Share of revenue kept after cost.",
            [{"name": "revenue", "field": "sale_order.amount_total", "aggregate": "SUM",
              "sample": 1000},
             {"name": "cost", "field": "no_such.column", "aggregate": "BAD",
              "sample": 600}],
            self.ctx)
        result = out["apply_edit"]["preset_formula"]
        self.assertIn("```\n({revenue} - {cost}) / {revenue} * 100\n```", out["message"])
        self.assertEqual(result["formula"], "({revenue} - {cost}) / {revenue} * 100")
        self.assertEqual(result["preview"]["result"], 40.0)
        by_name = {v["name"]: v for v in result["variables"]}
        self.assertEqual(by_name["revenue"]["column"], "sale_order.amount_total")
        self.assertEqual(by_name["revenue"]["label"], "Total")
        self.assertEqual(by_name["cost"]["column"], "")
        self.assertEqual(by_name["cost"]["aggregate"], "SUM")
        self.assertIn("No field picked for: cost", out["message"])

    def test_row_level_has_no_aggregate(self):
        out = self.tools.write_preset_formula(
            "{qty} * {price}", "row", variables=[{"name": "qty", "aggregate": "SUM"}],
            preset_context=self.ctx)
        self.assertEqual(
            {v["aggregate"] for v in out["apply_edit"]["preset_formula"]["variables"]},
            {""})

    def test_bad_formula_is_not_sent_to_the_dialog(self):
        out = self.tools.write_preset_formula("sum({a})", "aggregate",
                                              preset_context=self.ctx)
        self.assertIn("error", out)
        self.assertNotIn("apply_edit", out)

    def test_prompt_is_added_only_from_the_preset_dialog(self):
        agent = self.env["chatbot.agent"]
        with_preset = agent._orchestrator(UI_CONTEXT).profile.system_prompt
        self.assertIn("<cyllo_preset_formula>", with_preset)
        self.assertIn("sale_order.amount_total: Total", with_preset)
        self.assertNotIn("sale_order.name", with_preset)
        without = agent._orchestrator({}).profile.system_prompt
        self.assertNotIn("<cyllo_preset_formula>", without)

    def test_tool_is_on_the_belt(self):
        reg = self.env["chatbot.agent"]._ai_build_registry(DEFAULT_PROFILE)
        self.assertIn("write_preset_formula", {t.name for t in reg.tools()})


@tagged("post_install", "-at_install")
class TestPresetFormulaAiUi(HttpCase):

    def test_ai_button_fills_the_dialog(self):
        code = """
        (async () => {
            const fail = (msg) => { console.error("preset ai: " + msg); };
            const wait = async (check, label) => {
                for (let i = 0; i < 100; i++) {
                    if (check()) { return true; }
                    await new Promise((r) => setTimeout(r, 50));
                }
                fail("timed out waiting for " + label);
                return false;
            };
            // The web client closes every dialog once its first app has loaded:
            // open ours only after that.
            if (!await wait(() => document.querySelector(".o_action_manager > *"), "the first app")) { return; }
            const mods = odoo.loader.modules;
            const { PresetApplyDialog } = mods.get("@cyllo_analytics/js/presets/preset_apply_dialog");
            const env = odoo.__WOWL_DEBUG__.root.env;
            let opened = null;
            env.bus.addEventListener("CY_AI:PRESET_OPEN", (ev) => { opened = ev.detail; });
            env.services.dialog.add(PresetApplyDialog, {
                fields: [
                    { column: "sale_order.amount_total", label: "Total", field_type: "monetary" },
                    { column: "sale_order.amount_untaxed", label: "Untaxed", field_type: "monetary" },
                ],
                models: [], sheet_id: false, initialMode: "create",
            });
            if (!await wait(() => document.querySelector(".cy-ai-formula-btn"), "the AI button")) { return; }
            const btn = document.querySelector(".cy-ai-formula-btn");
            if (btn.dataset.tooltip !== "Make your text into a formula") { return fail("tooltip"); }
            btn.click();
            if (!await wait(() => opened, "CY_AI:PRESET_OPEN")) { return; }
            if (opened.context.mode !== "create" || opened.context.fields.length !== 2) {
                return fail("context " + JSON.stringify(opened.context));
            }
            env.bus.trigger("CY_AI:APPLY_EDIT", { preset_formula: {
                formula: "({revenue} - {cost}) / {revenue} * 100",
                calculation_type: "aggregate", name: "Margin %",
                explanation: "Share of revenue kept after cost.",
                variables: [{ name: "revenue", column: "sale_order.amount_total",
                              label: "Total", aggregate: "SUM" },
                            { name: "cost", column: "sale_order.amount_untaxed",
                              label: "Untaxed", aggregate: "SUM" }],
                preview: { values: { revenue: 1000, cost: 600 }, result: 40 },
            }});
            if (!await wait(() => document.querySelector(".cy-ai-formula-note"), "the AI note")) { return; }
            const textarea = document.querySelector(".cy-ai-formula-field textarea");
            if (textarea.value !== "({revenue} - {cost}) / {revenue} * 100") { return fail("formula " + textarea.value); }
            const name = document.querySelector('.modal input.cy_analytics_sidebar_input[placeholder="eg. Sales Margin %"]');
            if (name.value !== "Margin %") { return fail("name " + name.value); }
            const note = document.querySelector(".cy-ai-formula-note").textContent;
            if (!note.includes("40") || !note.includes("Share of revenue")) { return fail("note " + note); }
            const save = [...document.querySelectorAll(".modal-footer button")].find((b) => b.textContent.includes("Save Template"));
            save.click();
            if (!await wait(() => document.querySelectorAll(".cy_analytics_sheet_variable_autocomplete_container input").length === 2, "the variable rows")) { return; }
            const labels = [...document.querySelectorAll(".cy_analytics_sheet_variable_autocomplete_container input")].map((i) => i.value);
            if (labels.join("|") !== "Total|Untaxed") { return fail("mapping " + labels.join("|")); }
            console.log("test successful");
        })();
        """
        self.browser_js("/odoo", code, "odoo.isReady", login="admin", timeout=120)

    def test_chat_reply_has_a_copyable_formula(self):
        code = """
        (async () => {
            const fail = (msg) => { console.error("preset chat: " + msg); };
            const wait = async (check, label) => {
                for (let i = 0; i < 100; i++) {
                    if (check()) { return true; }
                    await new Promise((r) => setTimeout(r, 50));
                }
                fail("timed out waiting for " + label);
                return false;
            };
            const find = (node, name) => {
                if (node.component && node.component.constructor.name === name) { return node.component; }
                for (const child of Object.values(node.children || {})) {
                    const hit = find(child, name);
                    if (hit) { return hit; }
                }
                return null;
            };
            // The web client closes every dialog once its first app has loaded:
            // open ours only after that.
            if (!await wait(() => document.querySelector(".o_action_manager > *"), "the first app")) { return; }
            const root = odoo.__WOWL_DEBUG__.root;
            if (!await wait(() => find(root.__owl__, "ChatBot"), "the chat")) { return; }
            const chat = find(root.__owl__, "ChatBot");
            chat.state.aiConfigured = true;
            chat.state.chatOn = true;
            const { PresetApplyDialog } = odoo.loader.modules.get("@cyllo_analytics/js/presets/preset_apply_dialog");
            root.env.services.dialog.add(PresetApplyDialog, {
                fields: [], models: [], sheet_id: false, initialMode: "create",
            });
            if (!await wait(() => document.querySelector(".cy-ai-formula-btn"), "the dialog")) { return; }
            const props = {
                formula: "{amount_untaxed} - {discount}",
                calculation_type: "row", name: "Net Sales",
                explanation: "Sales after discounts.",
                variables: [{ name: "amount_untaxed", column: "", label: "", aggregate: "" },
                            { name: "discount", column: "", label: "", aggregate: "" }],
                preview: { values: { amount_untaxed: 1000, discount: 50 }, result: 950 },
            };
            const reply = "```\\n{amount_untaxed} - {discount}\\n```\\nSales after discounts.";
            const frames = [
                { type: "tool_start", id: "c1", name: "write_preset_formula", label: "Writing the preset formula" },
                { type: "apply_edit", edit: { preset_formula: props } },
                { type: "tool_end", id: "c1", name: "write_preset_formula", ok: true, summary: "" },
                { type: "delta", text: reply },
                { type: "done", last_message: reply },
            ].map((f) => "data: " + JSON.stringify(f) + "\\n\\n").join("");
            const realFetch = window.fetch;
            window.fetch = (url, opts) => {
                if (String(url).includes("/chatbot/query/stream")) {
                    return Promise.resolve(new Response(frames, { headers: { "Content-Type": "text/event-stream" } }));
                }
                return realFetch(url, opts);
            };
            await chat._openPresetAssistant({ context: { mode: "create", fields: [] }, text: "" });
            await chat.handleSend("Net sales after discounts");
            if (!await wait(() => document.querySelector(".cy_ai_chat_bubble pre .cy-ai-code-copy"), "the copy button")) { return; }
            const pre = document.querySelector(".cy_ai_chat_bubble pre");
            if (pre.querySelector("code").textContent.trim() !== "{amount_untaxed} - {discount}") {
                return fail("code block " + pre.textContent);
            }
            pre.querySelector(".cy-ai-code-copy").click();
            if (!await wait(() => pre.querySelector(".cy-ai-code-copy .ri-check-line"), "the copied state")) { return; }
            const textarea = document.querySelector(".cy-ai-formula-field textarea");
            if (textarea.value !== "{amount_untaxed} - {discount}") { return fail("dialog formula " + textarea.value); }
            console.log("test successful");
        })();
        """
        self.browser_js("/odoo", code, "odoo.isReady", login="admin", timeout=120)
