/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { user } from "@web/core/user";
import { fuzzyLookup } from "@web/core/utils/search";
import { defaultCommandItemProps } from "@web/core/commands/command_palette";
import { getCachedSvgText } from "@cyllo_web/core/svg_icon_cache/svg_icon_cache";

import { Component, t, useProps } from "@odoo/owl";

const commandCategoryRegistry = registry.category("command_categories");
const commandProviderRegistry = registry.category("command_provider");

commandCategoryRegistry.add(
    "shortcuts",
    { name: _t("Shortcuts"), namespace: "/" },
    { sequence: 5 }
);
commandCategoryRegistry.add(
    "apps",
    { name: _t("Apps"), namespace: "/" },
    { sequence: 10, force: true }
);

class AppIconCommand extends Component {
    static template = "cyllo_web.ShortcutAppIconCommand";
    props = useProps({
        webIconData: t.string().optional(),
        webIcon: t.object().optional(),
        viewType: t.string().optional(),
        ...defaultCommandItemProps,
    });

    get viewTypeInfo() {
        return this.props.viewType
            ? session.view_info?.[this.props.viewType]
            : null;
    }

    get viewTypeIcon() {
        return this.viewTypeInfo?.icon || "";
    }

    get viewTypeLabel() {
        return this.viewTypeInfo?.display_name || this.props.viewType || "";
    }
}

async function buildAppIconProps(menu) {
    const props = {};
    if (!menu) {
        props.webIconData = "/web/static/img/default_icon_app.png";
        return props;
    }
    const webIcon = menu.webIcon;
    if (typeof webIcon === "string" && webIcon.includes(",")) {
        const assetPath = webIcon.split(",")[1];
        if (assetPath?.endsWith(".svg")) {
            const svgText = await getCachedSvgText(webIcon);
            if (svgText) {
                props.webIconData =
                    "data:image/svg+xml;base64," +
                    btoa(unescape(encodeURIComponent(svgText)));
                return props;
            }
        }
    }
    if (menu.webIconData) {
        props.webIconData =
            menu.webIconData.startsWith("data:") || menu.webIconData.startsWith("/")
                ? menu.webIconData
                : "data:image/png;base64," + menu.webIconData;
        return props;
    }
    if (typeof webIcon === "string" && webIcon.includes(",")) {
        const [iconClass, color, backgroundColor] = webIcon.split(",");
        if (iconClass) {
            props.webIcon = { iconClass, color, backgroundColor };
            return props;
        }
    }
    props.webIconData = "/web/static/img/default_icon_app.png";
    return props;
}

const CACHE_TTL = 5000;
let cachedShortcuts = null;
let cachedUserId = null;
let cachedAt = 0;
let pendingRequest = null;

export function invalidateShortcutCache() {
    cachedShortcuts = null;
    cachedUserId = null;
    cachedAt = 0;
    pendingRequest = null;
}

/**
 * Returns the shortcuts of the current user, shared by every consumer.
 *
 * The list is fetched at most once per `maxAge` (concurrent callers share the
 * same request) and is dropped by `invalidateShortcutCache()`. The command
 * palette keeps the short default so it stays fresh, whereas the control panel
 * passes `Infinity`: it only needs to know whether the current screen is already
 * a shortcut, and asking the server on every screen costs a round trip each.
 *
 * @param {Object} orm the orm service
 * @param {{ maxAge?: number }} [options]
 * @returns {Promise<Object[]>}
 */
export async function fetchShortcuts(orm, { maxAge = CACHE_TTL } = {}) {
    if (
        cachedShortcuts &&
        cachedUserId === user.userId &&
        Date.now() - cachedAt < maxAge
    ) {
        return cachedShortcuts;
    }
    if (!pendingRequest) {
        const userId = user.userId;
        const request = orm
            .searchRead(
                "ir.ui.menu.shortcut",
                [["user_id", "=", userId]],
                ["name", "menu_id", "action_id", "view_type"],
                { order: "sequence, id" }
            )
            .then(
                (shortcuts) => {
                    if (pendingRequest === request) {
                        cachedShortcuts = shortcuts;
                        cachedUserId = userId;
                        cachedAt = Date.now();
                        pendingRequest = null;
                    }
                    return shortcuts;
                },
                () => {
                    // A failure must not be remembered: the next caller retries.
                    if (pendingRequest === request) {
                        pendingRequest = null;
                    }
                    return [];
                }
            );
        pendingRequest = request;
    }
    return pendingRequest;
}

function openShortcut(env, shortcut, menu) {
    const actionId = menu?.actionID || shortcut.action_id?.[0];
    if (!actionId) {
        return;
    }
    const options = { clearBreadcrumbs: true };
    if (menu) {
        options.onActionReady = () => env.services.menu.setCurrentMenu(menu);
    }
    if (shortcut.view_type) {
        options.viewType = shortcut.view_type;
    }
    return env.services.action.doAction(actionId, options);
}

async function shortcutToCommand(env, shortcut) {
    const menuService = env.services.menu;
    const menuId = shortcut.menu_id?.[0];
    const menu = menuId ? menuService.getMenu(menuId) : null;
    const appMenu = menu?.appID ? menuService.getMenu(menu.appID) : menu;
    const iconProps = await buildAppIconProps(appMenu || menu);
    return {
        Component: AppIconCommand,
        action() {
            return openShortcut(env, shortcut, menu);
        },
        category: "shortcuts",
        name: shortcut.name,
        props: {
            ...iconProps,
            viewType: shortcut.view_type || undefined,
        },
    };
}

commandProviderRegistry.add("shortcuts", {
    namespace: "/",
    async provide(options) {
        // See master_search.js: services must be acquired before the first await.
        const env = {
            services: {
                action: useService("action"),
                menu: useService("menu"),
                orm: useService("orm"),
            },
        };
        let shortcuts = await fetchShortcuts(env.services.orm);
        if (options.searchValue) {
            shortcuts = fuzzyLookup(options.searchValue, shortcuts, (s) => s.name);
        }
        return Promise.all(shortcuts.map((shortcut) => shortcutToCommand(env, shortcut)));
    },
});
