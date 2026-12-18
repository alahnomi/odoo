/** @odoo-module */

import { ModelFieldSelectorPopover } from "@web/core/model_field_selector/model_field_selector_popover";
import { onWillDestroy, useProps } from "@odoo/owl";

export class StudioFieldSelectorPopover extends ModelFieldSelectorPopover{

    props = useProps();
    setup(){
        super.setup();
        onWillDestroy(() => {
            this.props.complete();
        });
    }

    selectField(field) {
        const result = super.selectField(field);
        if (result) {
            return result;
        }
        this.props.complete(this.state.page.path);
    }

}