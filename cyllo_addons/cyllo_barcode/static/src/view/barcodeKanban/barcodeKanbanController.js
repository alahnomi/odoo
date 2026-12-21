/** @odoo-module */
import {KanbanController} from "@web/views/kanban/kanban_controller";
import {kanbanView} from "@web/views/kanban/kanban_view";
import {registry} from '@web/core/registry';
import {useLayoutEffect, useSubEnv} from "@web/owl2/utils";

export class BarcodeKanbanController extends KanbanController {
    static template = "BarcodeKanbanController";

    setup() {
        super.setup();
        this.breadcrumbTitle = this.getBreadcrumbTitle();
        useSubEnv({config: {...this.env.config, noBreadcrumbs: true}});
        useLayoutEffect(() => {
            this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", {show: true})
            return () => {
                this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", {show: true})
            }
        })
    }

    handleGoBack() {
        this.actionService.doAction('cyllo_barcode.cyllo_barcode_action')
    }
    handleGoToDashboard() {
     this.actionService.doAction({
        type: 'ir.actions.client',
        tag: 'cyllo_barcode_tags',
        target: 'fullscreen'
    });
    }
    getBreadcrumbTitle() {
        const batchName = localStorage.getItem('cyllo-barcode-batch-name');
        if (batchName) {
          return batchName;
        }

       const operationName = localStorage.getItem('cyllo-barcode-operation-name');
       if (operationName) {
         return operationName;
       }
    }

}

export const barcodeKanbanView = {
    ...kanbanView,
    Controller: BarcodeKanbanController,
}
registry.category("views").add("barcode_kanban", barcodeKanbanView);
