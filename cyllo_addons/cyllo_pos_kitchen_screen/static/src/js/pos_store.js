import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

patch(PosStore.prototype, {
    /**
     * Once the restaurant "Order" button is pressed, also push the order to
     * the kitchen screen. The order is synced first so the server knows it.
     *
     * @override
     */
    async sendOrderInPreparationUpdateLastChange(order, opts = {}) {
        if (this.config.module_pos_restaurant && !opts.cancelled) {
            await this.syncAllOrders({ orders: [order] });
            if (typeof order.id === "number") {
                const accepted = await this.data.call("pos.order", "send_to_kitchen", [[order.id]]);
                if (accepted === false) {
                    this.dialog.add(AlertDialog, {
                        title: _t("Order is Completed"),
                        body: _t("This order is completed, please create a new order."),
                    });
                    return;
                }
            }
        }
        return await super.sendOrderInPreparationUpdateLastChange(order, opts);
    },
});
