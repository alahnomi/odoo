/** @odoo-module */
import { browser } from "@web/core/browser/browser";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from '@web/core/utils/hooks';
import { Component, onMounted, onWillUnmount, proxy, signal, useProps } from "@odoo/owl";
export class BarcodeDialog extends Component {
    props = useProps();

    setup() {
        this.videoPreviewRef = signal.ref()
        this.env.dialogData.dismiss = () => this._cancel();
        this.modalRef = signal.ref();
        this.isProcess = false;
        this.sound = useService("barcodeSound");
        this.state = proxy({
            alert : ""
        })
        onWillUnmount(() => {
            if (this.stream) {
                Quagga.stop()
                this.stream.getTracks().forEach((track) => track.stop());
                this.stream = null;
            }
        });
        onMounted(async () => {
            var self = this;
            var video = this.videoPreviewRef()
            const constraints = {
                video: {
                    facingMode: this.props.facingMode
                },
                audio: false,
            };
            try {
                this.stream = await browser.navigator.mediaDevices.getUserMedia(constraints);
                video.srcObject = this.stream;
                video.play()
                Quagga.init({
                    inputStream: {
                        name: "Live",
                        type: "LiveStream",
                        constraints: {
                            video: {
                                facingMode: {
                                    exact: "environment"
                                }
                            }
                        },
                        numOfWorkers: navigator.hardwareConcurrency,
                        target: video,
                    },
                    decoder: {
                        readers: ['code_128_reader']
                    }
                }, function(err) {
                    if (err) {
                        return
                    }
                    Quagga.start();
                })
                Quagga.onDetected(function(result) {
                    var barcode = result.codeResult.code;
                    Quagga.offDetected();
                    Quagga.stop();
                    self.ReadBarcode(barcode)
                    // Get the stream tracks
                });
            } catch (err) {
                this.sound.Danger.play()
                this.videoPreviewRef()?.remove()
                this.state.alert = "Failed to detect webcam. Please ensure that your browser has the required permissions to access your webcam."
            }
        })
    }

    get title() {
        return this.props.title ?? _t("Confirmation");
    }

    get confirmLabel() {
        return this.props.confirmLabel ?? _t("Ok");
    }

    get confirmClass() {
        return this.props.confirmClass ?? "btn-primary";
    }

    /**
     * Function for passing code to the parent component
     */
    ReadBarcode(code) {
        var video = this.videoPreviewRef()
        var tracks = video.srcObject.getTracks();
        tracks.forEach(function(track) {
            track.stop();
        });
        this.props.close();
        this.props.ReadBarcode?.(code);
    }
    /**
     * Function for dismiss dialogue
     */
    async _cancel() {
        return this.execButton(this.props.cancel);
    }
    /**
     * Function for dismiss dialogue
     */
    async OnclickConfirmDialogue() {
        return this.execButton(this.props.confirm);
    }
    /**
     * Function for disabling footer buttons
     */
    setButtonsDisabled(disabled) {
        this.isProcess = disabled;
        if (!this.modalRef()) {
            return; // safety belt for stable versions
        }
        for (const button of [...this.modalRef().querySelectorAll(".modal-footer button")]) {
            button.disabled = disabled;
        }
    }
    /**
     * Function for dismiss dialogue
     */
    async execButton(callback) {
        if (this.isProcess) {
            return;
        }
        this.setButtonsDisabled(true);
        if (callback) {
            let shouldClose;
            try {
                shouldClose = await callback();
            } catch (e) {
                this.props.close();
                throw e;
            }
            if (shouldClose === false) {
                this.setButtonsDisabled(false);
                return;
            }
        }
        this.props.close();
    }
}
BarcodeDialog.components = {
    Dialog
};
BarcodeDialog.template = "BarcodeDialog";
