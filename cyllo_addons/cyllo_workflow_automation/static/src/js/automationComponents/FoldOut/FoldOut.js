/** @odoo-module */

import { Component, proxy, useProps } from "@odoo/owl";

export class FoldOut extends Component {
    props = useProps();
    /**
     * A component that provides collapsible/expandable content functionality.
     *
     * The `FoldOut` component allows you to toggle between showing and hiding
     * content, with an initial state that can be controlled through the `defaultExpanded` prop.
     *
     * Props:
     * - `title` (String): The title or label displayed for the fold_out section.
     * - `defaultExpanded` (Boolean, optional): Determines if the content is expanded by default.
     *   If not provided, defaults to `false`.
     * - `slots`: The default slot for placing the content inside the fold_out component.
     *
     * Methods:
     * - `setup()`: Initializes the component state, setting the `expanded` state based on the `defaultExpanded` prop.
     * - `toggleExpand()`: Toggles the expanded/collapsed state of the component.
     *
     * Template:
     * The component is rendered using the 'FoldOut' template.
     */
    setup() {
        this.state = proxy({
            expanded: this.props.defaultExpanded || false
        });
    }

    toggleExpand() {
        this.state.expanded = !this.state.expanded;
    }
}

FoldOut.template = 'FoldOut';