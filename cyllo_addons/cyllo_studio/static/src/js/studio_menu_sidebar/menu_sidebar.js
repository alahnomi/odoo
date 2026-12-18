/** @odoo-module **/
import { proxy, Component, useEffect, signal, onMounted, onWillStart } from "@odoo/owl";
import { StudioPortal } from "@cyllo_studio/js/studio_portal";
import { session } from "@web/session";
// 19: `uid` is only in get_frontend_session_info() (website session); in the
// backend session.uid is undefined -> use user.userId from @web/core/user.
import { user } from "@web/core/user";
import { getCachedSvgText } from "@cyllo_base/js/svg_icon_cache";
import { rpc } from "@web/core/network/rpc";
import { browser } from "@web/core/browser/browser";
import { useBus, useService } from "@web/core/utils/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";
import { registry } from "@web/core/registry";
import { clearUncommittedChanges } from "@web/webclient/actions/action_plugin";

// Cyllo Studio's own menu editor rail. Moved here from cyllo_base — regular
// (non-Studio) app navigation now uses the simpler rail in
// cyllo_base/js/sidebar.js instead. StudioMenuSideBar (studio_menu_sidebar.js)
// extends this class and inherits cyllo_studio.MenuSideBarNew; it renders
// explicitly inside studio_wrapper.xml, not via any global ActionContainer
// injection.
export class MenuSideBar extends Component {
    setup() {
        super.setup();
        this.orm = useService('orm');
        this.action = useService("action");
        this.rpc = rpc;
        this.websiteService = this.env.services.website
        this.session = session;
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.resetOptions = {
            condition: false,
            actionId: 0,
        }
        this.suppressingSync = false;
        this.suppressSyncTimer = null;
        this.menuService = useService("menu");
        this.env.bus.addEventListener("RESET_MENUS", async (event) => {
            const { mainMenu } = event.detail;
            this.resetOptions.actionId++
            this.resetOptions.condition = mainMenu || false;
            this.state.isApp = true
            if (this.resetOptions.condition) {
                await this.menuService.reload()
                this.state.menus = this.getMenus()
                this.resetOptions.condition = false;
            }
        })
        let isSidebarOn = localStorage.getItem('isSidebarOn');
        this.isSidebarOnBoolean = (isSidebarOn === null || isSidebarOn === 'true');
        let initialSelectedAppName = localStorage.getItem('selectedAppName');
        if (!initialSelectedAppName || initialSelectedAppName === 'false' || initialSelectedAppName === 'null' || initialSelectedAppName === 'undefined') {
            initialSelectedAppName = false;
        }
        this.state = proxy({
            pinnedMenu: session.pinned_menu || [],
            isSidebarOn: this.isSidebarOnBoolean,
            isApp: !parseInt(localStorage.getItem('cy_selected_app')),
            currentSelectedApp: parseInt(localStorage.getItem('cy_selected_app')) || false,
            currentSelectedMenu: parseInt(localStorage.getItem('cy_selected_menu')) || false,
            menus: [],
            apps: this.menuService?.getApps() || [],
            isAddedToShortcut: session.is_added_to_shortcut_menu || [],
            selectedAppName: initialSelectedAppName,
            isCollapseOn: false,
            isHomeActive: true,
            isHomeExpanded: false,
            isLaunchpad: false,
        })
        this.cyLeftSidebar = signal.ref()
        // Apps whose icon image failed to load (shown with the default icon).
        this.failedIcons = proxy({});
        useBus(this.env.bus, 'onclickMenuBar', (v) => this.OnclickMenuBar(v));
        useBus(this.env.bus, 'GLOBAL-SEARCH-CLICKED', () => this.onClickLogo())
        useBus(this.env.bus, 'OPEN-MENU', (ev) => this.openMenu(ev.detail))
        // The launchpad is its own action: a tile click updates the menu service
        // directly, so mirror that selection here. Using syncActiveMenu (not
        // onClickMenu) keeps a single state path without navigating twice.
        useBus(this.env.bus, 'STUDIO:APP-SELECTED', (ev) => {
            const app = ev.detail;
            if (app?.id) {
                this.state.isLaunchpad = false;
                this.syncActiveMenu(app.id, true);
            }
        })
        useBus(this.env.bus, 'ACTION_MANAGER:UI-UPDATED', () => this.syncActiveMenuFromAction())
        useBus(this.env.bus, 'MENUS:APP-CHANGED', () => {
            if (this.state.isLaunchpad || this.action?.currentController?.action?.tag === 'cyllo_launchpad') {
                return;
            }
            const currentApp = this.menuService.getCurrentApp();
            if (currentApp?.id && currentApp.id !== this.homeActionId) {
                this.state.currentSelectedApp = currentApp.id;
                this.state.selectedAppName = currentApp.name;
                this.state.isApp = false;
                this.state.menus = this.getMenus();
            }
        })

        useEffect(() => {
            const getMenu = async () => {
                this.state.menus = this.getMenus()
                if (this.resetOptions.condition) {
                    await this.menuService.reload()
                    this.state.menus = this.getMenus()
                    this.resetOptions.condition = false;
                }
            }
            getMenu()
        }, () => [this.state.isApp, this.resetOptions.actionId])

        // Home gets the wide, labelled rail: on Home the user is choosing a
        // module, not working inside one, so the module names must be readable.
        useEffect(() => {
            const shell = this.cyLeftSidebar()?.closest('.cy-studio-shell');
            if (!shell) {
                return;
            }
            const isHomeExpanded = this.isHomeExpanded;
            if (this.state.isHomeExpanded !== isHomeExpanded) {
                this.state.isHomeExpanded = isHomeExpanded;
            }
            shell.classList.toggle('cy-home-expanded', isHomeExpanded);
        }, () => [this.state.selectedAppName, this.state.currentSelectedApp])

        onMounted(async () => {
            this.mainMenuVisibility = (localStorage.getItem('mainMenuVisibility') !== null) ? (localStorage.getItem('mainMenuVisibility') === 'true') : true;
            this.syncActiveMenuFromAction();
        });

        onWillStart(async () => {
            try {
                const home = await this.orm.call('ir.ui.menu', 'get_action_home_id', []);
                if (home) {
                    this.homeActionId = home.id;
                    this.state.isHomeActive = home.active;
                    if (this.state.isLaunchpad && this.state.currentSelectedApp === this.homeActionId) {
                        this.state.selectedAppName = 'Home';
                    }
                }
            } catch {
                this.homeActionId = false;
                this.state.isHomeActive = false;
            }
            try {
                this.state.isAddedToShortcut = await this.orm.searchRead('shortcut.menu', []);
            } catch (e) {
                this.state.isAddedToShortcut = [];
            }
        });
        this.busService = this.env.services.bus_service
        this.channel = "reset_menu"
        this.busService.addChannel(this.channel)
        this.busService.addEventListener("notification", this.onResetMenu.bind(this))
    }

