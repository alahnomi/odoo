import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import {
    STOCK_EPSILON,
    buildStockWarning,
    getAvailableQty,
    getLowStockQuantity,
    isStockCheckEnabled,
    isStockTrackingEnabled,
} from "./stock_utils";

patch(PosStore.prototype, {
    /** True when the product (template or variant) has no stock left to sell. */
    cyIsOutOfStock(product) {
        if (!product || !isStockCheckEnabled(this.models)) {
            return false;
        }
        const template = product.product_tmpl_id || product;
        if (!template.is_storable) {
            return false;
        }
        const variants = template.product_variant_ids || [];
        return (
            variants.length > 0 &&
            variants.every((variant) => getAvailableQty(this.models, variant) <= STOCK_EPSILON)
        );
    },

    /**
     * Quantity left of a product when it is below the low stock quantity (but not
     * out of stock), null otherwise.
     */
    cyGetLowStockQty(product) {
        const threshold = getLowStockQuantity(this.models);
        if (!product || !(threshold > 0)) {
            return null;
        }
        const template = product.product_tmpl_id || product;
        if (!template.is_storable) {
            return null;
        }
        const variants = template.product_variant_ids || [];
        if (!variants.length) {
            return null;
        }
        const available = variants.reduce(
            (sum, variant) => sum + getAvailableQty(this.models, variant),
            0
        );
        return available > STOCK_EPSILON && available < threshold ? available : null;
    },

    async addLineToOrder(vals, order, opts = {}, configure = true) {
        const line = await super.addLineToOrder(...arguments);
        if (line) {
            this.cyEnforceStock(line);
        }
        return line;
    },

    /**
     * The line was just added / merged: when the order now asks for more than the
     * available stock, warn the cashier. The sale is not blocked.
     */
    cyEnforceStock(line) {
        const info = line.cyGetStockInfo();
        if (!info || line.getQuantity() <= 0) {
            return;
        }
        const requested = info.others + line.getQuantity();
        if (requested <= info.available + STOCK_EPSILON) {
            return;
        }
        this.dialog.add(AlertDialog, buildStockWarning(info.product, info.available - info.others, requested));
    },

    /** Reload the on hand quantity of the given products from the server. */
    async cyRefreshStock(productIds) {
        const ids = [...new Set(productIds)].filter(Boolean);
        if (!ids.length || this.data.network.offline) {
            return;
        }
        try {
            const quantities = await this.data.call("product.product", "get_pos_stock_quantities", [
                this.config.id,
                ids,
            ]);
            for (const [id, qty] of Object.entries(quantities || {})) {
                const product = this.models["product.product"].get(Number(id));
                if (product) {
                    product.qty_available = qty;
                }
            }
        } catch {
            // Offline or server error: keep the last known stock.
        }
    },

    async afterProcessServerData() {
        const result = await super.afterProcessServerData(...arguments);
        // The products kept in the browser cache carry the stock of the previous
        // load (a stock move does not change the product): read it again.
        if (isStockTrackingEnabled(this.models)) {
            await this.cyRefreshStock(
                this.models["product.product"]
                    .filter((product) => product.product_tmpl_id?.is_storable)
                    .map((product) => product.id)
            );
        }
        return result;
    },

    async postSyncAllOrders(orders) {
        const result = await super.postSyncAllOrders(...arguments);
        if (isStockTrackingEnabled(this.models)) {
            await this.cyRefreshStock(
                (orders || []).flatMap((order) => order.lines.map((line) => line.product_id?.id))
            );
        }
        return result;
    },
});
