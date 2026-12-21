import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(ControlButtons.prototype, {
    /** Open a popup listing the employees and set the chosen one as delivery person. */
    async clickDeliveryPerson() {
        const order = this.currentOrder;
        if (!order) {
            return;
        }
        let employees;
        try {
            employees = await this.pos.data.call("pos.config", "get_delivery_persons", [
                this.pos.config.id,
            ]);
        } catch {
            this.notification.add(_t("Could not load the employees. Check your connection."), {
                type: "warning",
            });
            return;
        }
        const list = [
            {
                id: -1,
                label: _t("None"),
                isSelected: !order.delivery_person_ref,
                item: "none",
            },
            ...employees.map((employee) => ({
                id: employee.id,
                label: employee.name,
                isSelected: order.delivery_person_ref === employee.id,
                item: employee,
            })),
        ];
        const selected = await makeAwaitable(this.dialog, SelectionPopup, {
            list,
            title: _t("Select Delivery Person"),
        });
        if (!selected) {
            return;
        }
        if (selected === "none") {
            order.delivery_person_ref = 0;
            order.delivery_person_name = false;
            this.pos.removeDeliveryCharge(order);
        } else {
            order.delivery_person_ref = selected.id;
            order.delivery_person_name = selected.name;
            await this.pos.syncDeliveryCharge(order);
        }
    },
});
