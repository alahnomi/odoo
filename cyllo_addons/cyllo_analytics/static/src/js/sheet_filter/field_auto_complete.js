/** @odoo-module **/
import { DomainCreator } from "./domain_creator"
import { usePosition } from "@web/core/position/position_hook";
import { session } from "@web/session";
import { Component, proxy, signal, useProps } from "@odoo/owl";
import { useDebounced } from "@web/core/utils/timing";

// The dropdown lists at most this many fields; typing narrows the list.
const AUTOCOMPLETE_LIMIT = 100;
const AUTOCOMPLETE_DEBOUNCE = 150;

/**
 * FieldAutoComplete class for handling autocomplete functionality in a component.
 * @class
 * @extends {Component}
 */
export class FieldAutoComplete extends Component {
    props = useProps();
    /**
     * Initializes the FieldAutoComplete class.
     * @function
     */
    setup(){
        this.state = proxy({
            data: [],
            domain: [],
            value: false,
            open: false,
            hiddenCount: 0,
            id: 0
        })
        const extractFieldName = (expression) => {
            const regex = /(.+?)\s*->>\s*'.*'/;
            const match = expression.match(regex);
            return match ? match[1].trim() : expression.trim();
        }

        if (this.props.filterDomain){
            this.props.filterDomain.forEach(filter => {
                var mainDomainVal = this.props.options.find(field => field.name === extractFieldName(filter.field) && field.model.table === filter.table)
                var domainVal = {...mainDomainVal}
                var value = filter.rhs
                if (['datetime','date'].includes(domainVal.field_type)) {
                    const { DateTime } = luxon;
                    const { tz: zone } = session.user_context
                    value = DateTime.fromISO(value.replace(/^'|'$/g, ''), { zone });
                }
                else if(domainVal.field_type == 'selection' || domainVal.field_type == 'boolean'){
                    value = value.replace(/^'|'$/g, '')
                }
                domainVal.value = value
                domainVal.operator = filter.operator
                domainVal.id = this.state.id ++
                this.state.domain.push(domainVal)
            })
        }
        this.ref = signal.ref()
        this.sourcesList = signal.ref()
        usePosition(this.sourcesList, () => this.ref(), {
            position: "bottom-start",
        });
        // Filtering waits for a pause in typing; focusing the input still
        // opens the list at once (the template calls onInput directly there).
        this.onInputDebounced = useDebounced(this.onInput, AUTOCOMPLETE_DEBOUNCE);
    }
    /**
     * Handles the blur event on the input.
     * @function
     */
    onInputBlur(){
        this.state.open = false
    }
    /**
     * Handles the input event on the input.
     * @param {Event} e - The input event.
     * @function
     */
    onInput(e){
        let matches = this.props.options
        if(this.state.value){
            const search = this.state.value.toLowerCase()
            matches = matches.filter(field => {
                return field.label.toLowerCase().includes(search)
            })
        }
        this.state.hiddenCount = Math.max(0, matches.length - AUTOCOMPLETE_LIMIT)
        this.state.data = matches.slice(0, AUTOCOMPLETE_LIMIT)
        this.state.open = !!this.state.data.length
    }
    /**
     * Handles the click event on an option.
     * @param {Object} option - The selected option.
     * @function
     */
    onOptionClick(option){
        var opt = {...option, id: this.state.id++}
        this.state.domain.push(opt)
        this.state.open = false
        this.state.value = false
    }
    onClickRemove(props){
        var { label, value, name, operator } = props.domain
        const data = this.state.domain.filter(item => !(item.name === name && item.operator === operator && JSON.stringify(item.value) === JSON.stringify(value)));
        this.state.domain = data
        this.props.onClickRemove(props)
    }
}
FieldAutoComplete.template = "FieldAutoComplete"
FieldAutoComplete.components = { DomainCreator }