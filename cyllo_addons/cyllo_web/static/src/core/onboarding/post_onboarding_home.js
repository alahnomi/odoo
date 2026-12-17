/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { router } from "@web/core/browser/router";
import { session } from "@web/session";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";
import { LAUNCHPAD_PATH } from "@cyllo_web/webclient/launchpad/launchpad";

const RELOAD_KEY = `Reload_${session.db}`;
const ONBOARDING_SESSION_KEYS = [
    "template",
    "apps",
    "apps_to_install",
    "app_details",
    "industry_apps",
    "selected_industry_vertical",
];

patch(WebClient.prototype, {
    setup() {
        this._cylloPostOnboarding = browser.localStorage.getItem(RELOAD_KEY) === "true";
        if (this._cylloPostOnboarding) {
            browser.localStorage.setItem(RELOAD_KEY, "false");
        }
        return super.setup(...arguments);
    },

    async loadRouterState() {
        if (this._cylloPostOnboarding) {
            this._cylloPostOnboarding = false;
            for (const key of ONBOARDING_SESSION_KEYS) {
                browser.sessionStorage.removeItem(`${key}_${session.db}`);
            }
            await this.menuService.reload();
            // The first-time setup is done: the launchpad is the home page
            // now, not the dashboard action. Restore the launchpad action in
            // case the onboarding guard dropped it while the cached menus
            // still listed the (now archived) onboarding menu.
            const { pathname } = browser.location;
            if (["/cyllo", "/cyllo/", "/odoo", "/odoo/"].includes(pathname)) {
                router.current.action = LAUNCHPAD_PATH;
            }
        }
        return super.loadRouterState(...arguments);
    },
});
