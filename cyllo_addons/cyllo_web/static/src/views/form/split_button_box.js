/** @odoo-module **/

import { ButtonBox } from "@web/views/form/button_box/button_box";
import { patch } from "@web/core/utils/patch";


const PANE_VISIBLE_BUTTONS = 2;

// In Odoo 20 visibleButtons/additionalButtons/isFull are getters over the
// `buttonLayout` computed, so they can't be assigned: override the getters
// instead, using a narrower layout when the form is shown in the split pane.
patch(ButtonBox.prototype, {
    get visibleButtons() {
        return this.getSplitPaneLayout()?.visibleButtons ?? super.visibleButtons;
    },

    get additionalButtons() {
        return this.getSplitPaneLayout()?.additionalButtons ?? super.additionalButtons;
    },

    get isFull() {
        return this.getSplitPaneLayout()?.isFull ?? super.isFull;
    },

    getSplitPaneLayout() {
        if (!this.env.config?.isSplitPane) {
            return null;
        }
        const allVisibleButtons = Object.entries(this.props.slots)
            .filter(([_, slot]) => this.isSlotVisible(slot))
            .map(([slotName]) => slotName);
        if (allVisibleButtons.length <= PANE_VISIBLE_BUTTONS) {
            return {
                visibleButtons: allVisibleButtons,
                additionalButtons: [],
                isFull: allVisibleButtons.length === PANE_VISIBLE_BUTTONS,
            };
        }
        return {
            visibleButtons: allVisibleButtons.slice(0, PANE_VISIBLE_BUTTONS),
            additionalButtons: allVisibleButtons.slice(PANE_VISIBLE_BUTTONS),
            isFull: true,
        };
    },
});
