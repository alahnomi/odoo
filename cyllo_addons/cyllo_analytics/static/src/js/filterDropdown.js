/** @odoo-module **/
import { Component, signal, useListener, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class FilterDropdown extends Component {
    props = useProps({
        class: t.any().optional("cy-active-btn cy-market-activity-btn"),
        display_name: t.any().optional(() => _t("Filters")),
        footer: t.any().optional(true),
        mainClass: t.any().optional(""),
        name: t.any().optional(() => _t("Filters")),
        onClick: t.any().optional(() => () => {}),
        slots: t.any().optional(),
    });
    setup(){
        useListener(window, "click", (ev) => this.onWindowClick(ev));
        this.filter_dropdown = signal.ref()
        this.filter_button = signal.ref()
    }

    onWindowClick(){
        this.filter_button().classList.add('collapsed')
        this.filter_dropdown().classList.remove('show')
    }

    onCLickFilterWindow(ev){
        ev.stopPropagation()
    }

    get containerId(){
        const label = this.props.display_name || "filters"
        return "cy-dialogcontainer_" + label.replace(/[^A-Za-z0-9_-]/g, "_")
    }
}
FilterDropdown.template = "cyllo_analytics.filterDropdown"