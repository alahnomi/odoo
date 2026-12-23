/** @odoo-module **/
import { useLayoutEffect } from "@web/owl2/utils";
import { Component, proxy, onWillStart, signal, t, useProps } from "@odoo/owl";
import { KpiSheet } from "@cyllo_analytics/js/KpiSheet";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { convertToTitleCase } from "./chart_maker"

export class KpiSheetChart extends KpiSheet {
    props = useProps({
        editSheet: t.any().optional(false),
        footer: t.any().optional(false),
        // read by KpiSheet (the parent class)
        kpi: t.any().optional(),
        model: t.any().optional(),
        onUpdate: t.any().optional(),
        query: t.any().optional(),
        query_data: t.any().optional(),
        name: t.any().optional(),
        slots: t.any().optional(),
        style: t.any().optional(() => ({ height: `215px;`, width: `500px;` })),
        theme: t.any().optional(),
        theme_color: t.any().optional(),
    });
    setup() {
        super.setup();
        this.kpiCardRef = signal.ref();
        this.orm = useService('orm')
        useLayoutEffect(() => {
            if (this.state.query.query) {
                this.fetchData(this.state.query)
            }
        }, () => [this.state.query.query])
        useLayoutEffect(() => {
            this.setStyle()
        }, () => [this.props.style])
        useLayoutEffect(() => {
            if (this.kpiCardRef()) {
                // Determine themeColor or fallback to dashboard system variable
                const themeColor = this.props.theme?.theme_color_ids?.[0] || this.props.theme_color || 'var(--dashboard-primary-color, #ff4d4f)';
                this.kpiCardRef().style.setProperty('--kpi-color', themeColor);
            }
        });
    }

    setStyle() {
        var style = Object.keys(this.props.style).map(key => {
            return `${key}:${this.props.style[key]}`;
        }).join('');
        this.state.style = style
    }

    get kpiData() {
        if (this.state.query.data) {
            var key = this.state.query.measures[0]
            var val = 0
            var result = this.state.query.data
            if (result) {
                // Summed once per data change, not once per template access.
                val = this._sumColumn(result, key, false)
            }
            return val.toFixed(2)
        }
    }

    get kpiTarget() {
        if (this.state.target && this.state.query.data) {
            const target_value = Number(this.state.target)
            const kpi_data = this.kpiData
            const growth = ((kpi_data / target_value) * 100)
            // state.kpiTarget is kept in step by the effect of KpiSheet.
            return growth.toFixed(2)
        }
    }

    setPercentage() {
    }

    fetchData(item) {
        var sql = item.query.replace(/\n/g, ' ');
        this.orm.call("dashboard.config", "sql_execute", [sql]).then(async (res) => {
            this.state.query.data = res
            this.state.query.measures = eval(item.measure)
            this.env.bus.trigger('KPI_LOADED')
        }).catch(() => {
            this.env.bus.trigger('KPI_LOADED')
        })
    }

    get Title() {
        return convertToTitleCase(this.props.name, " ")
    }
}


KpiSheetChart.template = owl.xml`
    <div t-ref="this.kpiCardRef" class="cy_analytics_tile_o cy_analytics_chart_container_absolute cy_analytics_kpi_top_card"
         t-att-style="!this.props.editSheet ? this.state.style : 'inset: 0px; width: auto; height: auto;'">
        <t t-if="this.state.measureView === 'View 2'">
            <t t-call="kpi.sheet.view.type.2"/>
        </t>
        <t t-elif="this.state.measureView === 'no_view'">
            <t t-call="kpi.sheet.view.type.3"/>
        </t>
        <t t-else="">
            <t t-call="kpi.sheet.view.type.1"/>
        </t>
    </div>
`