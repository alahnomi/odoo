/** @odoo-module */
import { Component, onWillStart } from "@odoo/owl";
import { Record } from "@web/model/record";
import { CharField } from "@web/views/fields/char/char_field";
import { SelectionField } from "@web/views/fields/selection/selection_field";
import { ConfigurationBase } from "../configurationBase/configurationBase.js"
import { TypeToggler } from "../Assists/typeToggler/TypeToggler";
import { CustomDropdown } from "../Assists/dropdown/CustomDropdown";
import { Input } from "@web/core/tree_editor/tree_editor_components";

const EXCEPTION_IMPORT = 'from odoo.exceptions import'
const ERRORS = {
    'UserError': 'UserError',
    'ValidationError': 'ValidationError',
    'AccessError': 'AccessError',
    'MissingError': 'MissingError',
    'AccessDenied': 'AccessDenied',
    'CacheMiss': 'CacheMiss',
    'RedirectWarning': 'RedirectWarning',
}

export class WarningNode extends ConfigurationBase {
    get recordProps() {
        const warning_text = {
             type: "char",
             string: "Warning Text",
        }
        const warning = {
             type: "selection",
             string: "Warning",
        }
        const label = {
            type: "char",
            string: "Label"
        }
        const warning_type = {
            type: "char",
            string: "Warning Type",
        }
        const notification_type = {
            type: "char",
            string: "Notification Type",
        }
        const notification_title = {
            type: "char",
            string: "Notification Title",
        }
        const notification_sticky = {
            type: "boolean",
            string: "Sticky",
        }
        const fields = {
             warning_text,
             warning,
             label,
             warning_type,
             notification_type,
             notification_title,
             notification_sticky,
        }
         return {
             mode: "edit",
             hooks: {
                 onRecordChanged: (record, changes) => {
                    for (var key in changes){
                        this.fieldState[key] = changes[key]
                    }
                 },
             },
             resModel: "node.struct",
             resId: this.props.id,
             fieldNames: fields,
             activeFields: fields,
         };
    }

    onChangeLabel(label){
        const nodeId = this.props.id
        this.env.bus.trigger("CHANGE-LABEL",{label,nodeId});
    }

    get types() {
        return [
            {label: "Error", value: "error"},
            {label: "Notification", value: "notification"},
        ]
    }

    get options() {
        return [
            { label: "Info", value: "info" },
            { label: "Success", value: "success" },
            { label: "Warning", value: "warning" },
            { label: "Danger", value: "danger" },
        ]
    }

    handleUpdate(value, key) {
        this.fieldState[key] = value;
    }

    escapePy(value) {
        // Make a user-typed value safe inside a single- or double-quoted Python string.
        return String(value ?? "")
            .replace(/\\/g, "\\\\")
            .replace(/"/g, '\\"')
            .replace(/'/g, "\\'")
            .replace(/\r/g, "\\r")
            .replace(/\n/g, "\\n");
    }

    generateCode() {
        if (this.fieldState.warning && this.fieldState.warning_text && this.fieldState.warning_type === "error") {
            this.props.updateImports({ parent: EXCEPTION_IMPORT, child: this.fieldState.warning, nodeId: this.props.id })
            return `raise ${this.fieldState.warning}("${this.escapePy(this.fieldState.warning_text)}")`
        }
        else if (this.fieldState.warning_type === "notification") {
            const sticky = this.fieldState.notification_sticky === true ? 'True' : 'False';
            // Odoo's built-in "simple_notification" bus message, shown to the
            // user who triggered the workflow.
            return `env.user._bus_send('simple_notification', {
    'title': '${this.escapePy(this.fieldState.notification_title)}',
    'type': '${this.escapePy(this.fieldState.notification_type)}',
    'message': '${this.escapePy(this.fieldState.warning_text)}',
    'sticky': ${sticky},
})
`
        }
        return ""
    }

    captureRecord(record) {
        // Keep a handle on the form record so validation sees exactly what the user sees.
        this._record = record;
        return "";
    }

    syncFromRecord() {
        const data = this._record && this._record.data;
        if (!data) {
            return;
        }
        for (const key of ["label", "warning", "warning_text"]) {
            const value = data[key];
            if (value && !this.fieldState[key]) {
                this.fieldState[key] = value;
            }
        }
    }

    syncFromDom() {
        // Last resort: read what is actually typed in the dialog, in case the
        // value was never committed to the record (e.g. Confirm clicked straight
        // after typing, before the input's change event was processed).
        const root = this.modalRef && this.modalRef();
        if (!root) {
            return;
        }
        for (const key of ["label", "warning_text"]) {
            const input = root.querySelector(`input[id="${key}"], textarea[id="${key}"]`);
            const value = input && input.value;
            if (value && value.trim() && !(this.fieldState[key] && this.fieldState[key].trim())) {
                this.fieldState[key] = value;
            }
        }
    }

    validateForm() {
        if (!this.fieldState.warning_type) {
            this.fieldState.warning_type = "error";
        }
        this.syncFromRecord();
        this.syncFromDom();
        if (this.fieldState.warning_type === "error" && !this.fieldState.warning) {
            // The dropdown shows "User Error" first, so treat an untouched dropdown as that.
            this.fieldState.warning = "UserError";
        }
        const { warning, warning_text, label, notification_type, notification_title, warning_type  } = this.fieldState;
        const errors = {};

        if (!label || label === '' || label.trim() === "") {
            errors.label = "Label must be a non-empty string.";
        }
        if (warning_type === "error"){
            if (!warning) {
                errors.warning = "Please select warning.";
            }
        } else {
            if (!notification_type) {
                errors.notification_type = "Please select type.";
            }
            if (!notification_title || notification_title === '' || notification_title.trim() === "") {
                errors.notification_title = "Title must be a non-empty string.";
            }
        }

        if (!warning_text || warning_text === "" || warning_text.trim() === "") {
            errors.warning_text = "Set Warning text.";
        }

        if (Object.keys(errors).length > 0) {
            return { isValid: false, errors };
        }

        return { isValid: true };
    }
}

WarningNode.template = "WarningNode";
WarningNode.components = { ...ConfigurationBase.components, SelectionField, CharField, Record, TypeToggler, CustomDropdown, Input };