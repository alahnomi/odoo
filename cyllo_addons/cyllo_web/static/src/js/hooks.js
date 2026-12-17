/** @odoo-module **/

import { proxy, useLayoutEffect } from "@odoo/owl";

/**
 * Keep track of an element's size and invoke `resizeFunc` whenever the window
 * is resized.
 *
 * @param {Function} ref signal ref (`signal.ref()`) pointing to the element to measure
 * @param {(width: number, height: number, ref: object) => void} [resizeFunc]
 */
export function useResize(ref, resizeFunc = () => {}) {
    const state = proxy({ width: 0, height: 0 });

    useLayoutEffect(
        () => {
            const handleResize = () => {
                if (ref()) {
                    const { width, height } = ref().getBoundingClientRect();
                    state.width = width;
                    state.height = height;
                }
                resizeFunc(state.width, state.height, ref);
            };
            handleResize();
            window.addEventListener("resize", handleResize);
            return () => {
                window.removeEventListener("resize", handleResize);
            };
        },
        () => []
    );
}