    get isHomeExpanded() {
        // The launchpad is the module chooser now, so Home no longer needs the
        // wide labelled rail. Keep the compact icon rail on Home too, exactly
        // like when a module is open.
        return false;
    }

    openMenu(menu) {
        if (this.state.currentSelectedApp !== menu.appID) {
            this.onClickMenu(menu.appID, true)
        }
        if (menu.appID !== menu.id) {
            this.onClickMenu(menu.id, false)
        }
    }

    onIconError(app) {
        this.failedIcons[app.id] = true;
    }

    async getSvg(svgPath, containerId, app) {
        // Use the shared helper rather than fetching here. This built the url
        // WITHOUT a leading slash:
        //     `${svgPath.split(',')[0]}/${svgPath.split(',')[1]}`
        // web_icon is "module,static/src/icons/x.svg", so that is a RELATIVE
        // url. 17's backend lived at /web#action=..., so it always resolved
        // against the root; 19 puts the action in the PATH (/odoo/sales,
        // /cyllo/sales), so on any page but the root it resolved to
        // /cyllo/<module>/static/... -- which does NOT 404, it 303-redirects
        // into the webclient, and fetch follows that to a 200 text/html page.
        // The old `response.status === 200` guard therefore PASSED and the
        // whole HTML document got injected as the icon markup, rendering an
        // empty box. cyllo_base/js/svg_icon_cache.js already fixed exactly
        // this for the non-Studio sidebar (and caches each icon per session);
        // the Studio sidebar kept its own un-fixed copy, which is why icons
        // only went missing in Studio.
        const data = await getCachedSvgText(svgPath);
        if (!data) {
            if (app && !this.failedIcons[app.id]) {
                this.failedIcons[app.id] = true;
            }
            return;
        }
        // getSvg() is called from the template during render, before Owl has
        // patched the new container into the DOM. Wait for it to appear (the
        // app icon can change later, e.g. when picking an app from the
        // launchpad) instead of silently rendering an empty placeholder.
        let svgContainer = this.cyLeftSidebar()?.querySelector(`#${containerId}`);
        for (let attempt = 0; !svgContainer && attempt < 30; attempt++) {
            await new Promise((resolve) => requestAnimationFrame(resolve));
            svgContainer = this.cyLeftSidebar()?.querySelector(`#${containerId}`);
        }
        if (!svgContainer) {
            return;
        }
        svgContainer.innerHTML = data;
        this.cyLeftSidebar()?.querySelectorAll(
            ".cy-left-sidebar .cy-svg-container *[style*='#26261A'], .cy-left-sidebar .cy-svg-container [fill='#26261A'], .cy-left-sidebar .cy-svg-container .bg"
        ).forEach(rect => {
            rect.setAttribute('style', 'fill: transparent !important;')
        });
    }

