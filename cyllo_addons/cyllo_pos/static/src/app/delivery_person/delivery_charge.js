import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosStore } from "@point_of_sale/app/services/pos_store";

patch(PosStore.prototype, {
    /** The Delivery Charge template, when this shop sells delivery. */
    get deliveryTemplate() {
        if (!this.config.delivery_management || !this.config.delivery_charge_per_km) {
            return undefined;
        }
        return this.models["product.product"].get(this.config._delivery_product_id)
            ?.product_tmpl_id;
    },

    /** Special products are hidden: keep the Delivery Charge visible. */
    getExcludedProductIds() {
        const templateId = this.deliveryTemplate?.id;
        return super.getExcludedProductIds().filter((id) => id !== templateId);
    },

    /** Also list it in shops limited to some categories or without products. */
    get productsToDisplay() {
        const products = super.productsToDisplay;
        const template = this.deliveryTemplate;
        if (
            !template ||
            this.searchProductWord.trim() ||
            this.selectedCategory?.id ||
            products.some((product) => product.id === template.id)
        ) {
            return products;
        }
        return [...products, template];
    },

    getDeliveryLine(order) {
        const productId = this.config._delivery_product_id;
        return order?.lines.find(
            (line) => line.product_id?.id === productId && !line.refunded_orderline_id
        );
    },

    /** Price of the delivery to the customer, or undefined after a warning. */
    async fetchDeliveryCharge(partner) {
        try {
            const charge = await this.data.call("pos.config", "get_delivery_charge", [
                this.config.id,
                partner.id,
            ]);
            if (charge.estimated) {
                this.notification.add(
                    _t(
                        "Estimated distance: the exact location of %s is unknown. Set its latitude and longitude for an accurate charge.",
                        charge.estimated
                    ),
                    { type: "warning" }
                );
            }
            return charge;
        } catch (error) {
            this.notification.add(
                error.data?.message ||
                    _t("Could not compute the delivery charge. Check your connection."),
                { type: "danger" }
            );
        }
    },

    setDeliveryCharge(line, charge) {
        line.setUnitPrice(charge.price);
        line.price_type = "manual";
        line.customer_note = _t("Distance: %s km", charge.distance);
    },

    async addLineToOrder(vals, order, opts = {}, configure = true) {
        const template = this.deliveryTemplate;
        const addsDelivery =
            template &&
            !("price_unit" in vals) &&
            (vals.product_tmpl_id?.id ?? vals.product_tmpl_id) === template.id;
        if (!addsDelivery) {
            return super.addLineToOrder(vals, order, opts, configure);
        }
        if (!order.getPartner()) {
            await this.selectPartner(order);
        }
        if (!order.getPartner()) {
            this.notification.add(_t("Select a customer to compute the delivery charge."), {
                type: "warning",
            });
            return;
        }
        return this.syncDeliveryCharge(order, true);
    },

    setPartnerToCurrentOrder(partner) {
        super.setPartnerToCurrentOrder(partner);
        this.syncDeliveryCharge(this.getOrder());
    },

    removeDeliveryCharge(order) {
        const line = this.getDeliveryLine(order);
        if (line) {
            order.removeOrderline(line);
        }
    },

    /**
     * Add or reprice the delivery charge once the order has a customer and a
     * delivery person (or `force`, when the product is tapped). The calls are
     * queued so that two of them never add two lines.
     */
    syncDeliveryCharge(order, force = false) {
        const run = () => this._syncDeliveryCharge(order, force);
        this.deliveryQueue = (this.deliveryQueue || Promise.resolve()).then(run, run);
        return this.deliveryQueue;
    },

    async _syncDeliveryCharge(order, force) {
        const template = this.deliveryTemplate;
        if (!template || !order || order.finalized || order.getHasRefundLines()) {
            return;
        }
        const partner = order.getPartner();
        if (!partner) {
            this.removeDeliveryCharge(order);
            return;
        }
        if (!force && !order.delivery_person_ref && !this.getDeliveryLine(order)) {
            return;
        }
        const charge = await this.fetchDeliveryCharge(partner);
        // The order may have changed while waiting: a queued call handles it.
        if (order.finalized || order.getPartner()?.id !== partner.id) {
            return;
        }
        if (!charge) {
            this.removeDeliveryCharge(order);
            return;
        }
        let line = this.getDeliveryLine(order);
        if (!line) {
            const selected = order.getSelectedOrderline();
            line = await super.addLineToOrder(
                { product_tmpl_id: template, qty: 1, price_unit: charge.price },
                order,
                {},
                false
            );
            // Added in the background: keep the numpad on the cashier's line.
            if (!force && selected) {
                this.selectOrderLine(order, selected);
            }
        }
        if (line) {
            this.setDeliveryCharge(line, charge);
        }
        return line;
    },
});
