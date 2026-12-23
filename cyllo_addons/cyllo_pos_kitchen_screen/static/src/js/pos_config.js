import { patch } from "@web/core/utils/patch";
import { PosConfig } from "@point_of_sale/app/models/pos_config";

patch(PosConfig.prototype, {
    /**
     * The restaurant "Order" button only shows for products of the categories
     * of a preparation printer. A shop that sends its orders to the Kitchen
     * Screen needs no printer: use the categories of its kitchen screen (all
     * the categories when the screen has none).
     *
     * @override
     */
    get preparationCategories() {
        const categories = super.preparationCategories;
        if (categories.size || !this._kitchen_screen) {
            return categories;
        }
        const ids = this._kitchen_categ_ids?.length
            ? this._kitchen_categ_ids
            : this.models["pos.category"].map((category) => category.id);
        return new Set(ids);
    },
});
