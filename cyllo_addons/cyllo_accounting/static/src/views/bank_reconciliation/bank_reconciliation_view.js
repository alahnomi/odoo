/** @odoo-module **/

import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { BankReconciliationKanbanRenderer } from "./bank_reconciliation_kanban_renderer";


export const bankReconciliationKanbanView = {
    ...kanbanView,
    Renderer: BankReconciliationKanbanRenderer,
};

registry.category("views").add("cyllo_bank_rec_kanban", bankReconciliationKanbanView);
