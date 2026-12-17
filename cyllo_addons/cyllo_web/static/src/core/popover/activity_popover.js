/** @odoo-module **/

import { Popover } from "@web/core/popover/popover";
import { patch } from "@web/core/utils/patch";

const ACTIVITY_POPOVER_OFFSET = 10;

patch(Popover.prototype, {
    onPositioned(solution) {
        super.onPositioned(...arguments);

        const popoverEl = this.ref();
        const arrowEl = popoverEl.querySelector(":scope > .popover-arrow");
        if (
            !arrowEl ||
            !["top", "bottom"].includes(solution.direction) ||
            !popoverEl.querySelector(":scope > .o-mail-ActivityListPopover")
        ) {
            return;
        }

        const isRTL = getComputedStyle(popoverEl).direction === "rtl";
        const offset = isRTL ? ACTIVITY_POPOVER_OFFSET : -ACTIVITY_POPOVER_OFFSET;
        const left = Number.parseFloat(popoverEl.style.left);
        if (!Number.isFinite(left)) {
            return;
        }
        popoverEl.style.left = `${left + offset}px`;
        arrowEl.style.left = `calc(${arrowEl.style.left} - ${offset}px)`;
    },
});
