/** @odoo-module **/
/**
 * Patch for WebClient
 *
 * Registers the Studio shell on the WebClient.
 *
 * NOTE: this used to force the "light-studio-mode" class onto <body>, back when
 * the new design lived only inside those rules. Since the redesign, the mockup
 * look IS the default (every light-studio-mode value was mirrored into the
 * unprefixed rules), while the chrome - page background, top bar, rail, menu
 * strip - is deliberately dark. Forcing the class back on re-lightened that
 * chrome (body.light-studio-mode:has(.cy-studio) redefines --navbar-bg to
 * #fbfbf4 and --cy-studio-body-bg to #f2f2e8) and left the dark-theme menu
 * labels unreadable on it, so it is no longer applied.
 */
import { WebClient } from "@web/webclient/webclient";
import { patch } from "@web/core/utils/patch";
import { StudioWrapperMain } from "@cyllo_studio/js/root/studio_wrapper_main";

WebClient.template = "cyllo_studio.WebClient";
WebClient.components = {
  ...WebClient.components,
  StudioWrapperMain,
};

/**
 * The cyllo_web launchpad guard (`launchpad/home.js`) drops the launchpad while
 * the first-time setup menu is still active. In Studio the menu tree also
 * contains ARCHIVED apps, and the onboarding app is archived as soon as the
 * setup is done -- so the guard kept matching it and every Studio boot fell
 * back to the default app (the Home dashboard) instead of the launchpad.
 * Only an actually active onboarding app may suppress the launchpad here.
 */
const ONBOARDING_MENU_XMLID = "cyllo_web.menu_action_first_time";

patch(WebClient.prototype, {
  _isOnboardingPending() {
    const apps = this.menuService.getApps ? this.menuService.getApps() : [];
    return (apps || []).some(
      (app) => app.xmlid === ONBOARDING_MENU_XMLID && app.active === true
    );
  },
});
