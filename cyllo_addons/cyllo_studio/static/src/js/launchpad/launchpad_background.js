/** @odoo-module **/
import { proxy } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { user } from "@web/core/user";
import { Launchpad } from "@cyllo_web/webclient/launchpad/launchpad";

/**
 * Applies the company's Launchpad background both inside and outside Studio.
 *
 * This file is part of the always-loaded backend assets, so the custom
 * background survives leaving Studio. The Studio-only bundle still owns the
 * admin controls (Change Background / Reset) and the background dialog.
 *
 * The menu root flag is kept as the first source because Studio reloads the
 * menu after changing the background; outside Studio the flag is not part of
 * the core menu payload, so session_info publishes the boolean instead. The
 * session value is refreshed on every full page load, which is what Exit does.
 */
patch(Launchpad.prototype, {
    setup() {
        super.setup();
        const menuRoot = this.menuService.getMenu("root") || {};
        const hasCustomBackground = Boolean(
            menuRoot.backgroundImage ?? session.cyllo_launchpad_background
        );
        this.backgroundState = proxy({
            hasCustomBackground,
            imageUrl: hasCustomBackground ? this.buildBackgroundUrl() : "",
        });
    },

    get backgroundStyle() {
        if (!this.backgroundState.imageUrl) {
            return "";
        }
        return (
            "background-image: linear-gradient(rgba(37, 40, 26, 0.28), " +
            "rgba(37, 40, 26, 0.28)), url('" +
            this.backgroundState.imageUrl +
            "');"
        );
    },

    buildBackgroundUrl(unique) {
        const companyId = user.activeCompany && user.activeCompany.id;
        if (!companyId) {
            return "";
        }
        const params = new URLSearchParams({
            model: "res.company",
            id: String(companyId),
            field: "cyllo_launchpad_background",
        });
        if (unique) {
            params.set("unique", String(unique));
        }
        return `/web/image?${params.toString()}`;
    },
});
