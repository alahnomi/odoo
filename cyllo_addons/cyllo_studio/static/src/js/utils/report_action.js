/** @odoo-module */

// Reports that are technical building blocks (label/barcode sheets) rather
// than user-editable documents. They stay fully functional (Print menu,
// rendering) but are hidden from the Studio Reports kanban so the list stays
// focused on real, customizable reports. Matched by report_name (stable
// across databases). Mirrors the blacklist Odoo's own web_studio applies.
const STUDIO_REPORT_BLACKLIST = [
    "product.report_producttemplatelabel_dymo",       // Product Label (PDF)
    "product.report_producttemplatelabel2x7",          // Product Label 2x7 (PDF)
    "product.report_producttemplatelabel4x7",          // Product Label 4x7 (PDF)
    "product.report_producttemplatelabel4x12",         // Product Label 4x12 (PDF)
    "product.report_producttemplatelabel4x12noprice",  // Product Label 4x12 No Price (PDF)
];

/**
 * Open the Studio Reports kanban, filtered on the given business model.
 *
 * ir.actions.report's search view only has `model_id` (no `model` field), so
 * the default filter must target that one or it is silently ignored.
 *
 * @param {Object} services - { orm, action }
 * @param {String|null} resModel - falsy shows the reports of every model
 * @param {Object} [options] - passed on to doAction
 */
export async function openStudioReports({ orm, action }, resModel, options = {}) {
    const [modelId, viewId] = await orm.call("ir.model", "cyllo_get_studio_action_acl", [resModel, "ir.actions.report"]);
    await action.doAction({
        name: "Reports",
        type: "ir.actions.act_window",
        res_model: "ir.actions.report",
        target: "current",
        // Hard filter (not a removable facet), see the blacklist above.
        domain: [["report_name", "not in", STUDIO_REPORT_BLACKLIST]],
        // A form view is required for the kanban's "+ New"/record-open
        // actions to have somewhere to navigate to.
        views: [[viewId, "kanban"], [false, "form"]],
        // The model filter is a removable facet: clearing it shows every report.
        context: resModel ? {
            default_model: resModel,
            search_default_model_id: modelId,
        } : {},
    }, options);
}
