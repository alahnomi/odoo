/** @odoo-module **/
import { Component, t, useProps } from "@odoo/owl";

export const NOTE_COLOR_PALETTE = [
    "#ffe9a3",
    "#ffd6a5",
    "#ffb3c6",
    "#cdb4f6",
    "#a5d8ff",
    "#b2f2bb",
    "#e9ecef",
];
export const DEFAULT_NOTE_COLOR = "rgb(255, 233, 163)";

export function normalizeColor(color) {
    const value = String(color || "").trim().toLowerCase();
    const hex = value.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/);
    if (hex) {
        const h = hex[1];
        const full = h.length === 3 ? [...h].map((c) => c + c).join("") : h;
        return `${parseInt(full.slice(0, 2), 16)},${parseInt(full.slice(2, 4), 16)},${parseInt(full.slice(4, 6), 16)}`;
    }
    const numbers = value.match(/\d{1,4}/g) || [];
    return numbers.length >= 3
        ? numbers.slice(0, 3).map((n) => Math.min(255, Number(n))).join(",")
        : value;
}

export class StickyNoteAdd extends Component {
    props = useProps({
        mode: t.boolean().optional(),
        onAddText: t.function().optional(),
        onAddList: t.function().optional(),
        onAddDrawing: t.function().optional(),
        onBack: t.function().optional(),
    });

    setup() {
        super.setup(...arguments);
    }
}
StickyNoteAdd.template = "cyllo_web.StickyNotesAdd";
