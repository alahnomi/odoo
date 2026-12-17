/** @odoo-module **/

import { Component, t, useProps } from "@odoo/owl";

export class DashboardKpi extends Component {
    static template = "DashboardKpi";
    static components = {};
    props = useProps({
        title: t.string(),
        titleFilter: t.string().optional(),
        titleTip: t.string().optional(),
        value: t.number().optional(),
        icon: t.string().optional(),
        image: t.string().optional(),
        segments: t.array().optional(),
        legend: t.array().optional(),
        forecast: t.array().optional(),
        details: t.array().optional(),
        onSelect: t.function().optional(),
        suffix: t.string().optional(),
    });

    onTitleClick() {
        if (this.props.onSelect && this.props.titleFilter) {
            this.props.onSelect(this.props.titleFilter);
        }
    }

    onItemClick(filter) {
        if (this.props.onSelect && filter) {
            this.props.onSelect(filter);
        }
    }

    get iconClass() {
        return `${this.props.icon || ""} cy_dashboard_metric_icon`;
    }

    get segments() {
        return this.props.segments || [];
    }

    get legendItems() {
        return this.props.legend || [];
    }
}
