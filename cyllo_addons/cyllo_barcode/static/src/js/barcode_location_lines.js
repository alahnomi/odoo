/** @odoo-module */
import { Component, onPatched, proxy, signal, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import {useService} from "@web/core/utils/hooks";
import {Dropdown} from "@web/core/dropdown/dropdown";
import {DropdownItem} from "@web/core/dropdown/dropdown_item";

export class CylloBarcodeLocationLines extends Component {
    props = useProps();

    setup() {
        this.root = signal.ref()
        this.state = proxy({
            transfer: [],
            move_lines: [],
            destination: "",
            quantity_to_add: false,
            overall_qty: 0,
        })
        this.actionService = useService("action")
        this.orm = useService("orm")
        useLayoutEffect(() => {
            this.updateState(this.props)
        }, () => [this.props.transfer, this.props.destination])
    }

    updateState(props) {
        Object.assign(this.state, {
            transfer: props.transfer,
            move_lines: props.transfer.move_line_ids,
            destination: props.destination,
            quantity_to_add: props.transfer.product_uom_qty,
            overall_qty: props.transfer.overall_qty,
        })
    }

    /**
     * Function trigger 'barcode-cancel-stock-quantity' bus for removing data from the Barcode product view c
     */
    _onclickCancel() {
        this.env.bus.trigger('barcode-cancel-stock-move', {
            id: this.state.transfer.id,
            resModel:  this.state.transfer.res_model,
        });
    }

    /**
     * Function for increment or decrement the quantity of the record by 1
     */
    async _onClickExternalOperation(operation) {
        if (this.props.transfer.res_model === "stock.move.line") {
            const newQuantity = operation === 'minus'
                ? this.state.transfer.line_quantity - 1 // Ensure the quantity doesn't go below 1
                : this.state.transfer.line_quantity + 1;
            await this.orm.write('stock.move.line', [this.state.transfer.id], {
                'quantity': newQuantity,
            });
            this.state.transfer.line_quantity = newQuantity;
            await this.props.notify()
        } else {
           if (operation === "add") {
                await this.orm.call("barcode.management", "add_move_line_by_one", [this.state.transfer.id])
                await this.props.notify()
           }
           else{
                this.props.showNotification("Quantity cannot be negative")
           }
        }

    }

    handleEditLine() {
        const transfer = this.props.transfer;
        const options = { onClose: async () => await this.props.notify() };
        const form = (resModel, resId, name) => ({
            type: 'ir.actions.act_window',
            name,
            target: 'new',
            res_model: resModel,
            res_id: resId,
            context: { barcode_edit_line: true },
            views: [[false, 'form']],
        });
        if (transfer.res_model !== "stock.move") {
            // the card is a stock.move.line
            return this.actionService.doAction(form("stock.move.line", transfer.id, 'Stock Move Line'), options);
        }
        // the card is a stock.move: its core form is read-only, so edit its move line(s)
        const lineIds = (transfer.move_line_ids || []).map((line) => line.id);
        if (lineIds.length === 1) {
            return this.actionService.doAction(form("stock.move.line", lineIds[0], 'Stock Move Line'), options);
        }
        if (lineIds.length > 1) {
            return this.actionService.doAction({
                type: 'ir.actions.act_window',
                name: 'Stock Move Lines',
                target: 'new',
                res_model: "stock.move.line",
                domain: [['id', 'in', lineIds]],
                context: { barcode_edit_line: true },
                views: [[false, 'list'], [false, 'form']],
            }, options);
        }
        return this.actionService.doAction(form("stock.move", transfer.id, 'Stock Move'), options);
    }

}

CylloBarcodeLocationLines.components = {
    Dropdown, DropdownItem
}
CylloBarcodeLocationLines.template = "cyllo_barcode.BarcodeLocationLines";