    onKeyupSearch(ev) {
        const filter = this.cyLeftSidebar().querySelector('input').value.toLowerCase();
        this.cyLeftSidebar().querySelectorAll("li").forEach(menu => {
            const link = menu.querySelector("a");
            if (link) {
                const text = (link.textContent || link.innerText).toLowerCase();
                menu.style.display = text.includes(filter) ? "" : "none";
            }
        });
    }

    async onResetMenu({
        detail: notifications
    }) {
        notifications = notifications.filter(item => item.payload.channel === this.channel)
        notifications.forEach(item => {
            localStorage.setItem("isSidebarOn", true)
            localStorage.setItem("cy_selected_app", 0 || false)
        })
    }

    collapseMenu(v) {
        this.state.isCollapseOn = [null, undefined].includes(v.detail) ? !this.state.isCollapseOn : v.detail.isCollapse

        if (this.state.isCollapseOn) {
            this.cyLeftSidebar().parentElement.classList.add('cy_menu-collapsed');
        } else {
            this.cyLeftSidebar().parentElement.classList.remove('cy_menu-collapsed');
        }
        this.env.bus.trigger("SIDEBAR_MENU_TOGGLE", {
            isSidebarOn: !this.state.isCollapseOn
        })
    }

    onClickMenuIcon() {
        this.mainMenuVisibility = !this.mainMenuVisibility
        this.state.isSidebarOn = !this.state.isSidebarOn;
        localStorage.setItem("isSidebarOn", this.state.isSidebarOn)
        localStorage.setItem('mainMenuVisibility', this.mainMenuVisibility)
        this.env.bus.trigger("SIDEBAR_MENU_TOGGLE", {
            isSidebarOn: this.mainMenuVisibility
        })
    }

    onClickLogo() {
        this.env.bus.trigger('RESET_MENUS', {
            condition: false
        })
        this.state.isSidebarOn = true
        this.cyLeftSidebar().querySelectorAll('.cy_active_main_menu').forEach(menu => menu.classList.remove('cy_active_main_menu'));
        this.state.currentSelectedApp = false
        localStorage.setItem('isSidebarOn', true)
        localStorage.setItem("cy_selected_app", false)
        localStorage.setItem("cy_selected_menu", 0 || false)
        this.state.isCollapseOn = false
        this.cyLeftSidebar().parentElement.classList.remove('cy_menu-collapsed');
        this.env.bus.trigger("homeButtonClicked", {
            isSubMenuOn: true
        })
    }

