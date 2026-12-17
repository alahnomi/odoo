/** @odoo-module */
import {registry} from "@web/core/registry";
import {listView} from "@web/views/list/list_view";
import {MoveLineRenderer} from "./moveLineRenderer";

export const moveLineView = {
    ...listView,
    Renderer: MoveLineRenderer,
};

registry.category("views").add("reconcile_one2many_click", moveLineView);

// The bank statement line list (used as the "list" view of the reconciliation
// action) declares js_class="bank_rec_list". In Community there is no enterprise
// `account_accountant` providing that class, so register it as a plain list view
// (the custom reconcile view handles the actual reconciliation UI).
registry.category("views").add("bank_rec_list", listView);
