/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { Component, proxy, t, useProps } from "@odoo/owl";
import { StickyNotes } from "./sticky_note";

export class StickyNotesContainer extends Component {
    setup() {
        super.setup(...arguments);
        this.state = proxy({
            isOpen: false,
        });

        useBus(this.env.bus, "toggle_sticky_notes", () => {
            this.state.isOpen = !this.state.isOpen;
            document.querySelectorAll(".overlay").forEach((el) => el.classList.remove("overlay"));
        });

        useBus(this.env.bus, "close_sticky_notes", () => {
            this.state.isOpen = false;
            document.querySelectorAll(".overlay").forEach((el) => el.classList.remove("overlay"));
        });
    }
}

StickyNotesContainer.template = "cyllo_web.StickyNotesContainer";
StickyNotesContainer.components = { StickyNotes };
registry.category("main_components").add("StickyNotesContainer", { Component: StickyNotesContainer });

export class StickyNotesSystray extends Component {
    props = useProps({
        nameShow: t.boolean().optional(),
    });

    setup() {
        super.setup(...arguments);
    }

    sticky_note(ev) {
        this.env.bus.trigger("toggle_sticky_notes");
        document.querySelectorAll(".overlay").forEach((el) => el.classList.remove("overlay"));
    }
}

StickyNotesSystray.template = "cyllo_web.StickyNotesSystray";

export const systrayItem = {
    Component: StickyNotesSystray,
};

registry.category("systray").add("StickyNotesSystray", systrayItem, { sequence: 1000 });
