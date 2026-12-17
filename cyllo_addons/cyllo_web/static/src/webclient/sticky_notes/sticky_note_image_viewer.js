/** @odoo-module **/
import { Component, proxy, useListener, t, useProps, Portal } from "@odoo/owl";

export class StickyNoteImageViewer extends Component {
    static components = { Portal };
    props = useProps({
        images: t.array().optional(),
        startIndex: t.number().optional(),
        close: t.function().optional(),
    });

    setup() {
        super.setup(...arguments);
        this.state = proxy({
            index: this.props.startIndex || 0,
        });
        useListener(document, "keydown", (ev) => this.onKeyDown(ev));
    }

    get images() {
        return this.props.images || [];
    }

    get current() {
        return this.images[this.state.index] || null;
    }

    hasMultiple() {
        return this.images.length > 1;
    }

    next(ev) {
        ev?.stopPropagation();
        if (!this.images.length) return;
        this.state.index = (this.state.index + 1) % this.images.length;
    }

    prev(ev) {
        ev?.stopPropagation();
        if (!this.images.length) return;
        this.state.index = (this.state.index - 1 + this.images.length) % this.images.length;
    }

    onKeyDown(ev) {
        if (ev.key === "Escape") {
            this.close();
        } else if (ev.key === "ArrowRight") {
            this.next();
        } else if (ev.key === "ArrowLeft") {
            this.prev();
        }
    }

    close() {
        this.props.close?.();
    }
}

StickyNoteImageViewer.template = "cyllo_web.StickyNoteImageViewer";
