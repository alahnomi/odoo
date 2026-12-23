/** @odoo-module **/
import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { RenameDialog } from "@cyllo_analytics/js/rename_dialog";

/**
 * `<widget name="cy_analytics_rename"/>` for the card menu of the analytics
 * kanban galleries: an "Edit" item that renames the record in a small dialog,
 * without opening the record.
 */
export class RenameMenuItem extends Component {
    props = useProps();
    static template = "cyllo_analytics.RenameMenuItem";

    setup() {
        this.dialogService = useService("dialog");
    }

    onClick() {
        const { record } = this.props;
        this.dialogService.add(RenameDialog, {
            name: record.data.name,
            title: _t("Rename"),
            // Going through the record keeps the loaded list in sync, so the card
            // relabels itself without a reload.
            onConfirm: (name) => record.update({ name }, { save: true }),
        });
    }
}

registry.category("view_widgets").add("cy_analytics_rename", {
    component: RenameMenuItem,
});
