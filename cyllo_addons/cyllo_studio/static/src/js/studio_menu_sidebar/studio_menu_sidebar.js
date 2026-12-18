/** @odoo-module **/
import { useBus, useService } from "@web/core/utils/hooks";
import { proxy, useEffect, signal, onMounted, onWillDestroy } from "@odoo/owl";

import {
    ParentMenuConfigurationDialog,
    MenuCreationDialog,
    MenuConfigurationDialog,
    MenuEditDialog
} from "@cyllo_studio/js/studio_menu_sidebar/dialog/dialog";

import { MenuSideBar } from "@cyllo_studio/js/studio_menu_sidebar/menu_sidebar";
import { FirstPage } from '@cyllo_studio/js/new_app/new_app_templates';

/**
 * Custom Studio Menu Sidebar Component
 * Extends the base MenuSideBar to provide drag-and-drop,
 * menu creation, menu configuration, and parent-child menu handling.
 */

export class StudioMenuSideBar extends MenuSideBar {
    static template = 'cyllo_studio.StudioMenuSideBar';
    setup() {
        super.setup();
        var self = this
        this.dialogService = useService("dialog")
        this.cySubMenuDragRef = signal.ref();
        this.menuService = useService("menu");
        this.orm = useService('orm');
        // The launchpad tiles (studio-only template extension) ask the editor
        // rail to open the app configuration dialog, so the rename / icon
        // logic stays in one place: ParentMenuCust below.
        useBus(this.env.bus, "STUDIO:EDIT_APP", (ev) => this.ParentMenuCust(null, ev.detail));
        // The launchpad exposes its own New App tile (see launchpad_edit.xml)
        // but the dialog itself stays here, next to the rail's New App entry.
        useBus(this.env.bus, "STUDIO:NEW_APP", () => this.createApp());
        this.state = proxy({
            ...this.state,
            MenuActive: false,
            MenuDraggable: false,
            CustomMenuDraggable: false,
        })
        onMounted(() => {
            this.state.MenuDraggable = true
            this._onDocumentClick = (ev) => this.onDocumentClick(ev);
            document.addEventListener('click', this._onDocumentClick, true);
            // Never inherit an expanded top-bar dropdown from a previous
            // render/navigation. Only an explicit click may open one.
            this.closeOpenMenus();
        })
        onWillDestroy(() => {
            if (this._onDocumentClick) {
                document.removeEventListener('click', this._onDocumentClick, true);
            }
        })
        useEffect(() => {
            if (this.state.MenuDraggable) {
                this.MenuDrag()
                this.state.MenuDraggable = false
            }
            this.initSubMenuDrag()
        }, () => [this.state.MenuDraggable, this.state.CustomMenuDraggable, this.state.menus])
    }
    /**
     * Open the Cyllo Studio app creation dialog (stays in studio mode).
     */
    createApp() {
        this.dialogService.add(FirstPage, {
            title: 'Cyllo Studio',
        });
    }

    /**
     * Creates a SortableJS instance for drag-and-drop menus
     * @param {HTMLElement} el - The container element for draggable menus
     */
    createDragulaConfig(el) {
        const existingSortable = Sortable.get(el);
        if (existingSortable) existingSortable.destroy();
        return Sortable.create(el, {
            animation: 150,
            ghostClass: 'sortable-ghost',
            handle: '.ri-drag-move-line',
            onMove: function (evt) {
                if (
                    evt.dragged.classList.contains('cy-SubMenuDrag') &&
                    (evt.related?.classList.contains('cy-ParentMenuDrag') || !evt.related)
                ) {
                    return false;
                }

                if (evt.related) {
                    // Prevent dropping over the static Module Name header
                    if (evt.related.classList.contains('cy-sidebar-heading') || (evt.related.querySelector && evt.related.querySelector('.cy-sidebar-heading'))) {
                        return false;
                    }
                    // Prevent dropping below or over sticky action buttons (like Add Menu / New App)
                    if (evt.related.classList.contains('prevent-drag')) {
                        return false;
                    }
                }

                return true;
            },

            onEnd: async function (evt) {
                const elements = el.querySelectorAll('.menu-draggable');
                const MenuPosition = {};
                elements.forEach((element, index) => {
                    if (!element.classList.contains('prevent-drag') && element.hasChildNodes()) {
                        const Fields = element.attributes.menu_id ? element.attributes.menu_id.value : [null];
                        MenuPosition[index] = Fields;
                    }
                });
                await this.rpc("/cyllo_studio/move/menuitem", {
                    method: 'move_menu',
                    args: [],
                    kwargs: {
                        MenuPosition
                    },
                });
                this.action.doAction("studio_reload");
            }.bind(this),
        });
    }

