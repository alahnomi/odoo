/** @odoo-module **/
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

/**
 * Downloads reports whose action has `report_type == "xlsx"` through the
 * cyllo_accounting controller `/cyllo_xlsx_report`.
 */
registry.category("ir.actions.report handlers").add(
    "cyllo_budget_xlsx_handler",
    async (action, options, env) => {
        if (action.report_type !== "xlsx") {
            return false;
        }
        env.services.ui.block();
        try {
            await download({
                url: "/cyllo_xlsx_report",
                data: {
                    model: action.data.model,
                    data: action.data.options,
                    output_format: action.data.output_format,
                    report_name: action.data.report_name,
                },
            });
        } finally {
            env.services.ui.unblock();
        }
        return true;
    }
);
