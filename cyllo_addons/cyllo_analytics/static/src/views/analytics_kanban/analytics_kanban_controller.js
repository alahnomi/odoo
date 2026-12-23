/** @odoo-module **/
import { onWillStart } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ConfigurationDialog } from "@cyllo_analytics/js/configuration_dialog";
import { SheetDeleteDialog } from "@cyllo_analytics/js/cyllo_sheet";
import { ImportDialog } from "@cyllo_analytics/js/import_dialog";
import { useSaveContext } from "@cyllo_analytics/js/useSaveContext";

/**
 * Kanban controller for the Dashboards (dashboard.config) and Sheets
 * (dashboard.sheet) galleries. Cards do not open a form: they launch the
 * dashboard / sheet editor client actions, and creating one opens the
 * configuration dialog / the sheet builder.
 */
export class AnalyticsKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.saveContext = useSaveContext();
        this.isAdmin = false;
        onWillStart(async () => {
            this.isAdmin = await user.hasGroup("cyllo_analytics.group_cyllo_analytics_admin");
        });
    }

    /** Only analytics admins create dashboards / sheets (and import dashboards). */
    get canCreate() {
        return super.canCreate && this.isAdmin;
    }

    get showImport() {
        return this.isAdmin && this.props.resModel === "dashboard.config";
    }

    onClickImport() {
        this.dialog.add(ImportDialog, { closeOnOutsideClick: true });
    }

    async createRecord() {
        if (this.props.resModel === "dashboard.config") {
            this.dialog.add(ConfigurationDialog, {});
        } else {
            await this.actionService.doAction("cyllo_analytics.cyllo_dashboard_sheet", {
                target: "fullscreen",
            });
        }
    }

    async openRecord(record) {
        if (record.resModel === "dashboard.sheet") {
            await this.actionService.doAction("cyllo_analytics.cyllo_dashboard_sheet", {
                target: "fullscreen",
                additionalContext: { rec_id: record.resId },
            });
        } else if (record.resModel === "dashboard.config") {
            await this.actionService.doAction({
                type: "ir.actions.client",
                tag: "cy_analytic_dashboard",
                target: "current",
                context: { rec_id: record.resId },
            });
        } else {
            await super.openRecord(...arguments);
        }
    }

    /** Called by the card menu's Delete item (kanban `type="delete"`). */
    deleteRecord(record) {
        this.dialog.add(SheetDeleteDialog, {
            id: record.resId,
            model: record.resModel,
            body: _t('Are You Sure you Want To Delete "%s" ?', record.data.name),
            callBackAction: () => this._unlinkRecord(record),
        });
    }

    async _unlinkRecord(record) {
        const { resModel, resId } = record;
        if (resModel === "dashboard.config") {
            // Forget the dashboard the editor remembered, if it is the deleted one.
            const saved = this.saveContext.getKeyValue("cy_analytic_dashboard");
            if (saved?.id && saved.id === resId) {
                this.saveContext.removeManually("cy_analytic_dashboard");
            }
        }
        await this.orm.unlink(resModel, [resId], { context: record.context });
        await this.actionService.doAction("soft_reload");
    }
}