    /**
    * Initializes drag for the Studio menu strip.
    */
    MenuDrag() {
        const SubMenuEl = this.cySubMenuDragRef();
        // The strip is no longer rendered editable (no CySubMenuDragRef);
        // drag editing now lives in the Edit Menu dialog.
        if (!SubMenuEl) {
            return;
        }
        this.createDragulaConfig(SubMenuEl);
    }

    /**
     * Enables drag-and-drop for the items inside every open dropdown list.
     * Each dropdown is its own Sortable so a child can be reordered within its
     * parent (cross-parent moves are deliberately left to the edit dialog).
     */
    initSubMenuDrag() {
        const root = this.cySubMenuDragRef?.();
        if (!root) {
            return;
        }
        root.querySelectorAll('.accordion-collapse').forEach((list) => {
            const existingSortable = Sortable.get(list);
            if (existingSortable) {
                existingSortable.destroy();
            }
            Sortable.create(list, {
                animation: 150,
                ghostClass: 'sortable-ghost',
                handle: '.ri-drag-move-line',
                // A single compound selector is required here: SortableJS only
                // strips one leading ">" from the selector, so a comma-separated
                // list with two ">" prefixes would never match.
                draggable: '>[menu_id]',
                onEnd: async (evt) => {
                    if (evt.from === evt.to && evt.oldIndex === evt.newIndex) {
                        return;
                    }
                    await this.persistSubMenuOrder(evt.to);
                },
            });
        });
    }

    /**
     * Persists the order of one dropdown's menu entries.
     * Submenu parents are rendered as a .menu-draggable row followed by their
     * flyout <ul>; re-attach that <ul> after its row before reading the order.
     */
    async persistSubMenuOrder(list) {
        if (!list) {
            return;
        }
        Array.from(list.children).forEach((child) => {
            if (!child.classList.contains('menu-draggable') || !child.getAttribute('menu_id')) {
                return;
            }
            const menuId = child.getAttribute('menu_id');
            const submenu = Array.from(list.children).find((el) => el.id === `app${menuId}`);
            if (submenu && submenu.previousElementSibling !== child) {
                child.insertAdjacentElement('afterend', submenu);
            }
        });

        const items = Array.from(list.children).filter((el) =>
            el.matches('li.nav-item[menu_id], .menu-draggable[menu_id]')
        );
        if (items.length < 2) {
            return;
        }
        const MenuPosition = {};
        items.forEach((el, index) => {
            MenuPosition[index] = el.getAttribute('menu_id');
        });
        await this.rpc("/cyllo_studio/move/menuitem", {
            method: 'move_menu',
            args: [],
            kwargs: { MenuPosition },
        });
        this.action.doAction("studio_reload");
    }

    /**
     * Close any open top-bar dropdown when the user clicks outside the menu.
     */
    onDocumentClick(ev) {
        const root = this.cyLeftSidebar?.();
        const menuBox = root?.querySelector('.cy-submenu-box');
        if (!root || !menuBox) {
            this.closeOpenMenus();
            return;
        }
        const target = ev.target;
        if (!menuBox.contains(target)) {
            this.closeOpenMenus();
            return;
        }
        // Let Bootstrap's collapse/data-api handle the parent triggers, and
        // keep the panel open while the user drags/edits items inside it.
        const isCollapseTrigger = !!target.closest?.('[data-bs-toggle="collapse"]');
        if (target.closest?.('.accordion-collapse.show')) {
            // Selecting a leaf menu item is a navigation, so dismiss the
            // dropdown. A stale open dropdown otherwise stays over the view
            // switcher after the action reloads.
            if (!isCollapseTrigger && target.closest?.('li[menu_id]')) {
                this.closeOpenMenus();
            }
            return;
        }
        if (isCollapseTrigger) {
            // Top-level dropdowns are siblings. Close the others explicitly
            // so a stale menu (e.g. To Invoice) cannot remain open next to
            // the one the user just opened.
            const trigger = target.closest('[data-bs-toggle="collapse"]');
            if (!trigger.closest('.accordion-collapse')) {
                this.closeOpenMenus(trigger.getAttribute('data-bs-target'));
            }
            return;
        }
        this.closeOpenMenus();
    }

