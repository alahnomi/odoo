/** @odoo-module */
import { Component, onMounted, proxy, signal, useProps } from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";

export class ChoosePicking extends Component {
    static components = {Dialog, Many2XAutocomplete}
    static template = "choosePicking"
    props = useProps();

    setup() {
        this.state = proxy({
            picking: 0,
            pickingId: false,
            pickingName: ""

        })
        this.root = signal.ref()
        onMounted(() => {
            this.root().querySelector(".o-autocomplete--input")?.focus()
        })
    }
    update(value){
        this.state.pickingId = value[0]?.id;
        this.state.pickingName = value[0]?.display_name;
    }

    get pickingProps() {
        return {
            resModel: 'stock.picking',
            getDomain: () => [['id', 'in', this.props.pickingIds]],
            fieldString: "Picking",
            value: this.state.pickingName,
            update: this.update.bind(this),
            activeActions: {}
        }
    }
    async applyPicking(){
        await this.props.assignPicking(this.state.pickingId)
        this.props.close()
    }

}

