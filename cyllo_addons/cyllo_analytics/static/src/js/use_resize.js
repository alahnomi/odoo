/** @odoo-module **/
import { onMounted, onWillUnmount } from "@odoo/owl";

/**
 * Call `callback(width)` once on mount, then whenever the element resizes.
 * @param {() => HTMLElement | null} getElement
 * @param {(width: number) => void} callback
 */
export function useResize(getElement, callback) {
    let observer = null;
    onMounted(() => {
        const el = getElement();
        if (!el) {
            return;
        }
        observer = new ResizeObserver((entries) => callback(entries[0].contentRect.width));
        observer.observe(el);
        callback(el.getBoundingClientRect().width);
    });
    onWillUnmount(() => observer?.disconnect());
}
