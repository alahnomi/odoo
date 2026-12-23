/** @odoo-module */
import { Component, useProps } from "@odoo/owl";

export class TestResultPanel extends Component {
    props = useProps();
    get hasErrors() {
        return Boolean(this.props.summary?.error);
    }

    get hasWarnings() {
        return Boolean(this.props.summary?.warning);
    }

    toggleMinimize() {
        if (this.props.onToggleMinimize) {
            this.props.onToggleMinimize();
        }
    }
}

TestResultPanel.template = "cyllo_workflow_automation.TestResultPanel";
