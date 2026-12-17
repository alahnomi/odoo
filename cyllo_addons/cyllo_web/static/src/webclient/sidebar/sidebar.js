/** @odoo-module **/
import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { router } from "@web/core/browser/router";
import { onMounted, onWillDestroy, proxy, signal, useLayoutEffect } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { isMacOS } from "@web/core/browser/feature_detection";
import { getCachedSvgText } from "@cyllo_web/core/svg_icon_cache/svg_icon_cache";
import { LAUNCHPAD_TAG, LAUNCHPAD_PATH } from "@cyllo_web/webclient/launchpad/launchpad";
import { getHomeApp, getOrderedApps } from "@cyllo_web/webclient/launchpad/apps";

patch(NavBar.prototype, {
    setup() {
        super.setup();
        this.ui = useService("ui");
        this.commandService = useService("command");
        this.actionService = useService("action");
        this.cyMenuSidebarRef = signal.ref();
        this.menuSidebarState = proxy({
            isSidebarOpen: localStorage.getItem("cyMenuSidebarOpen") === "true",
        });
        // Apps whose icon failed to load (shown with the default icon).
        this.failedIcons = proxy({});
        this.launchpadState = proxy({ isOpen: this.isLaunchpadOpen() });
        this.bodyEl = document.querySelector("body");

        // The launchpad is a client action: the navbar simply follows the
        // current controller of the action stack.
        const onActionUiUpdated = ({ detail: mode }) => {
            if (mode === "new") {
                // Dialogs do not change the current page.
                return;
            }
            this.launchpadState.isOpen = this.isLaunchpadOpen();
        };
        this.env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", onActionUiUpdated);

        // Hide the launchpad navbar chrome as soon as the user picks an app or
        // closes the launchpad: the next action may take a while to load.
        const onLaunchpadClosing = () => {
            this.launchpadState.isOpen = false;
        };
        this.env.bus.addEventListener("CYLLO:LAUNCHPAD-CLOSING", onLaunchpadClosing);
        onWillDestroy(() => {
            this.env.bus.removeEventListener("ACTION_MANAGER:UI-UPDATED", onActionUiUpdated);
            this.env.bus.removeEventListener("CYLLO:LAUNCHPAD-CLOSING", onLaunchpadClosing);
        });

        this.websiteService = registry.category("services").contains("website")
            ? useService("website")
            : null;
        this.websiteContext = this.websiteService ? proxy(this.websiteService.context) : null;

        // Hide the sidebar (see launchpad.scss) from the first render of a full
        // page load, not only once the launchpad action has mounted.
        useLayoutEffect(
            (isOpen) => {
                this.bodyEl.classList.toggle("cy_launchpad_open", isOpen);
            },
            () => [this.launchpadState.isOpen]
        );

        onMounted(() => {
            if (this.menuSidebarState.isSidebarOpen) {
                this.bodyEl.classList.add("cy_menu_sidebar_open");
            }
        });

        useLayoutEffect(
            () => {
                if (!this.appSubMenus()) {
                    return;
                }
                const observer = new ResizeObserver(() => this.adapt());
                observer.observe(this.appSubMenus());
                return () => observer.disconnect();
            },
            () => [this.appSubMenus()]
        );

        this.hasScrolledToActiveApp = false;
        useLayoutEffect(
            (appId) => {
                if (!appId || this.hasScrolledToActiveApp) {
                    return;
                }
                const activeAppEl = this.cyMenuSidebarRef()?.querySelector(".cy_menu_sidebar_apps li.active");
                if (activeAppEl) {
                    activeAppEl.scrollIntoView({ block: "center", behavior: "auto" });
                    this.hasScrolledToActiveApp = true;
                }
            },
            () => [this.activeApp?.id]
        );

        this.activeSectionState = proxy({ id: null });
        useLayoutEffect(
            () => {
                if (this.activeSectionState.id) {
                    return;
                }
                const first = this.currentAppSections?.[0];
                if (first) {
                    this.activeSectionState.id = first.id;
                }
            },
            () => [this.currentApp?.id]
        );
        useLayoutEffect(
            () => {
                this.highlightActiveSection();
            },
            () => [this.activeSectionState.id, this.currentApp?.id]
        );
    },

    onNavBarDropdownItemSelection(menu) {
        if (menu) {
            this.activeSectionState.id = this.findTopSectionId(menu) ?? menu.id;
            Promise.resolve().then(() => this.highlightActiveSection());
        }
        return super.onNavBarDropdownItemSelection(menu);
    },

    findTopSectionId(menu) {
        const sections = this.currentAppSections || [];
        const contains = (node, id) => {
            if (!node) {
                return false;
            }
            if (node.id === id) {
                return true;
            }
            return (node.childrenTree || []).some((child) => contains(child, id));
        };
        const hit = sections.find((section) => contains(section, menu.id));
        return hit ? hit.id : null;
    },

    highlightActiveSection() {
        const container = this.appSubMenus();
        if (!container) {
            return;
        }
        const activeId =
            this.activeSectionState?.id ?? this.currentAppSections?.[0]?.id ?? null;
        for (const el of container.querySelectorAll("[data-section]")) {
            const clickable =
                el.matches?.(".o_nav_entry, button.dropdown-toggle")
                    ? el
                    : el.closest?.("button.dropdown-toggle, .o_nav_entry") || el;
            clickable.classList.toggle(
                "cy_section_active",
                !!activeId && el.getAttribute("data-section") === String(activeId)
            );
        }
    },

    handleSearchClick() {
        this.commandService.openMainPalette({ searchValue: "/" });
    },

    async adapt() {
        const result = await super.adapt();
        const sectionsMenu = this.appSubMenus();
        if (!sectionsMenu) {
            return result;
        }
        const extraIds = new Set(
            this.currentAppSectionsExtra.filter(Boolean).map((section) => section.id.toString())
        );
        const sections = sectionsMenu.querySelectorAll(":scope > *:not(.o_menu_sections_more)");
        for (const section of sections) {
            const sectionId =
                section.dataset.section ||
                section.querySelector("[data-section]")?.getAttribute("data-section");
            section.classList.toggle("d-none", extraIds.has(sectionId));
        }
        this.highlightActiveSection();
        return result;
    },

    get currentApp() {
        return this.menuService.getCurrentApp();
    },

    /**
     * The app highlighted in the sidebar. A launchpad opened directly (e.g.
     * from /cyllo/launchpad) has no navigation context, so Home is the active
     * app. When it is opened on top of another app, that app stays active.
     */
    get activeApp() {
        if (this.launchpadState.isOpen && !this.launchpadHasContext) {
            const homeApp = getHomeApp(this.menuService);
            if (homeApp) {
                return homeApp;
            }
        }
        return this.currentApp;
    },

    isAppActive(app) {
        return this.activeApp === app;
    },

    get orderedApps() {
        return getOrderedApps(this.menuService);
    },

    get isWebsiteEditing() {
        return !!(this.websiteContext && this.websiteContext.edition);
    },

    get searchShortcutKey() {
        return isMacOS() ? "Ctrl" : "Alt";
    },

    isLaunchpadOpen() {
        const controller = this.actionService.currentController;
        if (!controller) {
            // Full page load: the action is still loading, but the URL already
            // tells whether the launchpad is going to be shown. Knowing it now
            // avoids flashing the sidebar before it gets hidden.
            return router.current.action === LAUNCHPAD_PATH;
        }
        return controller.action?.tag === LAUNCHPAD_TAG;
    },

    /**
     * Whether the launchpad was opened on top of another action. When it is
     * loaded directly (e.g. from /cyllo/launchpad), there is no navigation
     * context and the home app is shown instead.
     */
    get launchpadHasContext() {
        return (this.actionService.currentController?.config?.breadcrumbs?.length || 0) > 1;
    },

    openLaunchpad() {
        this.actionService.doAction(LAUNCHPAD_TAG);
    },

    /**
     * Mobile burger menu: its "All Apps" entry used to toggle Odoo's built-in
     * app list inside the sidebar. Cyllo replaces that list with the launchpad,
     * so close the menu and open the launchpad instead.
     */
    onAllAppsBtnClick() {
        this._closeAppMenuSidebar();
        if (!this.isLaunchpadOpen()) {
            return this.openLaunchpad();
        }
    },

    /**
     * The sidebar's Apps button only opens the launchpad; closing it is done
     * with the Close button of the navbar.
     */
    onSidebarAppsClick() {
        if (!this.isLaunchpadOpen()) {
            return this.openLaunchpad();
        }
    },

    async closeLaunchpad() {
        try {
            await this.actionService.restore();
        } catch {
            // No action to restore (the launchpad was opened directly): go to
            // the default app instead.
            this.env.bus.trigger("WEBCLIENT:LOAD_DEFAULT_APP");
        }
    },

    toggleMenuSidebar() {
        this.menuSidebarState.isSidebarOpen = !this.menuSidebarState.isSidebarOpen;
        if (this.menuSidebarState.isSidebarOpen) {
            this.bodyEl.classList.add("cy_menu_sidebar_open");
        } else {
            this.bodyEl.classList.remove("cy_menu_sidebar_open");
        }
        localStorage.setItem("cyMenuSidebarOpen", this.menuSidebarState.isSidebarOpen);
    },

    onIconError(app) {
        this.failedIcons[app.id] = true;
    },

    async getSvg(svgPath, containerId, app) {
        const data = await getCachedSvgText(svgPath);
        if (!data) {
            if (app && !this.failedIcons[app.id]) {
                this.failedIcons[app.id] = true;
            }
            return;
        }
        let svgContainer = this.root()?.querySelector(`#${containerId}`);
        for (let attempt = 0; !svgContainer && attempt < 30; attempt++) {
            await new Promise((resolve) => requestAnimationFrame(resolve));
            svgContainer = this.root()?.querySelector(`#${containerId}`);
        }
        if (svgContainer) {
            svgContainer.innerHTML = data;
        }
    },
});
