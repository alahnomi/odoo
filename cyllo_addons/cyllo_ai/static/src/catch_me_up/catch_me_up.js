/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

// Models "Catch me up" supports. Keep in sync with RICH_MODELS and
// GENERIC_CATCH_UP_MODELS in models/cyllo_ai_briefing.py, and with
// CATCH_ME_UP_MODELS in chatbot/chatbot.js (header button and nudge).
const RECORD_MODELS = [
    "res.partner", "crm.lead", "project.project", "helpdesk.ticket",
    "sale.order", "purchase.order", "account.move", "stock.move",
];
// res.partner and project.project only brief on one record.
const LIST_MODELS = [
    "helpdesk.ticket", "crm.lead", "sale.order",
    "purchase.order", "account.move", "stock.move",
];

/**
 * The records a list briefing covers: those loaded on the current page, not
 * the full search domain, which could match thousands of records. Read when
 * the button is clicked, so it reflects the page the user is looking at.
 * Returns null when the list is empty or only shows Odoo's sample rows.
 */
function listTarget(env) {
    const resModel = env.searchModel?.resModel || env.model?.root?.resModel;
    if (!LIST_MODELS.includes(resModel) || env.model?.useSampleModel) {
        return null;
    }
    const ids = (env.model?.root?.records || []).map((r) => r.resId).filter(Boolean);
    return ids.length ? { resModel, domain: [["id", "in", ids]] } : null;
}

/**
 * Form view target: the open record (``isNew`` while it is unsaved).
 * The cog menu evaluates ``isDisplayed`` once when it starts, so this only
 * checks the model and view type, never state that changes afterwards.
 */
function formTarget(env) {
    const resModel = env.searchModel?.resModel || env.model?.root?.resModel;
    if (env.config?.viewType !== "form" || !RECORD_MODELS.includes(resModel)) {
        return null;
    }
    const root = env.model?.root;
    return { resModel, resId: root?.resId || false, isNew: !root?.resId };
}

/** Asks the chat to brief on ``hint``, after checking the chat is available. */
async function requestCatchMeUp(env, notification, userText, hint) {
    let available = false;
    try {
        available = (await rpc("/cyllo/get_ai_widget_enabled")) === "1";
    } catch {
        available = false;
    }
    if (!available) {
        notification.add(
            _t("Catch me up needs Cyllo AI to be configured. Ask an administrator to set it up in Cyllo AI › Configuration."),
            { type: "warning" }
        );
        return;
    }
    // The chat attaches the screen context (model, view, record) on its own;
    // the hint only names exactly what to brief on.
    env.bus.trigger("CY_AI:CATCH_ME_UP", { userText, hint });
}

/**
 * "Catch me up" entry in the form view's cog menu. The briefing is written by
 * the assistant in the chat: this only hands the target to the chat
 * (CY_AI:CATCH_ME_UP, handled in chatbot.js), which sends the turn with a
 * ``catch_me_up`` hint so the catch_me_up tool is called deterministically.
 */
export class CatchMeUpCogItem extends Component {
    static template = "cyllo_ai.CatchMeUpCogItem";
    static components = { DropdownItem };

    setup() {
        this.notification = useService("notification");
    }

    async onClick() {
        // Re-read at click time: the record may have been saved meanwhile.
        const target = formTarget(this.env);
        if (!target) {
            return;
        }
        if (target.isNew) {
            this.notification.add(_t("Save the record first to get a briefing."), {
                type: "warning",
            });
            return;
        }
        await requestCatchMeUp(this.env, this.notification, _t("Catch me up"), {
            res_model: target.resModel,
            res_id: target.resId,
        });
    }
}

registry.category("cogMenu").add(
    "cyllo-ai-catch-me-up",
    {
        Component: CatchMeUpCogItem,
        groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
        isDisplayed: (env) => !env.inDialog && Boolean(formTarget(env)),
    },
    { sequence: 5 }
);

/**
 * "Catch me up" button in a list view's control panel, beside Split View.
 * Always shown on supported lists (not tied to the loaded rows, which can
 * change without the control panel re-rendering); an empty page is reported
 * when it is clicked.
 */
patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.cyAiNotification = useService("notification");
    },

    get catchMeUpListVisible() {
        const resModel = this.env.searchModel?.resModel;
        return (
            this.env.config?.viewType === "list" &&
            !this.env.inDialog &&
            !this.env.config?.isSplitPane &&
            LIST_MODELS.includes(resModel)
        );
    },

    async onCatchMeUpList() {
        const target = listTarget(this.env);
        if (!target) {
            this.cyAiNotification.add(_t("There are no records on this page to catch up on."), {
                type: "info",
            });
            return;
        }
        await requestCatchMeUp(this.env, this.cyAiNotification, _t("Catch me up on this list"), {
            res_model: target.resModel,
            domain: target.domain,
        });
    },
});
