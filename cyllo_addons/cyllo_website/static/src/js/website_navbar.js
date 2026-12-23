/** @odoo-module **/
import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";

/*
 * Expose whether the Website preview/editor is active.
 *
 * Website renders its own systray items (My Website, Published, mobile
 * preview, New, Edit) whenever `websiteService.currentWebsite` is set.
 * `shouldDisplayWebsiteSystray` also requires the async `isRestrictedEditor`
 * flag, which may resolve after the last NavBar render and leave the navbar
 * stuck on the regular systray. Use the same condition as Website itself.
 */
patch(NavBar.prototype, {
    get cylloWebsiteSystrayActive() {
        return !!this.websiteService?.currentWebsite;
    },
});
