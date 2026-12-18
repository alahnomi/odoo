/** @odoo-module */
import { registry } from '@web/core/registry';
import { useService } from "@web/core/utils/hooks";
import { onWillStart, proxy, Component, markup, onMounted, signal, status, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class ValidateQualityAction extends Component {
    static components = { Dialog }
    props = useProps();
    qcInstruction = signal.ref();
    setup() {

        this.orm = useService("orm");
        this.action = useService("action")
        this.notification = useService("notification");
        this.state = proxy({
            addNote: false,
            qualityCheckNote: false,
            qcStatus: false,
            qcValue: false,
            checkValue: false,
            imageSrc: false,
            isBlocked: false,
            blockerName: '',
        })

        onWillStart(async () => {
            if (this.qcAction.blocked_by_id) {
                const results = await this.orm.searchRead("quality.check.line", [
                    ["quality_check_id", "=", this.qcAction.quality_check_id[0]],
                    ["quality_inspection_id", "=", this.qcAction.blocked_by_id[0]]
                ], ["is_checked", "inspection_action_id"]);
                if (results.length > 0 && !results[0].is_checked) {
                    this.state.isBlocked = true;
                    this.state.blockerName = results[0].inspection_action_id[1];
                }
            }
        });

        onMounted(() => {
            if (this.qcAction.instruction) {
                this.qcInstruction().addEventListener("click", (ev) => {
                    this.action.doAction({
                        type: 'ir.actions.client',
                        tag: 'quality_instruction_action',
                        target: 'new',
                        params: {
                            instruction: this.qcAction.instruction,
                        }
                    });
                });
            }
        })
    }

    // Props cannot be reassigned in Owl 3: normalise them through getters.
    get qcAction() {
        const qcAction = this.props.quality_check_action;
        return Array.isArray(qcAction) ? qcAction[0] : qcAction;
    }
    get qualityCheck() {
        const qualityCheck = this.props.quality_check;
        return Array.isArray(qualityCheck) ? qualityCheck[0] : qualityCheck;
    }
    addNote() {
        this.state.addNote = true
    }

    onImageChange(event) {
        const file = event.target.files[0];
        if (file) {
            const validImageTypes = ['image/jpeg', 'image/png', 'image/gif'];
            if (validImageTypes.includes(file.type)) {
                const reader = new FileReader();

                // Set the image preview once the file is read
                reader.onload = (e) => {
                    this.state.imageSrc = e.target.result;
                    this.state.qcValue = e.target.result; // Store image data in qcValue for validation
                };

                // Read the image file as a data URL
                reader.readAsDataURL(file);
            } else {
                alert('Please upload a valid image file.');
            }
        } else {
            alert('No file selected.');
        }
    }

    get getInstruction() {
        return markup(this.qcAction.instruction.replace(/<img/g, '<img class="instruction-img"'))
    }

    passCheck() {
        this.state.checkValue = 'pass'
        this.validateQualityCheck()
    }

    failCheck() {
        this.state.checkValue = 'fail'
        this.validateQualityCheck()
    }

    async validateQualityCheck() {
        const type = this.qcAction.inspection_type_id[1];
        const isValueEmpty = this.state.qcValue === false ||
            this.state.qcValue === null ||
            this.state.qcValue === undefined ||
            String(this.state.qcValue).trim() === '';

        if (['Take a picture', 'Measure'].includes(type) && isValueEmpty) {
            this.notification.add(_t(`The value for the inspection action ${this.qcAction.inspection_action_id[1]} is required.`), {
                type: "danger",
            });
            return;
        }

        let finalValue = this.state.qcValue;
        if (type === 'Take a picture') {
            finalValue = `${this.state.checkValue}|${this.state.qcValue}`;
        } else if (!['Measure'].includes(type)) {
            finalValue = this.state.checkValue;
        }
        this.state.qcStatus = await this.orm.call("quality.check.line", "validate_quality_actions", [this.qcAction.id, finalValue, this.state.qualityCheckNote])
        if (status(this) !== "destroyed") {
            this.env.bus.trigger("RELOAD_QC_DATA")
            this.handleModalClose()
        }
    }

    handleModalClose() {
        this.props.close()
        this.props.handleModalClose?.({
            status: this.state.qcStatus
        })
    }
}
ValidateQualityAction.template = 'ValidateQualityAction';
registry.category("actions").add("validate_quality_action", ValidateQualityAction);