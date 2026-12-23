/** @odoo-module */
import { proxy } from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {Record} from "@web/model/record";
import {Many2OneField} from "@web/views/fields/many2one/many2one_field";
import {Select, Input} from "@web/core/tree_editor/tree_editor_components";
import {ConfigurationBase} from "../configurationBase/configurationBase";
import {Many2XAutocomplete} from "@web/views/fields/relational_utils";
import {FormViewDialog} from "@web/views/view_dialogs/form_view_dialog";
import {Dropdown} from "@web/core/dropdown/dropdown";
import {DropdownItem} from "@web/core/dropdown/dropdown_item";
import {CustomDropdown} from "../Assists/dropdown/CustomDropdown";

export class MailNode extends ConfigurationBase {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        this.emailState = proxy({
            mailTemp: ""
        })
        this.state = proxy({
            templateId: false,
            applyModel: false,
        })
    }

    setLabel(label) {
        this.fieldState.label = label
        const nodeId = this.props.id
        this.env.bus.trigger("CHANGE-LABEL", {label, nodeId});
    }

    get getLabel() {
        return this.fieldState.label || ""
    }

    getDomain() {
        return [["model_id", "=", this.getModelId]]
    }

    get getModelId() {
        const modelId = this.variables.find(variable => variable.id === this.fieldState.mail_record?.value)
        return modelId?.modelId || false
    }

    get getModel() {
        return this.fieldState.mail_record?.value || ""
    }

    get getTemplate() {
        return this.fieldState.mail_template?.name || ''
    }

    get getRecords() {
        let variables = []
        this.variables.forEach(variable => {
            variable.variable_type === 'record' && variable.modelId ? variables.push({
                value: variable.id,
                label: variable.variable_name
            }) : null
        })
        return variables
    }

    updateObject(record) {
        this.fieldState.mail_record = this.getRecords.find((item) => item.value === record)
        if (!this.fieldState.mail_template) {
            this.fieldState.mail_template = {}
        }
        this.fieldState.mail_template.name = ""
        this.fieldState.mail_template.id = false
        this.getDomain()
    }

    /** Opens the selected mail template (recipients, subject, body, attachments) to edit it. */
    onEditTemplate() {
        const templateId = this.fieldState.mail_template?.id
        if (!templateId) {
            return
        }
        this.dialogService.add(FormViewDialog, {
            resModel: "mail.template",
            resId: templateId,
            title: _t("Edit Template"),
            onRecordSaved: async (record) => {
                // keep the name shown in the node in sync with the saved template
                this.fieldState.mail_template.name = record.data.name || record.data.display_name
            },
        })
    }

    onSelectMail(ev) {
        if (!this.fieldState.mail_template) {
            this.fieldState.mail_template = {}
        }
        this.fieldState.mail_template.name = ev[0]?.display_name
        this.fieldState.mail_template.id = ev[0]?.id
    }

    generateCode() {
        const {mail_record, mail_template} = this.fieldState
        const Record = this.variables.find(variable => variable.id === mail_record?.value)
        // Identifies this node inside the generated code (used to send a mail
        // only once per run).
        const nodeKey = JSON.stringify(String(this.props.id || this.props.nodeId || 'mail'));
        // Sent once per (node, template, record) in a run, even when the
        // same node is reached twice (see _wf_sent_mails in work.auto).
        return `_mail_key = (${nodeKey}, ${mail_template.id}, ${Record?.variable_name}.id)\n`
            + `if _mail_key not in _wf_sent_mails:\n`
            + `    _wf_sent_mails.add(_mail_key)\n`
            + `    template = env["mail.template"].browse(${mail_template.id})\n`
            + `    mail_id = template.send_mail(${Record?.variable_name}.id, force_send=False)\n`
            + `    env['mail.mail'].sudo().browse(mail_id).send()`
    }

    validateForm() {
        const {mail_record, mail_template, label} = this.fieldState;
        const errors = {};
        !label ? errors.label = "Label field must be a non-empty." : false
        if (!mail_record) {
            errors.mail_record = "Record must be a non-empty.";
        }
        if (!mail_template?.id) {
            errors.mail_template = "Template must be a non-empty.";
        }
        if (Object.keys(errors).length > 0) {
            return {isValid: false, errors};
        }
        return {isValid: true};
    }
}

MailNode.template = "MailNode";
MailNode.components = {
    ...ConfigurationBase.components,
    Many2OneField,
    Record,
    Select,
    Input,
    Many2XAutocomplete,
    Dropdown,
    DropdownItem,
    CustomDropdown,
};
