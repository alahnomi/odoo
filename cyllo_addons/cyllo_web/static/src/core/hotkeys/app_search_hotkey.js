/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Prefix that makes the command palette search the apps and menus.
 * Same value as the sidebar's search button.
 */
const APPS_NAMESPACE = "/";

/**
 * Opens the command palette on its apps / menus search from any screen.
 *
 * The hotkey service writes "alt" for the platform's access key, which is Alt
 * on Windows / Linux and Control on macOS, so "alt+f" is Alt+F and Control+F
 * respectively. It works from every module, including from a form field and
 * from the launchpad.
 *
 * Note: a more specific "alt+f" registered by a component for its own screen
 * (e.g. Project's task state selection) still wins on that screen.
 */
export const appSearchHotkeyService = {
    dependencies: ["command", "hotkey"],
    start(env, { command, hotkey }) {
        hotkey.add(
            "alt+f",
            () => command.openMainPalette({ searchValue: APPS_NAMESPACE }),
            { global: true, bypassEditableProtection: true }
        );
    },
};

registry.category("services").add("cyllo_app_search_hotkey", appSearchHotkeyService);
