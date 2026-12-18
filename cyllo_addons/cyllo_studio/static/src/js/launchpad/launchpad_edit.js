/** @odoo-module **/
import { StudioPortal } from "@cyllo_studio/js/studio_portal";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { Launchpad } from "@cyllo_web/webclient/launchpad/launchpad";
import { getHomeApp } from "@cyllo_web/webclient/launchpad/apps";
import { LaunchpadBackgroundDialog } from "./launchpad_background_dialog";

/**
 * Studio adds the app rename / icon control to the launchpad tiles and the
 * Launchpad background options (see launchpad_edit.xml). The Home dashboard
 * keeps its own tile untouched: it is the fixed entry point of the launchpad,
 * not a module the user builds.
 *
 * The background state and URL builder live in launchpad_background.js, which
 * is loaded outside Studio too, so the selected image remains visible after
 * Exit Studio.
 */
Launchpad.components = {
    ...(Launchpad.components || {}),
    Portal: StudioPortal,
};

patch(Launchpad.prototype, {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        this.notificationService = useService("notification");
    },

    get homeAppId() {
        const homeApp = getHomeApp(this.menuService);
        return homeApp && homeApp.id;
    },

    get isStudioAdmin() {
        return user.hasGroup("cyllo_studio.group_cyllo_studio_admin");
    },

    openBackgroundDialog() {
        if (!this.isStudioAdmin) {
            return;
        }
        this.dialogService.add(LaunchpadBackgroundDialog, {
            currentImageUrl: this.backgroundState.imageUrl,
            onApply: (result) => this.onBackgroundChanged(result),
        });
    },

    onBackgroundChanged(result) {
        const hasCustomBackground = Boolean(result && result.has_background);
        this.backgroundState.hasCustomBackground = hasCustomBackground;
        this.backgroundState.imageUrl = hasCustomBackground
            ? this.buildBackgroundUrl(Date.now())
            : "";
        // Refresh the cached root flag so navigating away from the Launchpad
        // and back does not lose the custom-background state. This is a menu
        // fetch, not a browser reload.
        this.menuService.reload().catch(() => {});
    },

    async resetBackground() {
        if (!this.backgroundState.hasCustomBackground) {
            return;
        }
        try {
            const result = await rpc("/cyllo_studio/launchpad/background/reset");
            this.onBackgroundChanged(result);
        } catch (error) {
            this.notificationService.add(
                (error.data && error.data.message) ||
                    error.message ||
                    _t("The background could not be reset."),
                { type: "danger" }
            );
        }
    },
});