    async onClickHome() {
        // Home opens the launchpad (the app/module chooser). The Home dashboard
        // itself stays one click away: it is the "Home" tile of the launchpad.
        const canProceed = await clearUncommittedChanges(this.env.bus);
        if (!canProceed) {
            this.notification.add(
                _t("You have unsaved changes. Save or discard them to continue."), {
                type: "danger",
            });
            return;
        }
        this.state.isLaunchpad = true;
        this.state.isSidebarOn = true;
        this.state.selectedAppName = 'Home';
        if (this.homeActionId) {
            this.state.currentSelectedApp = this.homeActionId;
            localStorage.setItem("cy_selected_app", this.homeActionId);
            // Keep the shared menu service on the same app as the rail and the
            // launchpad tile highlight, instead of leaving the previous app.
            this.menuService.setCurrentMenu(this.homeActionId);
        }
        // The launchpad has no sections: keep the top strip on the Home chip
        // instead of leaving the previous app's menus behind.
        this.setCurrentSelectedMenu(false);
        this.state.isApp = false;
        this.state.menus = this.homeActionId
            ? this.menuService.getMenuAsTree(this.homeActionId)?.childrenTree || []
            : [];
        localStorage.setItem('isSidebarOn', true);
        localStorage.setItem('selectedAppName', 'Home');
        this.env.bus.trigger('CLEAR-MENU', {
            fromClose: true
        });
        if (this.action.currentController?.action?.tag === 'cyllo_launchpad') {
            return;
        }
        await this.action.doAction('cyllo_launchpad');
    }

    resetSelectMenu(menuId) {
        sessionStorage.removeItem("X2manyList")
        this.cyLeftSidebar().querySelectorAll('.cy_active_menu').forEach(menu => menu?.classList.remove('cy_active_menu'));
        const menu = `#main_menu${menuId}`;
        this.cyLeftSidebar().querySelector(menu)?.classList.add('cy_active_menu');
        localStorage.setItem("cy_selected_menu", 0 || false)
    }

