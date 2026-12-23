import { patch } from "@web/core/utils/patch";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { FloorScreen } from "@pos_restaurant/app/screens/floor_screen/floor_screen";

FloorScreen.components = { ...FloorScreen.components, Dropdown };

patch(FloorScreen.prototype, {
    getOccupiedTables() {
        return this.pos.models["restaurant.table"]
            .filter((table) => table.getOrders().length > 0)
            .map((table) => ({
                id: table.id,
                name: table.table_number,
                floor: table.floor_id?.name,
                duration: table.orderDuration() || "< 1'",
            }))
            .sort((a, b) => String(a.name).localeCompare(String(b.name), undefined, { numeric: true }));
    },
});
