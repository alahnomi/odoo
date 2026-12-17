/** @odoo-module */
import { Dialog } from "@web/core/dialog/dialog";
import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class AnnotateDialog extends Component {
/**
 * AnnotateDialog component for handling annotation dialogs.
 */
    props = useProps({
        close: t.function(),
        title: t.string().optional(_t("Annotate")),
        message: t.string().optional(),
        onConfirm: t.function().optional(),
    });

    setup() {
        this.state = proxy({
            message: this.props.message
        })
    }


    async onConfirm() {
    /**
     * Handle the onClick event for the Save button in the dialog.
     */
        if(this.state.message && this.state.message !== this.props.message){
            this.props.onConfirm(this.state.message)
        }
        this.props.close()
    }
}
AnnotateDialog.template = "AnnotateDialog";
AnnotateDialog.components = { Dialog };
