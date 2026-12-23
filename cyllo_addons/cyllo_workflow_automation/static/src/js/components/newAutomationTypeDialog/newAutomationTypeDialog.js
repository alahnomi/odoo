/** @odoo-module */

import { Dialog } from "@web/core/dialog/dialog";
import { Component, useProps } from "@odoo/owl";

export class NewAutomationTypeDialog extends Component {
    props = useProps();
    onChoose(isReusable) {
        this.props.onSelect(isReusable);
        this.props.close();
    }

    onDiscard() {
        if (this.props.onDiscard) {
            this.props.onDiscard();
        }
        this.props.close();
    }
}

NewAutomationTypeDialog.template = "NewAutomationTypeDialog";
NewAutomationTypeDialog.components = { Dialog };