    closeOpenMenus(exceptSelector = null) {
        const root = this.cyLeftSidebar?.();
        if (!root) {
            return;
        }
        root.querySelectorAll('.cy-submenu-box .accordion-collapse.show').forEach((menu) => {
            if (!exceptSelector || `#${menu.id}` !== exceptSelector) {
                menu.classList.remove('show');
            }
        });
        root.querySelectorAll('.cy-submenu-box [data-bs-toggle="collapse"][aria-expanded="true"]').forEach((trigger) => {
            if (!exceptSelector || trigger.getAttribute('data-bs-target') !== exceptSelector) {
                trigger.classList.add('collapsed');
                trigger.setAttribute('aria-expanded', 'false');
            }
        });
    }


    /**
     * Opens the correct dialog for configuring parent or child menus
     * @param {Object} ParentMenu - The menu object being configured
     */
    ParentMenuCust(e, ParentMenu) {
        // The edit affordance lives inside the open flyout and stops the click
        // from bubbling, so the document handler never dismisses it. Close the
        // menu explicitly before the dialog opens.
        this.closeOpenMenus();
        if (ParentMenu.id != ParentMenu.appID) {
            this.dialogService.add(MenuConfigurationDialog, {
                isParent: "children",
                title: 'Menu Items Configuration',
                Menu: ParentMenu,
                menuName: ParentMenu.name,
                ParentMenu: ParentMenu,
                ParentMenus: this.state.menus,
            });
        } else {
            this.dialogService.add(ParentMenuConfigurationDialog, {
                title: 'Parent Menu Items Configuration',
                menuName: ParentMenu.name,
                ParentMenus: this.state.menus,
                ParentMenu: ParentMenu,
            });
        }
    }
    /**
    * Opens a context menu for a menu item
    */
    studioOpenContextMenu() {
        event.preventDefault();
        var activeContextMenu = this.cyLeftSidebar().querySelectorAll('.studio-context-menu[style="display: flex;"]')
        activeContextMenu.forEach((menu) => {
            menu.style.display = 'flex'
        })
        const element = event.target.closest('.draggableDiv') || event.target.parentNode;
        var cyLeftSidebarContextMenu = element?.querySelector('.studio-context-menu')
        if (cyLeftSidebarContextMenu) {
            cyLeftSidebarContextMenu.style.display = 'flex';
            const hideContextMenu = () => {
                cyLeftSidebarContextMenu.style.display = 'flex';
                document.removeEventListener('click', hideContextMenu);
            };
            document.addEventListener('click', hideContextMenu);
        }
    }
    /**
    * Opens the dialog to create a new child menu
    * @param {Object} ParentMenu - Parent menu object
    * @param {Boolean} isCreate - Flag for creation mode
    */
    itemOnClick(ParentMenu, isCreate = false) {
        this.closeOpenMenus();
        if (!ParentMenu && !this.menuService.getCurrentApp()?.id) {
            return this.notification.add({
                title: "Validation Error",
                message: "Unable to complete the process.",
                description: "You can't add menu to this model",
                type: "notification_panel",
                notificationType: "warning",
            });
        }
        this.dialogService.add(MenuCreationDialog, {
            isParent: "sibling",
            title: 'Menu Items Creation',
            ParentMenu: ParentMenu ? ParentMenu.id : this.menuService.getCurrentApp()?.id ?? false,
            isCreate
        });
        this.stateParentMenu = ParentMenu ? ParentMenu.id : this.menuService.getCurrentApp()?.id ?? false
    }

