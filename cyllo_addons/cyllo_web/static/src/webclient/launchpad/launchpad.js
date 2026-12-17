/** @odoo-module **/
import { Component, proxy, signal, useLayoutEffect, useListener, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { getHomeApp, getOrderedApps } from "./apps";

export const LAUNCHPAD_TAG = "cyllo_launchpad";
export const LAUNCHPAD_PATH = "launchpad";
/** Prefix that makes the command palette search the apps and menus. */
const APPS_NAMESPACE = "/";

/**
 * App launcher, registered as a client action so it is a regular entry of the
 * action stack: it gets its own URL (/cyllo/launchpad), survives a refresh and
 * can be restored/closed through the action service.
 */
export class Launchpad extends Component {
    static template = "cyllo_web.Launchpad";
    props = useProps(standardActionServiceProps);
    static path = LAUNCHPAD_PATH;
    static displayName = _t("Apps");

    setup() {
        this.menuService = useService("menu");
        this.commandService = useService("command");
        this.uiService = useService("ui");
        this.rootRef = signal.ref();
        // Apps whose icon image failed to load (shown with the default icon).
        this.failedIcons = proxy({});
        useListener(window, "keydown", this.onKeyDown.bind(this));

        useLayoutEffect(
            () => {
                document.body.classList.add("cy_launchpad_open");
                return () => {
                    document.body.classList.remove("cy_launchpad_open");
                    this.env.bus.trigger("CYLLO:LAUNCHPAD-CLOSING");
                };
            },
            () => []
        );
    }

    onIconError(app) {
        this.failedIcons[app.id] = true;
    }

    get apps() {
        return getOrderedApps(this.menuService);
    }

    /**
     * Whether the launchpad was opened on top of another action. When it is
     * loaded directly (e.g. from /cyllo/launchpad), there is no navigation
     * context.
     */
    get hasContext() {
        return (this.env.config.breadcrumbs?.length || 0) > 1;
    }

    /**
     * The launchpad is the home page when it is loaded directly, so Home is
     * the current app. When it is opened on top of another app, that app is
     * still the current one.
     */
    get currentAppId() {
        if (!this.hasContext) {
            const homeApp = getHomeApp(this.menuService);
            if (homeApp) {
                return homeApp.id;
            }
        }
        return this.menuService.getCurrentApp()?.id;
    }

    onKeyDown(ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.close();
            return;
        }
        if (this.isSearchKeystroke(ev)) {
            ev.preventDefault();
            this.openAppSearch(ev.key);
        }
    }

    /**
     * Whether the keystroke is a character typed on the launchpad itself, as
     * opposed to a shortcut, a key typed in a field or in a dialog opened on
     * top of the launchpad (the command palette included).
     */
    isSearchKeystroke(ev) {
        if (
            ev.defaultPrevented ||
            ev.isComposing ||
            ev.repeat ||
            ev.ctrlKey ||
            ev.metaKey ||
            ev.altKey
        ) {
            return false;
        }
        // Only printable characters ("Enter", "Tab", "ArrowUp"... have a longer
        // name). A space is left alone: it activates the focused app button.
        if (ev.key.length !== 1 || ev.key === " ") {
            return false;
        }
        // A dialog (or the palette itself) is open above the launchpad.
        if (this.uiService.activeElement !== document) {
            return false;
        }
        const target = ev.target;
        return !(
            target instanceof Element &&
            target.closest("input, textarea, select, [contenteditable]:not([contenteditable=false])")
        );
    }

    /**
     * Opens the command palette on its apps search, with the typed character
     * already entered in the search box.
     *
     * The palette takes a moment to mount and grab the focus; the characters
     * typed in the meantime are accumulated, so a fast typist does not lose
     * the first ones.
     *
     * @param {string} char the character typed on the launchpad
     */
    openAppSearch(char) {
        if (this.searchBuffer === undefined) {
            this.searchBuffer = "";
            // "/" is the prefix of the apps namespace: typing it is the same
            // as opening the palette with an empty search.
            if (char !== APPS_NAMESPACE) {
                this.searchBuffer = char;
            }
        } else {
            this.searchBuffer += char;
        }
        this.commandService.openMainPalette(
            { searchValue: APPS_NAMESPACE + this.searchBuffer },
            () => {
                this.searchBuffer = undefined;
            }
        );
    }

    isCurrent(app) {
        return app.id === this.currentAppId;
    }

    onAppClick(app) {
        if (!app.actionID) {
            return;
        }
        // Update the current app immediately: selectMenu only sets it once the
        // action is ready, which leaves the previous app's navbar menu visible
        // while the new action loads.
        this.menuService.setCurrentMenu(app);
        // Show the navbar's app menu again right away: the selected action may
        // take a while to load, and the navbar must not keep its launchpad
        // (empty) state during that time.
        this.env.bus.trigger("CYLLO:LAUNCHPAD-CLOSING");
        this.menuService.selectMenu(app);
    }

    close() {
        this.env.bus.trigger("CYLLO:LAUNCHPAD-CLOSING");
        // Restores the action below the launchpad; falls back to the default
        // app when the launchpad was opened directly (e.g. from its URL).
        this.env.config.historyBack();
    }
}

registry.category("actions").add(LAUNCHPAD_TAG, Launchpad);
