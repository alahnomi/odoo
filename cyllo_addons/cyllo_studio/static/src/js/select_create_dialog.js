/** @odoo-module **/

/**
 *
 * Patch for SelectCreateDialog
 *
 * This patch customizes the view properties of the SelectCreateDialog
 * component. Depending on the viewport size, it switches between "kanban"
 * and "n_list" views and adjusts properties like `allowSelectors` and
 * `forceGlobalClick`. It also ensures dynamic filters, domain, context,
 * and other essential props are properly passed to the view.
 */
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { patch } from "@web/core/utils/patch";

// 19: View validates props.type against session.view_info -- which is built
// server-side from the ir.ui.view `type` selection intersected with
// _get_view_info() (addons/web/models/ir_ui_view.py). "n_kanban"/"n_list" are
// NOT view types, they are js_class names, so passing them as `type` throws
// `Invalid view type: n_kanban` from View.loadView (views/view.js:254).
// The js_class belongs in props.jsClass, which View resolves against the JS
// views registry (view.js:344-354). 17 had no such check, which is why this
// only broke on 19.
const NATIVE_VIEWS = { n_kanban: "kanban", n_list: "list" };


patch(SelectCreateDialog.prototype, {
    /**
     * Computes the view properties dynamically based on viewport and dialog props.
     *
     * @returns {Object} props - The properties to initialize the view
     */
    get viewProps() {
        const jsClass = this.env.isSmall ? "kanban" : "n_list";
        const type = NATIVE_VIEWS[jsClass] || jsClass;
        const props = {
            loadIrFilters: true,
            ...this.baseViewProps,
            context: this.props.context,
            domain: this.props.domain,
            dynamicFilters: this.props.dynamicFilters,
            resModel: this.props.resModel,
            searchViewId: this.props.searchViewId,
            type,
            jsClass,
        };
        if (type === "list") {
            props.allowSelectors = this.props.multiSelect;
        } else if (type === "kanban") {
            props.forceGlobalClick = true;
        }
        return props;
    }
})
