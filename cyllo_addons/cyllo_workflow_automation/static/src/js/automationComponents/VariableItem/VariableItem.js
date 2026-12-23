/** @odoo-module */
import { Component, useProps } from "@odoo/owl";

export class VariableItem extends Component {
    props = useProps();
    /**
     * Component representing a single variable item.
     * Displays the variable's name and type, with optional edit and delete actions.
     */
    onDetailsClick() {
        this.props.selectVariable()
    }

    onEditClick() {
        this.props.edit();
    }

    onDeleteClick() {
        this.props.delete();
    }
}

VariableItem.template = 'VariableItem';
