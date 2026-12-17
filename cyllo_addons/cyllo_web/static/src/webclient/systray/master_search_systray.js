/** @odoo-module **/

import { useDropdownCloser } from "@web/core/dropdown/dropdown_hooks";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useProps } from "@odoo/owl";

export class MasterSearchSystray extends Component {
    static template = "cyllo_web.MasterSearchSystray";
    props = useProps({});

    setup() {
        this.command = useService("command");
        this.dropdown = useDropdownCloser();
    }

    onClick() {
        this.dropdown.close();
        this.command.openMainPalette({ searchValue: "#" });
    }
}

export const systrayItem = {
    Component: MasterSearchSystray,
};

registry.category("systray").add("cyllo_web.master_search", systrayItem, {
    sequence: 1001,
});
