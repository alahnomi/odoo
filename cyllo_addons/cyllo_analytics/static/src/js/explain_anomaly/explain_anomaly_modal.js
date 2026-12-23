/** @odoo-module **/
import { Component, markup, onWillStart, proxy, useProps, t } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { loadMarkdownRenderer, getMarkdownRenderer } from "../explain_with_ai/components/chatThread";

/**
 * Small, focused dialog for the "why is this point unusual?" flow: a single
 * flagged chart point's stats, plus one on-demand, open-ended AI explanation.
 *
 * Deliberately independent of the chart's own color/annotation rules and of
 * any fixed cause list — every click asks the AI fresh, and the AI is told
 * to consider any plausible explanation rather than pick from a menu.
 * @extends {Component}
 */
export class ExplainAnomalyModal extends Component {
    props = useProps({
        close: t.any().optional(),
        point: t.any().optional(),
        slots: t.any().optional(),
    });
    setup() {
        this.dialogService = useService("dialog");
        this.orm = useService("orm");
        this.state = proxy({
            loading: true,
            error: false,
            explanation: "",
        });
        onWillStart(async () => {
            // markdown-it is loaded on demand, beside the request.
            const markdownReady = loadMarkdownRenderer().catch((e) => console.error(e));
            const point = this.props.point;
            let result;
            try {
                result = await this.orm.call("dashboard.sheet", "explain_anomaly_point", [{
                    measure_name: point.measure_name,
                    measure_alias: point.measure_alias,
                    dimension_label: point.dimension_label,
                    actual: point.actual,
                    expected_low: point.expected_low,
                    expected_mid: point.expected_mid,
                    expected_high: point.expected_high,
                    deviation_pct: point.deviation_pct,
                    z_score: point.z_score,
                    direction: point.direction,
                    neighbors: point.neighbors || [],
                    sheet_id: point.sheet_id,
                    series: point.series || [],
                    index: point.index,
                }]);
            } catch (e) {
                result = { is_error: true, explanation: e.message || "Request failed." };
            }
            await markdownReady;
            this.state.loading = false;
            this.state.error = Boolean(result && result.is_error);
            this.state.explanation = this.parseExplanation((result && result.explanation) || "");
        });
    }

    /** Renders the AI's markdown reply as safe HTML, same helper the "Explain with AI" modal uses. */
    parseExplanation(explanation) {
        try {
            return markup(getMarkdownRenderer().render(explanation || ""));
        } catch (e) {
            return explanation;
        }
    }

    dismiss() {
        this.props.close();
    }
}

ExplainAnomalyModal.template = "ExplainAnomalyModal";
ExplainAnomalyModal.components = { Dialog };
