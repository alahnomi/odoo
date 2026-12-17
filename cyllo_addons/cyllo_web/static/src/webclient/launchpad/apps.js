/** @odoo-module **/

/** Root menu of the app that acts as the backend home page. */
export const HOME_APP_XMLID = "cyllo_dashboard.menu_cyllo_dashboard_root";

/**
 * Returns the app that acts as the backend home page, if it is installed.
 *
 * @param {Object} menuService the "menu" service
 * @returns {Object|undefined}
 */
export function getHomeApp(menuService) {
    const apps = menuService.getApps ? menuService.getApps() : [];
    return (apps || []).find((app) => app.xmlid === HOME_APP_XMLID);
}

/**
 * Returns the apps shown in the sidebar and in the launchpad.
 *
 * The Apps and Settings menus are moved to the end of the list, so the
 * business apps stay at the top of the grid.
 *
 * @param {Object} menuService the "menu" service
 * @returns {Object[]}
 */
export function getOrderedApps(menuService) {
    const apps = menuService.getApps ? menuService.getApps() : [];
    if (!apps || apps.length <= 1) {
        return apps;
    }
    const appsMenu = apps.find((a) => a.xmlid === "base.menu_management");
    const settingsMenu = apps.find((a) => a.xmlid === "base.menu_administration");
    if (!appsMenu && !settingsMenu) {
        return apps;
    }
    const others = apps.filter((a) => a !== appsMenu && a !== settingsMenu);
    const ordered = [...others];
    if (appsMenu) {
        ordered.push(appsMenu);
    }
    if (settingsMenu) {
        ordered.push(settingsMenu);
    }
    return ordered;
}
