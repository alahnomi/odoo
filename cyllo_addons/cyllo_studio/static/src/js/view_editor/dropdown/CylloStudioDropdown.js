/** @odoo-module */

/**
 * CylloStudioDropdown
 *
 * A reusable custom dropdown component for Odoo Studio with:
 * - Searchable input support
 * - Click-outside handling
 * - Positioning with `usePosition`
 * - Customizable width, height, and placeholder
 * - Callback support for option change
 *
 * Props:
 * - options (Array): List of option objects [{label, value}, ...]
 * - defaultValue (any): Initially selected value
 * - onChange (Function): Callback triggered when selection changes
 * - placeholder (String): Text shown when no value is selected
 * - searchable (Boolean): Whether dropdown is searchable
 * - width, maxHeight, disabled, noChange: UI customization
 */
import { Component, proxy, signal, onMounted, onWillUnmount, onWillUpdateProps, xml, useProps } from "@odoo/owl";
import {usePosition} from "@web/core/position/position_hook";

export class CylloStudioDropdown extends Component {
    static template = xml`<div class="custom-dropdown o-autocomplete" t-attf-class="{ this.state.isOpen ? 'dropdown' : '' }" t-ref="this.dropdown"
             t-att-style="'width: ' + this.props.width">
            <div t-on-click.stop="this.toggleDropdown" class="d-flex">
                <t t-if="this.props.searchable">
                    <input
                            t-if="this.props.searchable"
                            type="text"
                            style="color: #000000;"
                            class="o-autocomplete--input o_input input_drop"
                            t-att-placeholder="this.displayValue"
                            t-att-value="this.state.searchTerm ?? this.displayValue"
                            t-att-title="this.displayValue"
                            t-on-input="this.onInput"
                            t-att-readonly="!this.state.isOpen"
                            t-ref="this.inputRef"
                            t-att-disabled="this.props.disabled"
                            required="true"
                    />
                </t>
                <t t-else="" t-on-click.stop="this.toggleDropdown">
                    <span class="selected-text" t-att-title="this.displayValue">
                        <t t-out="this.displayValue"/>
                    </span>
                </t>
                <i t-att-class="(this.state.isOpen ? 'fa fa-chevron-up' : 'fa fa-chevron-down') + (this.props.disabled ? ' cy-dropdown-icon--disabled' : '')" class="cy-dropdown-icon"/>
            </div>
            <t t-if="this.state.isOpen and !this.props.disabled">
                <ul class="o-autocomplete--dropdown-menu ui-widget show"
                    t-att-style="'width: ' + this.props.width and !this.props.searchable ? 'margin-top: 13%;margin-left: 0;' : '' "
                    t-att-class="this.ulDropdownClass"
                    t-ref="this.recordListRef">
                    <li t-foreach="this.filteredOptions" t-as="option" t-key="option.value"
                        t-att-class="this.o_m2o_dropdown_option"
                        t-on-click.stop="() => this.selectOption(option)"
                        class="o-autocomplete--dropdown-item ui-menu-item d-block "
                    >
                        <a
                                class="dropdown-item ui-menu-item-wrapper text-truncate"
                                t-att-class="{ 'ui-state-active': this.checkActive(option) }"
                                t-att-title="option.label"
                        >
                            <span>
                                <t t-out="option.label"/>
                            </span>
                        </a>
                    </li>
                    <li t-if="this.filteredOptions.length === 0" class="no-results">No results found</li>
                </ul>
            </t>

        </div>`
    props = useProps();

    setup() {
        this.state = proxy({
            isOpen: false,
            options: this.props.options,
            selectedOption: this.props.options.find(option => option.value === this.props.defaultValue) || null,
            searchTerm: null, // null: not searching, the selected label is shown
        });
        this.dropdown = signal.ref();

        onMounted(() => {
            document.addEventListener('click', this.handleOutsideClick, { capture: true });
        });

        onWillUnmount(() => {
            document.removeEventListener('click', this.handleOutsideClick, { capture: true });
        });

        this.inputRef = signal.ref();
        this.recordListRef = signal.ref();

        usePosition(this.recordListRef, () => this.targetDropdown, this.dropdownOptions);

        onWillUpdateProps((props) => {
            if (!props.noChange)
                this.state.selectedOption = props.options?.find(option => option.value === props.defaultValue) || null;
        })
    }

    get getIsOpen(){
        return this.state.isOpen;
    }

    get targetDropdown() {
        return this.inputRef();
    }

    get dropdownOptions() {
        return {
            position: "bottom-start",
        };
    }

    /**
     * Close dropdown if clicked outside the component.
     */
    handleOutsideClick = (event) => {
        if (this.dropdown() && !this.dropdown().contains(event.target)) {
            this.state.isOpen = false;
            this.state.searchTerm = null;
        }
    }

    toggleDropdown() {
        if (this.props.disabled) return;
        this.state.isOpen = !this.state.isOpen;
        if (!this.state.isOpen) {
            // Do not keep a stale search that would filter the list on next open.
            this.state.searchTerm = null;
        }
    }
    checkActive(option) {
        return option.value === this.state.selectedOption?.value
    }

    /**
     * Handle option selection.
     * Updates state and triggers `onChange` callback.
     *
     * @param {Object} option - Selected option {label, value}
     */
    selectOption(option) {
        this.state.selectedOption = option;
        this.state.isOpen = false;
        this.state.searchTerm = null;
        if (this.props.onChange) {
            this.props.onChange(option.value);
        }
    }

    onInput(ev) {
        this.state.searchTerm = ev.target.value;
        if (!this.state.isOpen) {
            this.state.isOpen = true;
        }
    }

    get displayValue() {
        if (this.state.selectedOption) {
            return this.state.selectedOption.label;
        }
        // defaultValue is rendered straight into the input through BOTH t-model and
        // t-att-value. If a caller hands us anything other than a string, the input
        // shows "[object Object]", and the first input event copies that back into
        // state.searchTerm through t-model -- which then filters every option away
        // and leaves an empty dropdown. Coerce here so a bad value degrades to a
        // blank box instead of an unusable control.
        const dv = this.props.defaultValue;
        if (dv === null || dv === undefined) {
            return "";
        }
        if (typeof dv === "object") {
            return dv.label ?? dv.value ?? "";
        }
        return dv;
    }

    get ulDropdownClass() {
        let classList = "";
        if (this.state.isOpen) {
            classList += " dropdown-menu ui-autocomplete";
        } else {
            classList += " list-group";
        }
        return classList;
    }

    /**
     * Filter options by search term (case-insensitive).
     *
     * @returns {Array} Filtered options list
     */
    get filteredOptions() {
        if (!this.props.searchable || !this.state.searchTerm) {
            return this.props.options;
        }
        const searchTerm = this.state.searchTerm.toLowerCase();
        return this.props.options.filter(option =>
            option.label?.toLowerCase().includes(searchTerm)
        );
    }
}