    openContextMenu() {
        event.preventDefault();
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.context-menu[style="display: block;"]')
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'none'
        })
        var cyLeftSidebarContextMenu = event.target.querySelector('.context-menu')
        if (cyLeftSidebarContextMenu) {
            cyLeftSidebarContextMenu.style.display = 'block';
            document.addEventListener('click', function () {
                cyLeftSidebarContextMenu.style.display = 'none';
            });
        }
    }

    OnclickMenuBar(v) {
        this.collapseMenu(v)
    }

    getMenuIdFromUrl() {
        // 19 does not put menu_id in the URL hash any more. The live query is the
        // freshest source (router.pushState({menu_id})); sessionStorage can still
        // hold the previous app, e.g. when the studio service skipped a no-op
        // app change, so it is only a fallback.
        return (
            new URLSearchParams(browser.location.search).get("menu_id") ||
            browser.sessionStorage.getItem("menu_id")
        );
    }

    async AddToShortcuts(menuObj) {
        try {
            var {
                actionID,
                name,
                actionModel
            } = menuObj
            if (actionID) {
                const result = await rpc('/menubar/add_to_shortcuts', {
                    actionId: actionID,
                    name: name,
                    actionModel: actionModel,
                    model: this.env?.searchModel?.resModel || false,
                    menu_id: parseInt(this.action?.currentController?.action?.context?.params?.menu_id || this.getMenuIdFromUrl()),
                });
                if (result) {
                    this.state.isAddedToShortcut.push({
                        actionID,
                        name
                    })
                    this.notification.add(sprintf(_t(`"%s" added to your shortcuts`), name), {
                        title: 'Shortcut Added',
                        type: "success",
                    });
                    this.env.services['action'].doAction('reload_context');
                } else {
                    this.notification.add(_t("Could not add shortcut to dashboard"), {
                        type: "danger",
                    });
                }
            }
        }
        catch (e) {
            console.error(e);
            this.notification.add(_t("Could not add shortcut to dashboard"), {
                type: "danger",
            });
        }
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.context-menu[style="display: block;"]')
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'none'
        })
    }

    async RemoveFromShortcut(menuObj) {
        var { actionID, name, actionModel } = menuObj
        if (actionID) {
            const result = await rpc('/menubar/remove_from_shortcuts', {
                actionId: actionID,
                name: name,
                model: this.env?.searchModel?.resModel || false,
                actionModel: actionModel
            });
            if (result) {
                this.state.isAddedToShortcut = this.state.isAddedToShortcut.filter(item => item.id !== menuObj.id)
                this.notification.add(sprintf(_t(`"%s" removed from shortcut`), name), {
                    title: 'Shortcut Removed',
                    type: "warning",
                });
                this.env.services['action'].doAction('reload_context');
            }
        }
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.context-menu[style="display: block;"]')
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'none'
        })
    }

    OnMouseEnterSidebar() {
        this.state.isSidebarOn = true;
    }

    OnMouseLeaveSidebar() {
        this.state.isSidebarOn = false;
    }

    get(xmlId) {
        return registry.category('website_custom_menus').get(xmlId, null);
    }

    syncActiveMenuFromAction() {
        if (this.suppressingSync) {
            return
        }
        const action = this.action?.currentController?.action
        const isLaunchpad = action?.tag === 'cyllo_launchpad'
        this.state.isLaunchpad = isLaunchpad
        if (isLaunchpad) {
            this.state.selectedAppName = 'Home'
            if (this.homeActionId) {
                this.state.currentSelectedApp = this.homeActionId
            }
            this.setCurrentSelectedMenu(false)
            this.state.isApp = false
            this.state.menus = this.homeActionId
                ? this.menuService.getMenuAsTree(this.homeActionId)?.childrenTree || []
                : []
            return
        }
        const paramsMenuId = parseInt(action?.context?.params?.menu_id)
        const urlMenuId = parseInt(this.getMenuIdFromUrl())
        let id = paramsMenuId || urlMenuId
        let menu = id ? this.menuService.getMenu(id) : null
        if (!menu || (!paramsMenuId && parseInt(menu.actionID) !== parseInt(action?.id))) {
            if (action?.id) {
                const actionIdNum = parseInt(action.id)
                const allMenus = this.menuService.getAll ? this.menuService.getAll() : []
                const matches = allMenus.filter((m) => m && m.id !== 'root' && parseInt(m.actionID) === actionIdNum)
                const matched = matches.find((m) => m.appID === this.state.currentSelectedApp) || matches[0]
                if (matched) {
                    id = matched.id
                    menu = matched
                } else {
                    const currentApp = this.menuService.getCurrentApp()
                    if (currentApp?.id && currentApp.id !== this.homeActionId) {
                        this.syncActiveMenu(currentApp.id, true)
                    }
                    return
                }
            } else {
                const app = this.currentApp
                if (app?.name && (!this.state.selectedAppName || this.state.selectedAppName === 'false')) {
                    this.state.selectedAppName = app.name
                }
                return
            }
        }
        const isApp = menu.appID === id
        const currentAppId = isApp ? id : menu.appID
        const currentMenuId = isApp ? this.state.currentSelectedApp : this.state.currentSelectedMenu
        if (currentMenuId === id && (!currentAppId || this.state.currentSelectedApp === currentAppId) && this.state.menus.length) {
            if (this.currentApp?.name) {
                this.state.selectedAppName = this.currentApp.name
            }
            return
        }
        this.syncActiveMenu(id, isApp)
    }

    syncActiveMenu(id, isApp, navigate = false) {
        if (!id) {
            this.setCurrentSelectedMenu(false)
            this.state.isSidebarOn = true
            this.state.isApp = true
        } else {
            if (!this.cyLeftSidebar()) {
                return false
            }
            this.check = null
            const menu = this.menuService.getMenu(id)
            if (!menu) {
                return false
            }
            const appId = isApp ? id : menu.appID
            if (appId) {
                this.state.currentSelectedApp = appId
            }
            if (!isApp) {
                this.setCurrentSelectedMenu(id || false)
                this.state.isApp = false
            }
            if (isApp) {
                this.setCurrentSelectedMenu(false)
                this.state.isApp = false
            }
            this.state.isSidebarOn = true
            const services = {
                website: this.websiteService,
                orm: this.orm,
                dialog: this.dialog,
                uiService: this.uiService
            };
            const menuConfig = this.get(menu.xmlid);
            if (menuConfig && navigate) {
                this.state.isSidebarOn = false;
                menuConfig.openWidget ? menuConfig.openWidget(services) : this.dialog.add(menuConfig.Component, {
                    ...(menuConfig.getProps && menuConfig.getProps(services)),
                    ...menu.dynamicProps
                });
                return true
            } else {
                if (navigate) {
                    this.menuService.selectMenu(menu)
                }
                this.state.isSidebarOn = false;
                let selectedMenu = this.menuService.getMenuAsTree(this.state.currentSelectedApp)?.name
                localStorage.setItem("isSidebarOn", false)
                if (selectedMenu) {
                    localStorage.setItem("selectedAppName", selectedMenu)
                } else {
                    localStorage.removeItem("selectedAppName")
                }
                this.state.selectedAppName = selectedMenu || false
                const menuId = `#app_main${this.state.currentSelectedApp}`;
                this.cyLeftSidebar().querySelectorAll('.cy_active_main_menu').forEach(menu => menu.classList.remove('cy_active_main_menu'));
                if (isApp) {
                    this.state.menus = this.menuService.getMenuAsTree(this.state.currentSelectedApp)?.childrenTree || []
                    this.cyLeftSidebar().querySelectorAll('.cy_active_menu').forEach(menu => menu.classList.remove('cy_active_menu'));
                } else {
                    this.state.menus = this.menuService.getMenuAsTree(this.state.currentSelectedApp)?.childrenTree || []
                    this.cyLeftSidebar().querySelectorAll('.cy_active_menu').forEach(menu => menu.classList.remove('cy_active_menu'));
                    const selectedMenuElement = this.cyLeftSidebar().querySelector(`#main_menu${id}`) || this.cyLeftSidebar().querySelector(`#menu${id}`);
                    if (selectedMenuElement) {
                        selectedMenuElement.classList.add('cy_active_menu');
                    }
                }
                const menuElement = this.cyLeftSidebar().querySelector(menuId);
                if (menuElement) {
                    menuElement.classList.add('cy_active_main_menu');
                    menuElement.scrollIntoView?.({ block: "nearest" });
                }
                this.env.bus.trigger("homeButtonClicked", {
                    isSubMenuOn: false
                })
            }
        }
        return false
    }

    async onClickMenu(id, isApp, name = false) {
        clearTimeout(this.suppressSyncTimer)
        this.suppressingSync = true
        this.suppressSyncTimer = setTimeout(() => {
            this.suppressingSync = false
        }, 800)
        const canProceed = await clearUncommittedChanges(this.env.bus)
        if (canProceed) {
            if (isApp) {
                localStorage.setItem("cy_selected_app", id || false)
                this.state.currentSelectedApp = id
            } else {
                localStorage.setItem("cy_selected_menu", id || false)
                this.setCurrentSelectedMenu(id || false)
                if (id && name) {
                    session.recent_app = session.recent_app || [];
                    let ids = (this.recentApps || []).map(res => res && res["app_id"]);
                    if (!ids.includes(id)) {
                        session.recent_app.unshift({
                            'app_id': id,
                            'name': name
                        });
                        if (session.recent_app.length > 5) {
                            session.recent_app.pop();
                        }
                        this.orm.create("recent.apps", [{
                            'app_id': id,
                            'user_id': user.userId,
                        }]).catch(() => { });
                    }
                }
            }
            const openedWidget = this.syncActiveMenu(id, isApp, true)
            if (openedWidget) {
                return
            }
            const menuSearchInput = this.cyLeftSidebar().querySelector('input')
            if (menuSearchInput) {
                menuSearchInput.value = ''
                this.onKeyupSearch()
            }
        } else {
            this.notification.add(
                _t("You have unsaved changes. Save or discard them to continue."), {
                type: "danger"
            }
            );
        }
    }

    setCurrentSelectedMenu(val) {
        this.state.currentSelectedMenu = val
    }

    onPin(id, name) {
        if (id && name) {
            this.state.pinnedMenu = this.state.pinnedMenu || [];
            if (!this.state.pinnedMenu.map(res => res["app_id"]).includes(id)) {
                if (!this.isPinned(id)) {
                    this.state.pinnedMenu.unshift({
                        'app_id': id,
                        'name': name
                    });
                    this.orm.create("pinned.menu", [{
                        'app_id': id,
                        'user_id': user.userId,
                    }]).catch(() => { });
                }
            }
        }
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.context-menu[style="display: block;"]');
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'none';
        });
    }

    onUnpin(id) {
        if (id) {
            this.state.pinnedMenu = (this.state.pinnedMenu || []).filter(res => res["app_id"] != id);
            this.orm.call("pinned.menu", "unpin_menu", [id]).catch(() => { });
        }
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.context-menu[style="display: block;"]');
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'none';
        });
    }

    onClickMenuRecent(menuId) {
        let menu = this.menuService.getMenuAsTree(menuId)
        this.menuService.selectMenu(menu)
    }

    get recentApps() {
        return session.recent_app || [];
    }

    getMenus() {
        // The left rail already renders the app list. The menu strip must only
        // show the current app's sections; returning every app here duplicated
        // the whole app list whenever RESET_MENUS put the strip back in app mode
        // (for example after clicking Home).
        if (this.state.isApp) {
            return []
        }
        let currentApp = {
            ...this.currentApp,
            avoidClick: true
        }
        return [currentApp, ...this.currentAppSections]
    }

    get currentApp() {
        return this.menuService.getMenu(this.state.currentSelectedApp);
    }

    get appChipLabel() {
        if (this.state.isLaunchpad) {
            return 'Home';
        }
        if (this.currentApp?.name) {
            return this.currentApp.name;
        }
        if (this.state.selectedAppName && this.state.selectedAppName !== 'false') {
            return this.state.selectedAppName;
        }
        return 'Home';
    }

    get currentAppSections() {
        return this.currentApp?.id
            ? this.menuService.getMenuAsTree(this.currentApp.id)?.childrenTree || []
            : [];
    }

    isPinned(menuId) {
        if (!this.state.pinnedMenu || !Array.isArray(this.state.pinnedMenu)) {
            return false;
        }
        return this.state.pinnedMenu.some(res => res && res.app_id === menuId);
    }

    isShortcut(actionId, menuId) {
        if (!this.state.isAddedToShortcut || !Array.isArray(this.state.isAddedToShortcut)) {
            return false;
        }
        const uid = user.userId;
        return this.state.isAddedToShortcut.some(item => {
            if (!item) return false;
            return (
                (item.window_action_id && item.window_action_id[0] === actionId) ||
                (item.client_action_id && item.client_action_id[0] === actionId) ||
                (item.menu_id && item.menu_id[0] === menuId && item.create_uid && item.create_uid[0] === uid)
            );
        });
    }

    dropCheck(menu) {
        return !this.state.isApp && menu.childrenTree && menu.childrenTree.length != 0 && !menu.avoidClick
    }

    accordianMenuClick(ch_menu) {
        sessionStorage.removeItem("X2manyList")
        // A selected leaf is a navigation: never leave the parent dropdown
        // floating over the view that is about to load.
        this.closeOpenMenus?.();
        const menuId = `#menu${ch_menu.id}`;
        this.cyLeftSidebar().querySelectorAll('.cy_active_menu').forEach(menu => menu.classList.remove('cy_active_menu'));
        this.cyLeftSidebar().querySelector(menuId).classList.add('cy_active_menu');
        if (ch_menu.app_id) {
            this.onClickMenuRecent(ch_menu.app_id)
        } else {
            this.onClickMenu(ch_menu.id, false, ch_menu.name)
        }
    }
}

MenuSideBar.components = {
    Dropdown,
    DropdownItem,
    Portal: StudioPortal,
}

MenuSideBar.template = "cyllo_studio.MenuSideBarNew"
