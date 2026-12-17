/** @odoo-module **/
import { browser } from "@web/core/browser/browser";
import { router } from "@web/core/browser/router";

/**
 * Brand the backend URL as /cyllo.
 *
 * Only the exported `router` object is wrapped: core builds and parses every
 * backend URL through `router.stateToUrl()` / `router.urlToState()`, so this
 * needs no copy or replacement of any core file. The server serves /cyllo as
 * an alias of /odoo (cyllo_web/routing.py), so a full page load on a branded
 * URL always works even when a link is followed without client-side routing.
 *
 * The launchpad is a client action whose path is "launchpad", so it naturally
 * lives at /cyllo/launchpad. The bare /cyllo root opens it as the home page.
 */
export const CYLLO_BASE = "cyllo";

/** Path of the launchpad client action (see webclient/launchpad/launchpad.js). */
export const LAUNCHPAD_PATH = "launchpad";

const _stateToUrl = router.stateToUrl.bind(router);
const _urlToState = router.urlToState.bind(router);

/** "/odoo/..." -> "/cyllo/...". Leaves /scoped_app (PWA) alone. */
function brand(url) {
    return url.replace(/^\/odoo(?=\/|$|\?)/, `/${CYLLO_BASE}`);
}

/** "/cyllo/..." -> "/odoo/...", so core's parser sees a prefix it knows. */
function unbrand(pathname) {
    return pathname.replace(new RegExp(`^/${CYLLO_BASE}(?=/|$)`), "/odoo");
}

router.stateToUrl = (state) => brand(_stateToUrl(state));

router.urlToState = (urlObj) => {
    const pathname = unbrand(urlObj.pathname);
    if (pathname === "/odoo" || pathname === "/odoo/") {
        // The bare backend root opens the launchpad client action. Parse the
        // query string (debug, lang, ...) as usual first.
        const rewritten = new URL(urlObj.href);
        rewritten.pathname = "/odoo";
        const state = _urlToState(rewritten);
        if (!state.action && !state.model) {
            state.action = LAUNCHPAD_PATH;
        }
        return state;
    }
    if (pathname === urlObj.pathname) {
        return _urlToState(urlObj);
    }
    // urlToState only reads the URL, so hand core a rewritten copy
    const rewritten = new URL(urlObj.href);
    rewritten.pathname = pathname;
    return _urlToState(rewritten);
};

// router.js runs startRouter() at module-eval time, before this patch exists.
// Re-parse the current URL so a full load on /cyllo/<action> mounts the right
// action instead of falling back to the default app. Mutate the existing state
// object in place: calling startRouter() again would reset the locked/hidden
// URL keys registered by other modules.
const initialState = router.urlToState(new URL(browser.location));
const currentState = router.current;
if (currentState) {
    for (const key of Object.keys(currentState)) {
        delete currentState[key];
    }
    Object.assign(currentState, initialState);
}

/** Rewrite a legacy /odoo entry in the address bar to /cyllo. */
function brandLocation() {
    const { pathname, search, hash } = browser.location;
    if (pathname === "/odoo" || pathname.startsWith("/odoo/")) {
        browser.history.replaceState(
            browser.history.state,
            "",
            pathname.replace(/^\/odoo/, `/${CYLLO_BASE}`) + search + hash
        );
    }
}
brandLocation();
browser.addEventListener("popstate", brandLocation);
