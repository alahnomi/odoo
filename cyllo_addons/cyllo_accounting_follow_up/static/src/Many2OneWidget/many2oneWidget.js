/* @odoo-module */
import { registry } from '@web/core/registry';
import { Component, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";


export class Many2OneButton extends Component {
    static template = "Many2OneButtonTemplate"
    props = useProps();

    setup(){
        this.orm = useService("orm");
    }

    async onClickFollowupAction() {
        if (this.canClick) {
            await this.orm.call(
                this.props.record.resModel,
                'many2one_action',
                [this.props.record.resId]
            );
            // v19: reload model data and re-render the view
            await this.props.record.model.load();
            this.props.record.model.notify();
        }
    }

    get canClick() {
        // v19: `props.mode` was removed; use `props.readonly` (Boolean) instead
        return this.props.clickable;
    }
    get followupLabel() {
    const value = this.props.record.data[this.props.name];
    if (!value) {
        return "";
    }
    return Array.isArray(value) ? value[1] : value.display_name;
}
}

export const many2oneField = {
    component: Many2OneButton,
    supportedTypes: ["many2one"],
    extractProps: (fieldInfo, dynamicInfo) => ({
        clickable: fieldInfo.options?.clickable !== undefined ? fieldInfo.options.clickable : true,
    }),
};

registry.category("fields").add("many2one_button", many2oneField);
