import { proxy, t, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
/** @odoo-module **/
const {Component, xml} = owl

export class Number extends Component {
    props = useProps({
        negative: t.any().optional(true),
        decimal: t.any().optional(true),
        setValue: t.any().optional(() => () => {}),
        value: t.any().optional(0),
        className: t.any().optional(""),
    });

    setup() {
        this.state = proxy({
            value: this.props.value
        })
        useLayoutEffect(() => {
            this.state.value = this.props.value
        }, () => [this.props.value])
        useLayoutEffect(() => {
            if (/^-?\d+(\.\d+)?(e-?\d+)?$/.test(this.state.value)) {
                this.state.value = parseInt(this.state.value); // Convert string to number if needed
            } else {
                this.state.value = 0;
            }
        }, () => [this.state.value])
    }

    setFormattedValue() {
        var formatted_val = this.state.value
        if (!this.props.negative) {
            formatted_val = this.state.value >= 0 ? this.state.value : 0
        }
        if (!this.props.decimal) {
            formatted_val = parseInt(formatted_val)
        }
        this.props.setValue(formatted_val)
        this.state.value = formatted_val
    }
}

Number.template = "Number"