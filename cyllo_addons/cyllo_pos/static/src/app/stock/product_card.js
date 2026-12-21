import { patch } from "@web/core/utils/patch";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { _t } from "@web/core/l10n/translation";
import { formatStockQty } from "./stock_utils";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },

    /** Text of the low stock badge, empty when the stock is not low. */
    get cyLowStockText() {
        if (this.props.isComboPopup) {
            return "";
        }
        const qty = this.pos.cyGetLowStockQty(this.props.product);
        return qty === null ? "" : _t("Only %s left", formatStockQty(qty));
    },

    /** The card of a product without stock stays enabled and only shows a badge. */
    get cyIsOutOfStock() {
        return !this.props.isComboPopup && this.pos.cyIsOutOfStock(this.props.product);
    },
});
