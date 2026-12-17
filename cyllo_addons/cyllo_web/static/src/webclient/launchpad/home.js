/** @odoo-module **/
import { browser } from "@web/core/browser/browser";
import { router } from "@web/core/browser/router";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";
import { LAUNCHPAD_PATH } from "./launchpad";

/** Root menu that is only active until the first-time setup is completed. */
const ONBOARDING_MENU_XMLID = "cyllo_web.menu_action_first_time";

patch(WebClient.prototype, {
    /**
     * The bare /cyllo URL opens the launchpad, but only once the first-time
     * setup is done. While the onboarding menu is still active, drop the
     * launchpad action so the webclient falls back to its default app, which
     * is the onboarding menu.
     */
    async loadRouterState() {
        if (
            this._isCylloHomeUrl() &&
            router.current.action === LAUNCHPAD_PATH &&
            this._isOnboardingPending()
        ) {
            delete router.current.action;
        }
        return super.loadRouterState(...arguments);
    },

    _isCylloHomeUrl() {
        const pathname = browser.location.pathname;
        return (
            pathname === "/cyllo" ||
            pathname === "/cyllo/" ||
            pathname === "/odoo" ||
            pathname === "/odoo/"
        );
    },

    _isOnboardingPending() {
        return this.menuService
            .getApps()
            .some((app) => app.xmlid === ONBOARDING_MENU_XMLID);
    },
});
