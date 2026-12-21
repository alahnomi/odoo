import { _t } from "@web/core/l10n/translation";

// Quantities are compared with a small tolerance (float products).
export const STOCK_EPSILON = 1e-6;

/** "Out of Stock Warning" setting of the current POS. */
export function isStockCheckEnabled(models) {
    return Boolean(models["pos.config"].getFirst()?.block_out_of_stock);
}

/** "Low Stock Alert" setting of the current POS: the quantity below which a badge is shown, or 0. */
export function getLowStockQuantity(models) {
    const config = models["pos.config"].getFirst();
    return config?.low_stock_alert ? config.low_stock_quantity || 0 : 0;
}

/** The POS needs the stock quantities when any of the stock features is on. */
export function isStockTrackingEnabled(models) {
    return isStockCheckEnabled(models) || getLowStockQuantity(models) > 0;
}

/** Only storable products have a stock that can run out. */
export function isStockControlled(product) {
    return Boolean(product?.product_tmpl_id?.is_storable);
}

/**
 * Quantity already taken by orders that are paid but not yet synchronised: the
 * server stock (qty_available) does not know about them yet.
 */
export function getReservedQty(models, product, excludeOrder) {
    let reserved = 0;
    for (const order of models["pos.order"].filter(
        (o) => o.isUnsyncedPaid && o.state !== "cancel" && o !== excludeOrder
    )) {
        for (const line of order.lines) {
            if (line.product_id?.id === product.id) {
                reserved += line.getQuantity();
            }
        }
    }
    return reserved;
}

/** On hand quantity of a product (variant) that can still be sold in the POS. */
export function getAvailableQty(models, product, excludeOrder) {
    return (product.qty_available || 0) - getReservedQty(models, product, excludeOrder);
}

export function formatStockQty(qty) {
    const rounded = Math.round(qty * 1000) / 1000;
    return String(rounded);
}

/** Warning shown when the requested quantity is more than the available stock. */
export function buildStockWarning(product, available, requested) {
    const name = product.display_name || product.name || "";
    const uom = product.uom_id?.name || product.product_tmpl_id?.uom_id?.name || "";
    const availableQty = Math.max(available, 0);
    if (availableQty <= STOCK_EPSILON) {
        return {
            title: _t("Out of Stock"),
            body: _t("%(product)s is out of stock.", { product: name }),
        };
    }
    return {
        title: _t("Out of Stock"),
        body: _t(
            "%(product)s is out of stock for the requested quantity. Currently available stock is %(qty)s %(uom)s (requested %(requested)s).",
            {
                product: name,
                qty: formatStockQty(availableQty),
                uom,
                requested: formatStockQty(requested),
            }
        ),
    };
}
