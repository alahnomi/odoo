import { registry } from "@web/core/registry";
import { exprToBoolean } from "@web/core/utils/strings";
import { patch } from "@web/core/utils/patch";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { DocumentFileUploader } from "@account/components/document_file_uploader/document_file_uploader";
// Ensures the cog menu entry removed below is already registered.
import "@sale/js/upload_rfq_cog_menu/upload_rfq_cog_menu";

/**
 * "Upload Request For Quotation" button displayed in the control panel.
 *
 * The upload logic is the same as the one used by the standard cog menu item,
 * but the entry point is moved next to the "New" button.
 */
export class UploadRfqButton extends DocumentFileUploader {
    static template = "cyllo_sales.UploadRfqButton";

    getResModel() {
        return "sale.order";
    }
}

patch(ControlPanel.prototype, {
    get uploadRfqVisible() {
        const resModel = this.env.searchModel?.resModel;
        const viewType = this.env.config?.viewType;
        if (resModel !== "sale.order" || !["list", "kanban"].includes(viewType)) {
            return false;
        }
        const create = this.env.config?.viewArch?.getAttribute("create");
        return exprToBoolean(create, true);
    },
});

ControlPanel.components = {
    ...ControlPanel.components,
    UploadRfqButton,
};

// The standard cog menu entry is replaced by the control panel button above.
const cogMenuRegistry = registry.category("cogMenu");
if (cogMenuRegistry.contains("quotation-upload-menu")) {
    cogMenuRegistry.remove("quotation-upload-menu");
}
