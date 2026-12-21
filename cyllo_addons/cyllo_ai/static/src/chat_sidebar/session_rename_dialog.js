/** @odoo-module **/
import { Component, onMounted, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

export class SessionRenameDialog extends Component {
    static template = "cyllo_ai.SessionRenameDialog";
    static components = { Dialog };
    props = useProps({
        initialTitle: t.string().optional(""),
        onSave: t.function(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({
            title: this.props.initialTitle,
            saving: false,
        });
        this.inputRef = signal.ref();
        onMounted(() => {
            this.inputRef()?.focus();
            this.inputRef()?.select();
        });
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.save();
        }
    }

    async save() {
        const title = this.state.title.trim();
        if (!title || this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onSave(title);
        } finally {
            this.state.saving = false;
        }
        this.props.close();
    }
}
