/** @odoo-module **/
/**
 * Keep the gear / 3-dots menu present in the Studio canvas.
 *
 * Core hides the whole CogMenu when it currently has nothing to offer
 * (`hasItems`). In Studio the gear is an editor object -- clicking it opens the
 * panel that lists its Print reports, bound actions and the Duplicate / Delete
 * entries -- so it has to stay on screen even when every entry is hidden,
 * otherwise the user has no way to bring one back.
 */
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { patch } from "@web/core/utils/patch";
import { isStudioMode } from "@cyllo_studio/js/root/studio_utils";

patch(CogMenu.prototype, {
    get hasItems() {
        return isStudioMode() || super.hasItems;
    },
});
