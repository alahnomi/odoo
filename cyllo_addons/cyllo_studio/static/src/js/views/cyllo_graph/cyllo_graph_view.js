/** @odoo-module */
/**
 * Cyllo Studio Graph View
 *
 * This module customizes the default Odoo Graph View by integrating
 * the CylloGraphRenderer. Key points:
 *
 * 1. Extends the standard `graphView` to use `CylloGraphRenderer`.
 * 2. Registers the customized graph view in the Odoo view registry.
 * 3. Forces the registration to override the default graph view behavior.
 *
 * This enables Cyllo Studio-specific features such as dynamic metadata
 * broadcasting and enhanced graph interactions.
 */
import { registry } from "@web/core/registry";
import { graphView } from "@web/views/graph/graph_view";
import { CylloGraphRenderer } from "./cyllo_graph_renderer";

export const CylloGraphView = {
  ...graphView,
  Renderer: CylloGraphRenderer,
  props: (genericProps, view) => {
    // `studio_reload` deliberately exports an empty local state so stale
    // controller config is not restored. Core graphView.props checks only
    // whether `state` exists, then reads `state.metaData` unconditionally;
    // with an empty state that makes `modelParams` undefined and
    // useModelWithSampleData throws "Cannot use 'in' operator to search for
    // 'isAlive' in undefined". Treat an empty/partial state as no state and
    // let the graph arch be parsed again.
    const hasUsableState = Boolean(genericProps.state?.metaData);
    const safeGenericProps = hasUsableState
      ? genericProps
      : { ...genericProps, state: undefined };
    return graphView.props(safeGenericProps, view);
  },
};

registry.category("views").add("graph", CylloGraphView, { force: true });
