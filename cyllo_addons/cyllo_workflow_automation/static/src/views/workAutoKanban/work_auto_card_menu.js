/** @odoo-module **/
import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { RenameAutomationDialog } from "@cyllo_workflow_automation/js/components/renameAutomationDialog/renameAutomationDialog";

/**
 * Entries of the kanban card dropdown: Rename / Delete / Deactivate (Activate).
 */
export class WorkAutoCardMenu extends Component {
    props = useProps();
    static template = "cyllo_workflow_automation.WorkAutoCardMenu";

    setup() {
        // Raw services on purpose, not `useService`: the dropdown closes (and this
        // component is destroyed) as soon as an entry is clicked, and `useService`
        // wrappers never resolve once their component is gone, which would swallow
        // everything that happens after the first `await`.
        const { orm, dialog, notification } = this.env.services;
        this.orm = orm;
        this.dialog = dialog;
        this.notification = notification;
    }

    get record() {
        return this.props.record;
    }

    get isActive() {
        return this.record.data.active !== false;
    }

    get isReusable() {
        return this.record.data.is_reusable === true;
    }

    async reload() {
        await this.record.model.load();
    }

    onRename() {
        const currentName = this.record.data.name || "";
        this.dialog.add(RenameAutomationDialog, {
            title: _t("Rename Automation"),
            initialName: currentName,
            onConfirm: async (name) => {
                if (!name || name === currentName) {
                    return;
                }
                try {
                    await this.orm.write("work.auto", [this.record.resId], { name });
                } catch (error) {
                    this.notification.add(
                        error?.message || _t("Unable to rename the workflow."),
                        { type: "danger" }
                    );
                    throw error;
                }
                this.notification.add(_t("Workflow renamed."));
                await this.reload();
            },
        });
    }

    onDelete() {
        this.dialog.add(ConfirmationDialog, {
            body: _t("Do you really want to Delete the record?"),
            confirm: () => this.record.model.root.deleteRecords([this.record]),
        });
    }

    async onToggleActive() {
        const resId = this.record.resId;
        const newActive = !this.isActive;

        // A reusable automation still referenced by other workflows can't be deactivated.
        if (!newActive && this.isReusable) {
            let dependents = [];
            try {
                dependents = await this.orm.call("work.auto", "get_dependents", [[resId]]);
            } catch (e) {
                console.warn("get_dependents RPC failed:", e);
            }
            if (dependents && dependents.length) {
                const nameList = dependents.map((d, i) => `${i + 1}. ${d.name}`).join("\n");
                this.dialog.add(ConfirmationDialog, {
                    title: _t("Cannot Deactivate — Workflow In Use"),
                    body: _t(
                        "This reusable automation is currently used by %s active workflow(s):\n\n%s\n\n" +
                            "Please remove or disconnect the 'Reuse Automation' node(s) in those workflows before deactivating this automation.",
                        dependents.length,
                        nameList
                    ),
                    confirmLabel: _t("OK, Got it"),
                });
                return;
            }
        }

        try {
            await this.orm.write("work.auto", [resId], { active: newActive }, {
                context: { active_test: false },
            });
        } catch (error) {
            this.notification.add(
                error?.message || _t("Unable to update the workflow status."),
                { type: "danger" }
            );
            throw error;
        }
        this.notification.add(
            newActive ? _t("Workflow activated.") : _t("Workflow deactivated.")
        );
        await this.reload();
    }
}

registry.category("view_widgets").add("work_auto_card_menu", {
    component: WorkAutoCardMenu,
});
