/** @odoo-module **/
/**
 * Properties panel for a control panel button (New, Upload RFQ, Add to
 * Shortcuts, Split View, ...).
 *
 * These buttons are not view arch nodes: each one is rendered by a component in
 * the module that owns it, so there is nothing to patch for most of them. The
 * panel therefore shows what the button is and where it comes from, and offers
 * a control only where the change is a real, saveable view edit -- today that
 * is "New", which maps to the `create` attribute of the view root and goes
 * through the same /cyllo_studio/edit/overall_view call as the Attributes tab.
 */
import { Component, proxy, onWillUpdateProps, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

export class ControlPanelButtonProperties extends Component {
    static template = "cyllo_studio.ControlPanelButtonProperties";
    props = useProps();

    setup() {
        this.rpc = rpc;
        this.notification = useService("notification");
        this.state = proxy({
            visible: true,
            saving: false,
        });
        onWillUpdateProps(() => {
            this.state.visible = true;
        });
    }

    /** The button is backed by the view arch and can actually be saved. */
    get isEditable() {
        return Boolean(this.props.archAttribute);
    }

    get viewType() {
        return this.props.viewType || this.props.viewDetails?.viewType || "";
    }

    /**
     * Hide or show an arch-backed control panel button.
     *
     * `create="false"` on the view root is what removes "New" from the control
     * panel, exactly like the Attributes tab's "Can Create" switch.
     */
    async toggleVisible(ev) {
        const enabled = ev.target.checked;
        this.state.saving = true;
        try {
            await this.rpc("/cyllo_studio/edit/overall_view", {
                method: "edit_overallView",
                args: [{
                    model: this.props.model || this.props.viewDetails?.model,
                    view_type: this.viewType,
                    view_id: this.props.viewDetails?.viewId,
                }],
                kwargs: {
                    value: enabled,
                    attr: this.props.archAttribute,
                    path: `/${this.viewType}`,
                    order: null,
                },
            });
            this.state.visible = enabled;
            this.notification.add(_t("Exit Studio to see the change."), {
                title: _t("Saved"),
                type: "success",
            });
        } catch {
            ev.target.checked = !enabled;
            this.notification.add(_t("The button could not be updated."), {
                type: "danger",
            });
        } finally {
            this.state.saving = false;
        }
    }
}
