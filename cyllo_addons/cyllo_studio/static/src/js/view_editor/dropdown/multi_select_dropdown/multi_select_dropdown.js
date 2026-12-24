/** @odoo-module **/
import { Component, proxy, signal, onMounted, onWillUnmount, onWillUpdateProps, useProps } from "@odoo/owl";
import { BadgeTag } from "@web/core/tags_list/badge_tag";
import { TagsList } from "@web/core/tags_list/tags_list";
import { usePosition } from "@web/core/position/position_hook";

export class MultiSelectDropDown extends Component {
    static template = "cyllo_studio.MultiSelectDropDown";
    static components = { TagsList, BadgeTag };
    props = useProps();

    setup() {
        this.state = proxy({
            isOpen: false,
            searchTerm: "",
            selectedValues: this.props.selectedValues || [],
            allValues: this.props.allValues,
        });
        this.dropdownRef = signal.ref();
        this.inputRef = signal.ref();
        this.recordListRef = signal.ref();

        onMounted(() => {
            document.addEventListener("click", this.handleOutsideClick, { capture: true });
        });
        onWillUnmount(() => {
            document.removeEventListener("click", this.handleOutsideClick, { capture: true });
        });

        usePosition(this.recordListRef, () => this.dropdownRef(), { position: "bottom-start" });

        onWillUpdateProps((nextProps) => {
            this.state.allValues = nextProps.allValues;
            this.state.selectedValues = nextProps.selectedValues || [];
        });
    }

    handleOutsideClick = (ev) => {
        if (this.dropdownRef() && !this.dropdownRef().contains(ev.target)) {
            this.state.isOpen = false;
            this.state.searchTerm = "";
        }
    };

    openDropdown() {
        this.state.isOpen = true;
    }

    toggleDropdown() {
        this.state.isOpen = !this.state.isOpen;
        if (!this.state.isOpen) {
            this.state.searchTerm = "";
        }
    }

    onInput(ev) {
        this.state.searchTerm = ev.target.value;
        this.state.isOpen = true;
    }

    onSelected(key) {
        const updated = [...this.state.selectedValues, key];
        this.state.searchTerm = "";
        this.props.onUpdate(updated);
    }

    getTagProps(key) {
        return {
            id: key,
            text: this.state.allValues[key],
            onDelete: () => this.deleteTag(key),
        };
    }

    deleteTag(key) {
        this.props.onUpdate(this.state.selectedValues.filter((k) => k !== key));
    }

    get tags() {
        return this.state.selectedValues.map((key) => this.getTagProps(key));
    }

    get filteredKeys() {
        const term = this.state.searchTerm.toLowerCase();
        return Object.keys(this.state.allValues).filter((k) => {
            if (this.state.selectedValues.includes(k)) return false;
            if (!term) return true;
            return (this.state.allValues[k] || "").toLowerCase().includes(term);
        });
    }
}
