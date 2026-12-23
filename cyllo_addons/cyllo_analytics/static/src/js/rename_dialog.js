/* @odoo-module */
import { Component, onMounted, proxy, signal, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";

/**
 * Small prompt used to rename a record (a template, a
 * dashboard or a sheet) without opening its form view.
 *
 * Props:
 *  - name      {string}   current name, pre-filled and pre-selected
 *  - title     {string}   dialog title
 *  - onConfirm {Function} called with the trimmed new name
 */
export class RenameDialog extends Component {
    props = useProps({
        cancelLabel: t.any().optional(() => _t("Discard")),
        close: t.any().optional(),
        confirmLabel: t.any().optional(() => _t("Save")),
        name: t.any().optional(),
        onConfirm: t.any().optional(),
        slots: t.any().optional(),
        title: t.any().optional(() => _t("Rename")),
    });
    setup() {
        this.state = proxy({ name: this.props.name || "" });
        this.inputRef = signal.ref();
        onMounted(() => {
            // Pre-select so typing replaces the old name straight away.
            this.inputRef()?.focus();
            this.inputRef()?.select();
        });
    }

    /** An empty name would silently blank the record — block it. */
    get isValid() {
        return !!this.state.name.trim();
    }

    async _confirm() {
        if (!this.isValid) {
            return;
        }
        await this.props.onConfirm(this.state.name.trim());
        this.props.close();
    }

    _cancel() {
        this.props.close();
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this._confirm();
        }
    }
}
RenameDialog.template = "cyllo_analytics.RenameDialog";
RenameDialog.components = { Dialog };
