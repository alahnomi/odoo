/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import {
    Many2ManyTagsField,
    many2ManyTagsField,
} from "@web/views/fields/many2many_tags/many2many_tags_field";

/**
 * Many2many tags whose tags open their record in a popup form, so an agent,
 * skill or tool can be checked or edited without leaving the current form.
 */
export class LinkTagsField extends Many2ManyTagsField {
    setup() {
        super.setup();
        this.dialog = useService("dialog");
    }

    /** Add a click handler that opens the tag's record in a dialog. */
    getTagProps(record) {
        return {
            ...super.getTagProps(record),
            onClick: (ev) => {
                ev.stopPropagation();
                this.dialog.add(FormViewDialog, {
                    resModel: this.relation,
                    resId: record.resId,
                    title: record.data.display_name,
                    preventCreate: true,
                    preventEdit: this.props.readonly,
                });
            },
        };
    }
}

registry.category("fields").add("cyllo_ai_link_tags", {
    ...many2ManyTagsField,
    component: LinkTagsField,
});
