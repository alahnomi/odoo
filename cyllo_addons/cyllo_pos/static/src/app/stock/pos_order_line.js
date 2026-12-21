import { patch } from "@web/core/utils/patch";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import {
    STOCK_EPSILON,
    buildStockWarning,
    getAvailableQty,
    isStockCheckEnabled,
    isStockControlled,
} from "./stock_utils";

patch(PosOrderline.prototype, {
    /**
     * Stock figures of this line, or null when the stock is not controlled for it
     * (feature disabled, service / consumable, tracked, combo, return, refund...).
     */
    cyGetStockInfo() {
        const order = this.order_id;
        const product = this.product_id;
        if (
            !isStockCheckEnabled(this.models) ||
            !isStockControlled(product) ||
            product.product_tmpl_id.isTracked?.() ||
            this.isPartOfCombo?.() ||
            this.refunded_orderline_id ||
            order?.preset_id?.is_return
        ) {
            return null;
        }
        const others = order.lines
            .filter(
                (line) =>
                    line !== this &&
                    line.product_id?.id === product.id &&
                    !line.refunded_orderline_id &&
                    line.getQuantity() > 0
            )
            .reduce((sum, line) => sum + line.getQuantity(), 0);
        return { product, others, available: getAvailableQty(this.models, product, order) };
    },

    /**
     * Warning (title / body) when setting `quantity` on this line would sell more
     * than the available stock, null otherwise. Only increases are checked.
     */
    cyGetStockWarning(quantity) {
        const quant = typeof quantity === "number" ? quantity : parseFloat(quantity || 0);
        if (!(quant > 0) || quant <= this.qty + STOCK_EPSILON) {
            return null;
        }
        const info = this.cyGetStockInfo();
        if (!info || info.others + quant <= info.available + STOCK_EPSILON) {
            return null;
        }
        return buildStockWarning(info.product, info.available - info.others, info.others + quant);
    },
});
