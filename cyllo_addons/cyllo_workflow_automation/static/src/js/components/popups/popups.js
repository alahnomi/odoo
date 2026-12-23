/** @odoo-module **/
import { withDefaults } from "@cyllo_workflow_automation/js/utils/props_defaults";
import { Component, proxy, onMounted, onWillUnmount, signal, useProps } from "@odoo/owl";
import { LottieAnimation } from "./lottie/lottie"

export class ConfirmationPopup extends Component {
    props = withDefaults(useProps(), {
    showCancel:  true,
    showConfirm: true,
    lottie: false,
    onCancel: () => {},
    onConfirm: () => {},
});
    setup() {
        this.state = proxy({
            isOpen: false,
            isClosing: false
        });
        this.popupRef = signal.ref();

        onMounted(() => {
            this.open();
            document.addEventListener('keydown', this.handleKeyDown);
        });

        onWillUnmount(() => {
            document.removeEventListener('keydown', this.handleKeyDown);
        });
    }

    handleKeyDown = (event) => {
        if (this.state.isOpen) {
            if (event.key === 'Escape') {
                this.onCancel();
            } else if (event.key === 'Enter') {
                this.onConfirm();
            }
        }
    }

    open() {
        this.state.isOpen = true;
        this.state.isClosing = false;
    }

    close() {
        this.state.isClosing = true;
        setTimeout(() => {
            this.state.isOpen = false;
            this.state.isClosing = false;
            this.props.close();
        }, 500);
    }

    onConfirm() {
        this.props.onConfirm();
        this.close();
    }

    onCancel() {
        this.props.onCancel();
        this.close();
    }
}

ConfirmationPopup.template = "cyllo_workflow_automation.ConfirmationPopup";
ConfirmationPopup.components = { LottieAnimation };

