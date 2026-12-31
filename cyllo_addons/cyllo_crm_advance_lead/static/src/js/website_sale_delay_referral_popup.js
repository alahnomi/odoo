/** @odoo-module **/
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ProductReferral extends Interaction {
    static selector = "#referral_modal";
    dynamicContent = {
        "#refer": { "t-on-click": this.onReferClick },
        "#close": { "t-on-click": this.onCloseClick },
    };

    start() {
        if (this.el.querySelector("#is_referral").value) {
            this.waitForTimeout(() => {
                this.el.querySelector("#location_temp").style.display = "block";
            }, 1000);
        }
    }

    onReferClick() {
        const orderId = this.el.querySelector("#order").value;
        window.location.href = `/referral?order_id=${orderId}`;
    }

    onCloseClick() {
        this.el.querySelector("#location_temp").style.display = "none";
    }
}

registry.category("public.interactions").add("cyllo_crm_advance_lead.product_referral", ProductReferral);
