import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";

patch(PosStore.prototype, {
    /** "Backend" goes back to the Point of Sale shops (kanban) view. */
    redirectToBackend() {
        window.location = "/odoo/point-of-sale";
    },
});
