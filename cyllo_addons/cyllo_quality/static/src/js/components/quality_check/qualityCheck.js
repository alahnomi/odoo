/** @odoo-module **/
import { useService, useBus } from "@web/core/utils/hooks";
import { Component, onWillStart, proxy, signal, status, useListener, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import { QualityAction } from "@cyllo_quality/js/components/qualityAction/qualityAction";

export class QualityCheck extends Component {
    static components = { QualityAction }
    props = useProps();
    root = signal.ref();
    setup() {
        useListener(document, "click", (ev) => this.handleExternalClick(ev));
        if (this.env.bus) {
            useBus(this.env.bus, "GET_QUALITY_ACTIONS", () => {
                this.state.isActive = true;
                this.getActions();
            });
            useBus(this.env.bus, "RELOAD_QC_DATA", () => {
                if (status(this) !== "destroyed") {
                    this.getActions();
                }
            });
        }
        useLayoutEffect(() => {
            this.state.isActive = false
            this.getActions()
        }, () => [this.props.resId])

        this.orm = useService("orm");
        this.state = proxy({
            qualityActions: false,
            modalOpen: false,
            isActive: false,
        })
        this.actionsRequestId = 0

        onWillStart(async () => {
            await this.getActions()
        })
    }
    handleExternalClick(ev) {
        if (this.root() && !this.root().contains(ev.target) && !this.state.modalOpen) {
            this.state.isActive = false
        }
    }

    handleModalToggle(value) {
        this.state.modalOpen = value
    }

    handleToggler() {
        this.state.isActive = !this.state.isActive
    }

    async getActions() {
        if (status(this) !== 'destroyed') {
            const requestId = ++this.actionsRequestId;
            const qualityCheckIds = this.props.qualityCheckIds?.length
                ? this.props.qualityCheckIds
                : (this.props.resId ? [this.props.resId] : []);
            this.state.qualityActions = [];
            const qualityActions = qualityCheckIds.length
                ? await this.orm.call("quality.check", "get_quality_check_actions", [qualityCheckIds])
                : [];
            if (status(this) !== 'destroyed' && requestId === this.actionsRequestId) {
                this.state.qualityActions = qualityActions;
            }
        }
    }
}

QualityCheck.template = "QualityCheck";
