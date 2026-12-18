/** @odoo-module **/
import { Component, Portal, onMounted, onPatched, onWillDestroy, signal, useProps } from "@odoo/owl";

/**
 * Drop-in replacement for the Owl `Portal` for targets that live in the
 * Studio shell.
 *
 * Owl 3's `Portal` resolves its target exactly once, synchronously, while the
 * owner component is being set up. In Studio the target (e.g. the dark top
 * bar) belongs to the same shell that is still being rendered at that point,
 * so it is not in the document yet: the portal silently stayed empty and the
 * view switcher, undo/redo, Configuration menu and app brand never showed up.
 *
 * This wrapper looks the target up once the shell is mounted and only then
 * renders the real `Portal`, with the resolved element.
 */
export class StudioPortal extends Component {
    static template = "cyllo_studio.StudioPortal";
    static components = { Portal };
    props = useProps();
    target = signal(null);

    setup() {
        let timer = null;
        let attempts = 0;
        const resolve = () => {
            if (this.target()) {
                return;
            }
            const target = this.props.target;
            const el = typeof target === "string" ? document.querySelector(target) : target;
            if (el) {
                this.target.set(el);
            } else if (attempts++ < 40) {
                // The target can itself be rendered by another (portalled)
                // component a moment later: retry for a couple of seconds.
                timer = setTimeout(resolve, 50);
            }
        };
        onMounted(resolve);
        onPatched(resolve);
        onWillDestroy(() => clearTimeout(timer));
    }
}
