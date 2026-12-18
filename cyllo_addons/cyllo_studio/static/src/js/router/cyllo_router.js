/** @odoo-module **/
import { router, startRouter } from "@web/core/browser/router";
import { LAUNCHPAD_PATH } from "@cyllo_web/webclient/launchpad/launchpad";
import { NavBar } from "@web/webclient/navbar/navbar";
import { Many2One } from "@web/views/fields/many2one/many2one";
import { patch } from "@web/core/utils/patch";

/**
 * Serve the web client under /cyllo instead of /odoo.
 *
 * Core builds and parses backend URLs in @web/core/browser/router. `startUrl()`
 * there is a bare module-local function ("odoo" / "scoped_app"), so it cannot be
 * monkey-patched from outside. What CAN be patched is the exported `router`
 * object: every caller -- inside router.js and out (action_service, mail, crm)
 * -- goes through `router.stateToUrl()` / `router.urlToState()`, so wrapping
 * those two covers both directions without copying any core file.
 *
 * /odoo keeps working; it is simply no longer what the address bar shows.
 */
export const CYLLO_BASE = "cyllo";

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
    // Keep the cyllo_web behaviour this wrapper replaces: the bare backend root
    // opens the launchpad. Wrapping the router again used to lose that rule, so
    // /cyllo fell back to the default app (the Home dashboard).
    const withLaunchpadHome = (state) => {
        if ((pathname === "/odoo" || pathname === "/odoo/") && !state.action && !state.model) {
            state.action = LAUNCHPAD_PATH;
        }
        return state;
    };
    if (pathname === urlObj.pathname) {
        return withLaunchpadHome(_urlToState(urlObj));
    }
    // urlToState only reads the URL, so hand core a rewritten copy
    const rewritten = new URL(urlObj.href);
    rewritten.pathname = pathname;
    return withLaunchpadHome(_urlToState(rewritten));
};

// The app menu builds its hrefs itself; keep them on the branded path so the
// address bar stays consistent when they are followed.
patch(NavBar.prototype, {
    getMenuItemHref(payload) {
        return brand(super.getMenuItemHref(payload));
    },
});

// many2one "internal link" anchors build their own /odoo/<model>/<id> href.
patch(Many2One.prototype, {
    get linkHref() {
        return brand(super.linkHref);
    },
});

// router.js calls startRouter() at MODULE-EVAL time (router.js:415) -- i.e. before
// this patch can possibly exist, because patching requires importing that module
// first. So a FULL PAGE LOAD on a branded URL (/cyllo/action-xx) was parsed by the
// UNPATCHED urlToState, produced no action, and the client fell back to the default
// app. That is exactly what made "open Studio from Quotations" land on the
// dashboard: the Studio button does window.location.href = ... , a full reload.
//
// startRouter() is exported and simply re-reads the URL, so re-run it now that
// urlToState understands /cyllo. It is idempotent at boot (it only recomputes the
// state and resets the push bookkeeping).
startRouter();

// Keep ?studio= across in-app navigation.
//
// `isStudioMode()` (js/root/studio_utils.js) reads the flag straight off the
// address bar, and everything client-side that must only happen inside the
// editor keys off it -- most visibly ViewButton.onClick, which opens the Button
// Properties panel in Studio and otherwise lets the button run its action.
//
// Odoo 19's action service pushes every action with { replace: true }, and
// computeNextState() (router.js:50) then rebuilds the search string from
// `pick(state, ..._lockedKeys)` -- i.e. it DROPS every query parameter that is
// not explicitly locked, keeping only "debug" and "lang". So ?studio=1 survived
// the initial page load and vanished again the moment the first action was
// loaded: the server stayed in Studio (the flag also lives in the session, see
// controllers/home.py) and kept serving the Studio bundle, while the browser
// said "not in Studio" -- clicking a button executed it instead of selecting it.
//
// Locking the key makes the router carry it through, like it does for debug.
// This MUST come after the startRouter() above: startRouter() resets
// _lockedKeys back to {debug, lang}.
router.addLockedKey("studio");

// Leaving Studio sets ?studio=0 explicitly (navbar.js) so the controller sees
// the change rather than inferring it from a missing parameter. By the time
// that page has booted the session is already out of Studio, so drop the spent
// flag from the router state instead of locking it into every later URL.
if (!router.current.studio) {
    delete router.current.studio;
}
