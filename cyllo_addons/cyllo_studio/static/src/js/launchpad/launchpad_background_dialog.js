/** @odoo-module **/
import { Component, proxy, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { FileInput } from "@web/core/file_input/file_input";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

const ALLOWED_MIMETYPES = new Set(["image/png", "image/jpeg", "image/jpg", "image/webp"]);
const MAX_FILE_SIZE = 5 * 1024 * 1024;

/**
 * Small Studio dialog used by the Launchpad's "Change Background" action.
 *
 * The user can either restore the default dotted background or upload a raster
 * image. The server validates the file again before storing it on the company.
 */
export class LaunchpadBackgroundDialog extends Component {
    static template = "cyllo_studio.LaunchpadBackgroundDialog";
    static components = { Dialog, FileInput };
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            busy: false,
            error: "",
        });
    }

    get companyId() {
        const company = user.activeCompany;
        return company && company.id;
    }

    get previewStyle() {
        return this.props.currentImageUrl
            ? `background-image: url('${this.props.currentImageUrl}');`
            : "";
    }

    get previewClass() {
        return this.props.currentImageUrl
            ? "cy_launchpad_background_dialog_preview cy_launchpad_background_dialog_preview_custom"
            : "cy_launchpad_background_dialog_preview";
    }

    async onUpload([file]) {
        if (!file) {
            return;
        }
        if (!ALLOWED_MIMETYPES.has(file.mimetype)) {
            await this.discardAttachment(file.id);
            this.state.error = _t("Choose a PNG, JPEG or WebP image.");
            return;
        }
        if (file.size > MAX_FILE_SIZE) {
            await this.discardAttachment(file.id);
            this.state.error = _t("The background image must be smaller than 5 MB.");
            return;
        }
        await this.apply(file.id);
    }

    async discardAttachment(attachmentId) {
        try {
            await this.orm.unlink("ir.attachment", [attachmentId]);
        } catch {
            // Best-effort cleanup; never block the validation message.
        }
    }

    async useDefault() {
        await this.apply();
    }

    async apply(attachmentId) {
        this.state.busy = true;
        this.state.error = "";
        try {
            const result = attachmentId
                ? await rpc("/cyllo_studio/launchpad/background/set", {
                      attachment_id: attachmentId,
                  })
                : await rpc("/cyllo_studio/launchpad/background/reset");
            await this.props.onApply(result);
            if (this.props.close) {
                this.props.close();
            }
        } catch (error) {
            this.state.error =
                (error.data && error.data.message) ||
                error.message ||
                _t("The background could not be updated.");
        } finally {
            this.state.busy = false;
        }
    }
}
