/** @odoo-module **/

import { registry } from "@web/core/registry";
import { router } from "@web/core/browser/router";

registry.category("cyllo_studio.config_items").add("workflow_automation", {
    title: "Workflow Automation",
    description: "Automate actions for this model.",
    icon: "ri-flow-chart",
    sequence: 45,
    adminOnly: true,
    metaModel: "work.auto",
    async onClick(navbar) {
        navbar.state.configOpen = false;

        // Open the workflow automation module in a new tab to bypass Studio
        // editing restrictions.
        //
        // The old `/web#action=<xml_id>` form is an Odoo <= 17 URL. 19 moved the
        // backend to path-based routing (/odoo/action-<xml_id>), and this
        // deployment rebrands that prefix again to /cyllo (cyllo_studio's
        // js/router/cyllo_router.js). Building the URL through router.stateToUrl
        // gets both right -- and keeps getting them right if the prefix changes
        // -- instead of hardcoding a path that no longer resolves to the action.
        //
        // The new tab deliberately carries no ?studio=, so it opens outside the
        // editor.
        const url = router.stateToUrl({
            action: "cyllo_workflow_automation.action_work_auto",
        });
        window.open(url, "_blank");
    },
});
