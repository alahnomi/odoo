/** @odoo-module **/

import { whenReady } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

const PLAYER_TAG = "dotlottie-player";

let loading = null;

/**
 * Loads the <dotlottie-player> web component (about 1.9 MB of JavaScript) once.
 *
 * It is kept out of the backend bundle because most sessions never render an
 * animation. Elements already in the page are upgraded by the browser as soon as
 * the component is defined, so callers do not need to wait for the promise:
 * it only matters to code that uses the element's API.
 *
 * @returns {Promise<void>}
 */
export function loadDotLottie() {
    if (customElements.get(PLAYER_TAG)) {
        // already defined, e.g. by another bundle that ships its own copy
        return Promise.resolve();
    }
    if (!loading) {
        loading = loadBundle("cyllo_web.dotlottie_lib").catch((error) => {
            loading = null; // allow a later retry
            throw error;
        });
    }
    return loading;
}

function isPlayerOrContainsOne(node) {
    return (
        node.nodeType === Node.ELEMENT_NODE &&
        (node.localName === PLAYER_TAG || node.querySelector(PLAYER_TAG) !== null)
    );
}

/**
 * Templates from several modules render <dotlottie-player>; rather than asking
 * each of them to opt in, load the component the first time one reaches the DOM.
 * The observer disconnects itself as soon as that happens.
 */
function loadWhenFirstPlayerIsRendered() {
    if (customElements.get(PLAYER_TAG)) {
        return;
    }
    const load = () => loadDotLottie().catch(() => {});
    if (document.querySelector(PLAYER_TAG)) {
        load();
        return;
    }
    const observer = new MutationObserver((mutations) => {
        for (const { addedNodes } of mutations) {
            for (const node of addedNodes) {
                if (isPlayerOrContainsOne(node)) {
                    observer.disconnect();
                    load();
                    return;
                }
            }
        }
    });
    observer.observe(document.documentElement, { childList: true, subtree: true });
}

whenReady(loadWhenFirstPlayerIsRendered);
