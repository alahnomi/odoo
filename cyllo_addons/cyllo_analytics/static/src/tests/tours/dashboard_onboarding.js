/** @odoo-module **/
import { registry } from "@web/core/registry";
import { stepUtils } from "@web_tour/tour_utils";
import { _t } from "@web/core/l10n/translation";


registry.category("web_tour.tours").add('cy_smart_dash_tour', {
    url: '/odoo/action-cyllo_analytics.cyllo_dashboard_action',
    steps: () => [{
        trigger: ".cy_analytics_add_graph",
        content: _t("Click here to add a new Graph."),
        tooltipPosition: "left",
    },
    {
        trigger: "input[name='sheet_name']",
        content: _t("Add a name here."),
        tooltipPosition: "right",
    },
    {
        trigger: ".table_input_tags",
        content: _t("Search for a model or multiple models and select those tables here"),
        tooltipPosition: "right",
    },
    {
        trigger: ".dimensions .cy_analytics_draggable_item",
        content: _t("Drag and Drop Dimension to the AXIS column to your right"),
        tooltipPosition: "right",
    },
    {
        trigger: ".measures .cy_analytics_draggable_item",
        content: _t("Drag and Drop Measures to the other AXIS column to your right"),
        tooltipPosition: "right",
    },
    {
        trigger: ".save_button",
        content: _t("Click here to save sheet"),
        tooltipPosition: "bottom",
    },
]});