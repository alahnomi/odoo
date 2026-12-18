/** @odoo-module **/
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { proxy, onMounted, useProps } from "@odoo/owl";

// 19: View validates props.type against session.view_info -- which is built
// server-side from the ir.ui.view `type` selection intersected with
// _get_view_info() (addons/web/models/ir_ui_view.py). "n_kanban"/"n_list" are
// NOT view types, they are js_class names, so passing them as `type` throws
// `Invalid view type: n_kanban` from View.loadView (views/view.js:254).
// The js_class belongs in props.jsClass, which View resolves against the JS
// views registry (view.js:344-354). 17 had no such check, which is why this
// only broke on 19.
const NATIVE_VIEWS = { n_kanban: "kanban", n_list: "list" };


/**
 * CylloSelectCreateDialog extends the standard Odoo SelectCreateDialog
 * to support Cyllo Studio functionality.
 *
 * Features:
 *  - Automatically hides the control panel in modal dialogs.
 *  - Detects folded columns and allows unfolding them programmatically.
 *  - Passes custom props to the view, including kanban preview mode.
 */

//@Todo:- Refactor it, already patched 'js/select_create_dialog.js'
export class CylloSelectCreateDialog extends SelectCreateDialog{
    props = useProps();
    setup(){
        super.setup()
        this.state = proxy({
            ...this.state,
            hasFolded: false,
        })
        onMounted(()=> {
            const modalBody = document.querySelector("main.modal-body")
            const controlPanel = modalBody.querySelector(".o_control_panel")
            controlPanel?.classList.add('d-none')
            this.foldGroup = modalBody.querySelectorAll(".o_column_folded")
            this.state.hasFolded = !!this.foldGroup.length
        })
    }

    /** Programmatically unfold all folded columns in the dialog. */
    handleUnfold(){
        this.foldGroup.forEach(node => {
            node.click();
        });
        this.state.hasFolded = false
    }

    get viewProps() {
        const jsClass = this.props.view;
        const type = NATIVE_VIEWS[jsClass] || jsClass;
        const props = {
            loadIrFilters: true,
            ...this.baseViewProps,
            context: {
                ...this.props.context,
                kanban_preview_mode: true,
            },
            domain: this.props.domain,
            dynamicFilters: this.props.dynamicFilters,
            resModel: this.props.resModel,
            searchViewId: this.props.searchViewId,
            viewId: this.props.viewId,
            type,
            jsClass,
        };
        if (type === "list") {
            props.allowSelectors = this.props.multiSelect;
        }
        return props;
    }

}

CylloSelectCreateDialog.template = 'cyllo_studio.SelectCreateDialog'