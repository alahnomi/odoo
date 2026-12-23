/** @odoo-module **/
import { onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";

/**
 * Kanban controller for Automation Rules.
 *
 * Creating or opening a rule does not go through the form view: both open the
 * workflow editor (`automation_view` client action).
 */
export class WorkAutoKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        // The editor collapses the app menu; make sure it is expanded on the list.
        this.env.bus.trigger("onclickMenuBar", { isCollapse: false });
        onWillStart(() => {
            this.env.bus.trigger("onclickMenuBar", { isCollapse: false });
        });
    }

    /** "New": create an empty rule, then open it in the editor. */
    async createRecord() {
        const [id] = await this.orm.create("work.auto", [{ name: "Automation rule" }]);
        await this.actionService.doAction({
            type: "ir.actions.client",
            tag: "automation_view",
            context: { id },
        });
    }

    /** Clicking a card opens the rule in the workflow editor. */
    async openRecord(record) {
        await this.actionService.doAction({
            type: "ir.actions.client",
            tag: "automation_view",
            target: "current",
            context: { rec_id: record.resId },
        });
    }
}

export const workAutoKanbanView = {
    ...kanbanView,
    Controller: WorkAutoKanbanController,
};

registry.category("views").add("work_auto_kanban", workAutoKanbanView);
