/** @odoo-module */
import { markup } from "@odoo/owl";
import { registry } from "@web/core/registry";


/**
Opens the action sent by a workflow node (Window, Button Click) to the current user.
 */
export const workflowWindowActionService = {
    dependencies: ["bus_service", "action"],
    start(env, { bus_service, action: actionService }) {
        bus_service.subscribe("cyllo_workflow_automation/do_action", ({ action, options }) => {
            if (action && typeof action === "object" && typeof action.help === "string") {
                // Actions received over the bus are plain JSON objects, unlike actions
                // loaded via /web/action/load (where the web client marks up help).
                // Mark it up here so the no-content help HTML is rendered, not escaped.
                action = { ...action, help: markup(action.help) };
            }
            actionService.doAction(action, options || {});
        });
        bus_service.start();
    },
};


registry.category("services").add("cyllo_workflow_window_action", workflowWindowActionService);
