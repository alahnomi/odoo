/** @odoo-module **/
import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { AnalyticsKanbanController } from "./analytics_kanban_controller";

export const analyticsKanbanView = {
    ...kanbanView,
    Controller: AnalyticsKanbanController,
    buttonTemplate: "cyllo_analytics.AnalyticsKanbanView.Buttons",
};

registry.category("views").add("cy_analytics_kanban", analyticsKanbanView);
