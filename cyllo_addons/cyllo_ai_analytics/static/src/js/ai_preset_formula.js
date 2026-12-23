/** @odoo-module **/
/**
 * "Make your text into a formula" for the Create / Apply Preset dialog.
 *
 * The AI button in the dialog's Formula box opens the chat with the dialog's
 * context (calculation method, current formula, the sheet's numeric fields).
 * The user describes the calculation or types an equation; the agent's
 * write_preset_formula tool checks the formula and sends it back through
 * CY_AI:APPLY_EDIT, so the dialog fills in the formula, the method, the field
 * for each variable, a plain explanation and a preview. The agent's reply shows
 * the formula as a code block, and code blocks in replies get a copy button.
 */
import { patch } from "@web/core/utils/patch";
import { useBus } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { onMounted, onPatched, onWillUnmount, signal } from "@odoo/owl";
import { ChatBot } from "@cyllo_ai/chatbot/chatbot";
import { ChatResponse } from "@cyllo_ai/chat_response/chat_response";
import { PresetApplyDialog } from "@cyllo_analytics/js/presets/preset_apply_dialog";

const MAX_FIELDS = 120;
const INTRO_HTML = `<p>Describe the calculation in your own words, or type the equation.
For example: <i>profit margin as a percentage</i>, or <i>(revenue - cost) / revenue * 100</i>.</p>
<p>I will write it with <code>{variables}</code> and fill it into the preset.</p>`;

let presetContext = null;

/** Copy text to the clipboard, falling back to a hidden textarea. */
async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
    } catch {
        const area = document.createElement("textarea");
        area.value = text;
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        area.remove();
    }
}

/** Give every code block in a reply a copy button (once per block). */
function addCodeCopyButtons(root) {
    if (!root) {
        return;
    }
    for (const pre of root.querySelectorAll("pre")) {
        if (pre.querySelector(".cy-ai-code-copy")) {
            continue;
        }
        pre.classList.add("cy-ai-code-block");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "cy-ai-code-copy";
        button.setAttribute("aria-label", _t("Copy"));
        button.dataset.tooltip = _t("Copy");
        button.innerHTML = '<i class="ri-file-copy-line"></i>';
        button.addEventListener("click", async (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            const code = pre.querySelector("code") || pre;
            await copyText(code.textContent.trim());
            button.innerHTML = '<i class="ri-check-line"></i>';
            setTimeout(() => { button.innerHTML = '<i class="ri-file-copy-line"></i>'; }, 1500);
        });
        pre.appendChild(button);
    }
}

patch(ChatResponse.prototype, {
    setup() {
        super.setup();
        const decorate = () => addCodeCopyButtons(this.bubbleRef?.());
        onMounted(decorate);
        onPatched(decorate);
    },
});

patch(ChatBot.prototype, {
    setup() {
        super.setup();
        useBus(this.env.bus, "CY_AI:PRESET_OPEN", (ev) => this._openPresetAssistant(ev.detail || {}));
        useBus(this.env.bus, "CY_AI:PRESET_CLEAR", () => { presetContext = null; });
    },

    /** Send the preset dialog's context with every message while it is open. */
    getOutgoingUiContext() {
        const out = super.getOutgoingUiContext();
        if (presetContext) {
            out.preset = presetContext;
        }
        return out;
    },

    /** Open the chat on a fresh thread for the preset formula. Text already in
     *  the Formula box is sent straight away; otherwise the chat asks for it. */
    async _openPresetAssistant({ context, text }) {
        presetContext = context || null;
        await this._maximize_chatbot();
        this._enterChatContext("preset_formula", "always");
        for (let i = 0; i < 30 && !this.inputWrapper?.(); i++) {
            await new Promise((resolve) => requestAnimationFrame(resolve));
        }
        if (text) {
            this.handleSend(_t("Make this into a preset formula: %s", text));
        } else {
            this._pushHostMessage({ html: INTRO_HTML });
        }
    },
});