    /**
     * Opens the staged Edit Menu tree dialog for the current app
     * (drag to reorder/re-parent, pencil opens the legacy menu popups,
     * New Menu opens the legacy creation popup).
     */
    openEditMenu() {
        const app = this.menuService.getCurrentApp();
        if (!app) {
            return this.notification.add({
                title: "Validation Error",
                message: "Open an app first, then edit its menus.",
                type: "notification_panel",
                notificationType: "warning",
            });
        }
        this.closeOpenMenus();
        this.dialogService.add(MenuEditDialog, {
            title: 'Edit Menu',
            appId: app.id,
            appName: app.name,
        });
    }

    /**
     * Opens the dialog to configure a child menu item
     */
    ChildMenuCust(ch_menu, ParentMenu, menuChildren) {
        this.closeOpenMenus();
        this.dialogService.add(MenuConfigurationDialog, {
            isParent: "sibling",
            title: 'Menu Items Configuration',
            Menu: ch_menu,
            menuName: ch_menu.name,
            ParentMenu: ParentMenu,
            ParentMenus: this.state.menus,
        });
    }

    /**
     * Handles clicking a menu item in the sidebar.
     * Applies restrictions on editable menus and highlights selected menu.
     */
    async onClickMenu(id, isApp, name = false) {
        if (id) {
            const menu = this.menuService.getMenuAsTree(id);
            const ActionDetails = menu.actionModel && menu.actionID ? await this.orm.read(menu.actionModel, [menu.actionID], []) : [];

            const restrictedMenuXmlIds = new Set([
                "base.menu_administration",
                "base.menu_management",
                "website.menu_website_configuration",
                "cyllo_workflow_automation.menu_work_auto_list",
                'cyllo_planning.menu_cyllo_planning_root',
                'cyllo_analytics.menu_cyllo_analytics_root',
                'cyllo_analytics.menu_sheets',
                'cyllo_analytics.menu_dashboard',
                'cyllo_analytics.menu_templates',
                'cyllo_sign.menu_cyllo_sign_root',
                'cyllo_documents.menu_cyllo_documents_root'
            ]);
            const restrictedModels = new Set(["res.config.settings", "ir.module.module",'work.auto']);

            let isRestricted = false;
            if (restrictedMenuXmlIds.has(menu.xmlid)) {
                isRestricted = true;
            }
            else if (isApp) {
                isRestricted = restrictedMenuXmlIds.has(menu.xmlid) ||
                    (ActionDetails.length && ActionDetails[0].res_model === "res.config.settings") ||
                    (ActionDetails.length && restrictedModels.has(ActionDetails[0].res_model));
            }
            else if (menu.actionModel === 'ir.actions.act_window') {
                const action_and_model = await this.rpc("/cyllo_studio/_auto_models/actions", {
                    menuActionId: menu.actionID,
                });
                isRestricted = action_and_model && (
                    restrictedModels.has(action_and_model[0]) ||
                    action_and_model[3] === true ||
                    action_and_model[2] === true ||
                    (ActionDetails.length && ActionDetails[0].target === "new") ||
                    (ActionDetails.length && ActionDetails[0].res_model === "res.config.settings")
                );
            }
            else if (menu.actionModel === 'ir.actions.server') {
                isRestricted = true;
            }

            if (isRestricted) {
                return this.env.services.notification.add(
                    ("This action is not editable!"), {
                    type: 'danger',
                    title: ('Restricted')
                });
            } else {
                const menuId = `#main_menu${id}`;
                if (this.cyLeftSidebar().querySelector(menuId)) {
                    this.cyLeftSidebar().querySelectorAll('.cy_active_menu').forEach(menu => menu.classList.remove('cy_active_menu'));
                    this.cyLeftSidebar().querySelector(menuId)?.classList.add('cy_active_menu');
                }
            }
        }

        super.onClickMenu(id, isApp, name);

        let menu = this.menuService.getMenuAsTree(id);
        if (!menu.actionID) {
            menu = await this.getMenuWithAction(menu) || menu;
        }
        this.menuService.selectMenu(menu);
    }

    /**
     * Recursively searches for a menu with a defined action
     * @param {Object} menu - Menu tree object
     * @returns {Object|undefined} - Menu with action or undefined
     */
    async getMenuWithAction(menu) {
        if (menu.childrenTree) {
            for (const child of menu.childrenTree) {
                if (child.actionID || (child.children.length > 0 && await this.getMenuWithAction(child))) {
                    return child.actionID ? child : await this.getMenuWithAction(child);
                }
            }
        }
    }
}
