/** @odoo-module **/
/**
 * Lets host modules add buttons to the chat chart's toolbar. The chat in this
 * version of cyllo_ai has no such slot, so it is added here: every component
 * registered in the "cyllo_ai.chart_actions" registry (e.g. "Add to Analytics")
 * is drawn next to the maximize icon and is given the chart's config.
 */
import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { ChatResponse } from "@cyllo_ai/chat_response/chat_response";

patch(ChatResponse.prototype, {
    /** Toolbar components host modules registered for the chat chart. */
    get chartActions() {
        return registry.category("cyllo_ai.chart_actions").getEntries()
            .map(([key, Comp]) => ({ key, Comp }));
    },

    /** Keep the chart's data source out of the ECharts option; it is only for
     *  the "Add to Analytics" button. */
    _withoutTitle(config) {
        if (config && config.cyllo_source) {
            const { cyllo_source, ...echartsConfig } = config;
            return super._withoutTitle(echartsConfig);
        }
        return super._withoutTitle(config);
    },
});
