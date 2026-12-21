import { patch } from "@web/core/utils/patch";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

patch(OrderSummary.prototype, {
    /** Quantity typed on the numpad (or keyboard): warn when it is more than the stock. */
    _setValue(val) {
        if (this.pos.numpadMode === "quantity" && val !== "remove") {
            let line = this.currentOrder.getSelectedOrderline();
            if (line?.combo_parent_id) {
                line = line.combo_parent_id;
            }
            const warning = line?.cyGetStockWarning(val);
            // Warn once for the same line and quantity: the buffer calls this on every key.
            const key = warning && `${line.uuid}:${val}`;
            if (warning && key !== this.cyLastStockWarningKey) {
                this.cyLastStockWarningKey = key;
                // Warn only: the cashier may still sell the requested quantity.
                this.dialog.add(AlertDialog, warning);
            } else if (!warning) {
                this.cyLastStockWarningKey = null;
            }
        }
        return super._setValue(...arguments);
    },

    async updateQuantityNumber(newQuantity) {
        // Warn when the typed quantity is more than the available stock.
        if (newQuantity !== null) {
            let line = this.currentOrder.getSelectedOrderline();
            if (line?.combo_parent_id) {
                line = line.combo_parent_id;
            }
            const warning = line?.cyGetStockWarning(newQuantity);
            if (warning) {
                // Warn only: the cashier may still sell the requested quantity.
                this.dialog.add(AlertDialog, warning);
            }
        }
        return super.updateQuantityNumber(...arguments);
    },
});