patch(PresetApplyDialog.prototype, {
    setup() {
        super.setup();
        this.state.aiNote = null;
        this._aiVarMap = null;
        useBus(this.env.bus, "CY_AI:APPLY_EDIT", (ev) => {
            const result = ev.detail && ev.detail.preset_formula;
            if (result) {
                this._applyAiFormula(result);
            }
        });
        onWillUnmount(() => this.env.bus.trigger("CY_AI:PRESET_CLEAR"));
    },

    /** What the chat needs to write a formula for this dialog. */
    _aiPresetContext() {
        return {
            mode: this.state.viewMode === "create" ? "create" : "apply",
            calculation_type: this.state.calculationType,
            formula: this.state.rawFormula || "",
            name: this.state.fieldName || "",
            fields: this.measureFields.slice(0, MAX_FIELDS).map((f) => ({
                column: f.column, label: f.label, type: f.field_type,
            })),
        };
    },

    /** The Formula box's AI button: open the chat with this dialog's context. */
    onAiFormula() {
        this.env.bus.trigger("CY_AI:PRESET_OPEN", {
            context: this._aiPresetContext(),
            text: (this.state.rawFormula || "").trim(),
        });
    },

    /** Fill in what the chat wrote: formula, method, name, field mapping. */
    _applyAiFormula(result) {
        this.state.error = "";
        if (this.state.viewMode === "apply" && !this.state.selectedPresetId) {
            this.state.selectedPresetId = "custom";
            this.state.selectedPresetLabel = "-- Custom / Edited Formula --";
        }
        this.state.showFormula = true;
        this.state.rawFormula = result.formula || "";
        this._parseVariables(this.state.rawFormula);
        this.setCalculationType(result.calculation_type === "row" ? "row" : "aggregate");
        if (result.name && !this.state.fieldName) {
            this.state.fieldName = result.name;
        }
        this._aiVarMap = result.variables || [];
        if (this.state.viewMode === "apply") {
            this._applyAiVarMap();
        }
        this.state.aiNote = {
            formula: this.state.rawFormula,
            explanation: result.explanation || "",
            preview: result.preview || null,
            mapped: (result.variables || []).filter((v) => v.column),
            pendingMapping: this.state.viewMode === "create"
                && (result.variables || []).some((v) => v.column),
        };
        this.notification.add(_t("Formula filled in from the chat."), { type: "success" });
    },

    /** Put the field and aggregate the chat chose on each variable. */
    _applyAiVarMap() {
        for (const v of this._aiVarMap || []) {
            if (!this.state.variableConfigs[v.name]) {
                continue;
            }
            const field = this.measureFields.find((f) => f.column === v.column);
            if (field) {
                this.onVarSelect(v.name, { value: field.column, label: field.label });
            }
            if (this.state.calculationType === "aggregate" && v.aggregate) {
                this.setVarAggregate(v.name, v.aggregate);
            }
        }
        this._aiVarMap = null;
    },

    /** After a created preset is saved the dialog switches to Apply; the field
     *  mapping the chat chose is filled in then. */
    _applyPreset(val) {
        super._applyPreset(val);
        if (this._aiVarMap && this.state.viewMode === "apply") {
            this._applyAiVarMap();
            if (this.state.aiNote) {
                this.state.aiNote.pendingMapping = false;
            }
        }
    },

    /** Hide the AI note once the user changes the formula by hand. */
    onFormulaChange() {
        super.onFormulaChange();
        if (this.state.aiNote && this.state.rawFormula !== this.state.aiNote.formula) {
            this.state.aiNote = null;
        }
    },

    /** "qty = 2, price = 50" for the preview line. */
    aiPreviewValues(preview) {
        return Object.entries((preview && preview.values) || {})
            .map(([name, value]) => `${name} = ${value}`).join(", ");
    },
});
