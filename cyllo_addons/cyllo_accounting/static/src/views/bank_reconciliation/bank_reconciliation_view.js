/** @odoo-module **/

import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { BankReconciliationKanbanRenderer } from "./bank_reconciliation_kanban_renderer";

/**
 * The bank reconciliation screen is a real Odoo kanban view - the same
 * view type (and the same extension mechanism cyllo_accounting already
 * uses for the move-line list, see static/src/views/list/moveLineView.js:
 * `{...listView, Renderer: X}`) Odoo 19 Enterprise's own bank reconciliation
 * widget is built on. Only the Renderer is swapped for an original one
 * (see ./bank_reconciliation_kanban_renderer.js) - the arch parser, model
 * and controller are the stock kanban ones, unchanged.
 */
export const bankReconciliationKanbanView = {
    ...kanbanView,
    Renderer: BankReconciliationKanbanRenderer,
};

registry.category("views").add("cyllo_bank_rec_kanban", bankReconciliationKanbanView);
