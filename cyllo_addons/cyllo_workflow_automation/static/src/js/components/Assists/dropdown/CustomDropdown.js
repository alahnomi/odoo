/** @odoo-module */
import { Component, proxy, onMounted, onWillUnmount, onWillUpdateProps, signal, useProps } from "@odoo/owl";
import {usePosition} from "@web/core/position/position_hook";
import {useAutofocus, useService} from "@web/core/utils/hooks";

export class CustomDropdown extends Component {
    props = useProps();
    /**
     * CustomDropdown is a component that displays a dropdown list of options
     * that users can select from. It supports search functionality and can
     * handle various props to customize its behavior and appearance.
     */
    static template = "CustomDropdown";

    setup() {
        this.state = proxy({
            isOpen: false,
            options: this.props.options,
            selectedOption: this.props.options.find(option => option.value === this.props.defaultValue) || null,
            searchTerm: "",
        });
        this.dropdown = signal.ref();
        this.triggerRef = signal.ref();
        onMounted(() => {
            document.addEventListener('click', this.handleOutsideClick);
        });
        onWillUnmount(() => {
            document.removeEventListener('click', this.handleOutsideClick);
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
        return this.inputRef() || this.triggerRef();
    }

    get dropdownOptions() {
        return {
            position: "bottom-start",
        };
    }

    handleOutsideClick = (event) => {
        if (this.dropdown() && !this.dropdown().contains(event.target)) {
            this.state.isOpen = false;
        }
    }

    toggleDropdown() {
        this.state.isOpen = !this.state.isOpen;
    }
    checkActive(option) {
        return option.value === this.state.selectedOption?.value
    }

    selectOption(option) {
        this.state.selectedOption = option;
        this.state.isOpen = false;
        this.state.searchTerm = "";
        if (this.props.onChange) {
            this.props.onChange(option.value);
        }
    }

    onInput() {
        if (!this.state.isOpen) {
            this.state.isOpen = true;
        }
    }

    get displayValue() {
            return this.state.selectedOption ? this.state.selectedOption.label : this.props.placeholder;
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

    get filteredOptions() {
        if (!this.props.searchable || !this.state.searchTerm) {
            return this.props.options || [];
        }
        const searchTerm = this.state.searchTerm.toLowerCase();
        return (this.props.options || []).filter(option =>
            option.label.toLowerCase().includes(searchTerm)
        );
    }
}
