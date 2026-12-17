# Recipe: sidebar shows the current app's menu + logo/Apps toggler moved to the navbar

Re-apply guide for an AI agent or developer. It records the **final code** of a change
that was built and browser-verified once, so it can be redone without re-reading the
upstream navbar or re-deriving the design. Module: `cyllo/cyllo_web`. Do not touch `odoo/`.
Asset-only change (JS/XML/SCSS): no `-u` upgrade, only a server restart + hard refresh.

## 1. Result

Starting point (original): left **icon rail** (66px) listing every app as an icon; top navbar
showed `[app name] [sections menu: Dashboard, Customers, Vendors, ...] [systray]`.

After the two changes:

| Where | Before | After |
|---|---|---|
| Sidebar body | app icons (`orderedApps`) | vertical menu of the **current app's sections**; menus with children are collapsible groups (recursive); active page highlighted, its group auto-opened |
| Sidebar header | Cyllo logo + Apps (launchpad) toggler | **name of the current app** (link to the app home) |
| Navbar left | current app name (`.o_menu_brand`) + sections menu | **Cyllo logo + Apps toggler** in a block as wide as the sidebar (240px); sections menu removed |
| Sidebar width | 66px rail | fixed 240px, always expanded |

Mobile (< md) is untouched: sidebar hidden, Odoo's burger menu handles apps/sections.

## 2. Files touched (all under `static/src/webclient/`)

| File | Change |
|---|---|
| `sidebar/sidebar.xml` | new recursive template `cyllo_web.SidebarMenuItem`; nav = app-name header + menu list + search. `cyllo_web.AppIcon` template deleted (unused elsewhere) |
| `sidebar/sidebar.js` | NavBar patch rewritten around `sidebarSections` / active-path state (see 4.2) |
| `sidebar/sidebar.scss` | rewritten: 240px, menu list styles, app-name header, `--cy-sidebar-width` |
| `navbar/navbar.xml` | `DropdownItem[@t-esc='currentApp.name']` **replaced** by logo+toggler block; `SectionsMenu` call **removed** |
| `navbar/navbar.scss` | add `.cy_navbar_brand*`, `.cy_navbar_launchpad_toggle`; delete dead `.o_menu_brand` / `.o_menu_sections*` rules |
| `navbar/navbar.dark.scss` | selector `.o_main_navbar` -> `.o_main_navbar, .cy_menu_sidebar` |
| `launchpad/launchpad.scss` | delete the dead `body.cy_launchpad_open.cy_menu_sidebar_open ...` rule |

No manifest change (globs already cover `webclient/navbar/**`, `sidebar/**`, `launchpad/**`).
Keep the class names `.cy_menu_sidebar` and `.o_action_manager` padding/margin semantics:
`core/onboarding/onboarding.js` toggles `display` on `.cy_menu_sidebar` directly.

## 3. Original anchors (to find what to replace)

- `sidebar.xml`: template `cyllo_web.AppIcon`; `web.NavBar` extension appending
  `<nav t-ref="cyMenuSidebar" class="cy_menu_sidebar">` into `//header[hasclass('o_navbar')]`
  (so the sidebar is a **sibling** of `nav.o_main_navbar`, not a child), containing
  `.cy_menu_sidebar_header` (logo + `.cy_menu_sidebar_home` toggler), `ul.cy_menu_sidebar_apps`
  (`t-foreach="orderedApps"`), `.cy_menu_sidebar_search`.
- `sidebar.js` original members to **delete**: `menuSidebarState`, `bodyEl`, `onMounted`
  body-class code, `ResizeObserver` effect on `appSubMenus`, "scroll to active app" effect,
  `activeSectionState` + its two effects, `findTopSectionId`, `highlightActiveSection`,
  `adapt()` override, `isAppActive`, `orderedApps`, `toggleMenuSidebar`, `getSvg`; imports
  `getCachedSvgText`, `getOrderedApps`, `onMounted`. **Keep verbatim**: `NavBar.components`
  line, `handleSearchClick`, `currentApp`, `isWebsiteEditing`, `launchpadBreadcrumbs`,
  `_launchpadAppCrumb`, `searchShortcutKey`, `isLaunchpadOpen`, `launchpadHasContext`,
  `openLaunchpad`, `onAllAppsBtnClick`, `toggleLaunchpad`, `closeLaunchpad`.
- `navbar.xml` original: two `position="attributes"` xpaths setting `t-if` on
  `//DropdownItem[@t-esc='currentApp.name']` and `//t[@t-call='web.NavBar.SectionsMenu']`
  (both gated by `!launchpadState.isOpen`), plus the `.o_navbar_breadcrumbs` `before`
  insertion of `.cy_launchpad_navbar` (**keep that one**).

## 4. Final code

### 4.1 `sidebar/sidebar.xml` (whole file)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates id="template" xml:space="preserve">
    <!-- One entry of the sidebar menu. Recursive: a menu with children is a
         collapsible group, a menu without children is a link to its action. -->
    <t t-name="cyllo_web.SidebarMenuItem" owl="1">
        <li class="cy_sidebar_item"
            t-att-class="{
                'cy_sidebar_group': item.childrenTree.length,
                'cy_sidebar_open': item.childrenTree.length and isSidebarItemOpen(item),
                'cy_sidebar_has_active': isSidebarItemParentOfActive(item),
                'cy_sidebar_active': isSidebarItemActive(item),
            }"
            t-att-style="'--cy-sidebar-depth: ' + depth">
            <button t-if="item.childrenTree.length" type="button" class="cy_sidebar_link"
                    t-att-aria-expanded="isSidebarItemOpen(item) ? 'true' : 'false'"
                    t-att-title="item.name"
                    t-att-data-menu-xmlid="item.xmlid"
                    t-on-click="() => this.toggleSidebarItem(item)">
                <span class="cy_sidebar_label text-truncate" t-esc="item.name"/>
                <i class="cy_sidebar_chevron ri-arrow-down-s-line"/>
            </button>
            <a t-else="" class="cy_sidebar_link"
               t-att-href="getMenuItemHref(item)"
               t-att-title="item.name"
               t-att-data-menu-xmlid="item.xmlid"
               t-att-aria-current="isSidebarItemActive(item) ? 'page' : null"
               t-on-click.prevent="() => this.onNavBarDropdownItemSelection(item)">
                <span class="cy_sidebar_label text-truncate" t-esc="item.name"/>
            </a>
            <ul t-if="item.childrenTree.length and isSidebarItemOpen(item)" class="cy_sidebar_children">
                <t t-foreach="item.childrenTree" t-as="child" t-key="child.id">
                    <t t-call="cyllo_web.SidebarMenuItem">
                        <t t-set="item" t-value="child"/>
                        <t t-set="depth" t-value="depth + 1"/>
                    </t>
                </t>
            </ul>
        </li>
    </t>

    <t t-inherit="web.NavBar" t-inherit-mode="extension" owl="1">
        <xpath expr="//header[hasclass('o_navbar')]" position="inside">
            <nav t-if="!isWebsiteEditing" t-ref="cyMenuSidebar" class="cy_menu_sidebar">
                <!-- Name of the current app; it used to be in the navbar. -->
                <div class="cy_menu_sidebar_header">
                    <a t-if="activeApp" class="cy_menu_sidebar_app_name text-truncate"
                       t-att-href="getMenuItemHref(activeApp)"
                       t-att-title="activeApp.name"
                       t-on-click.prevent="() => this.onNavBarDropdownItemSelection(activeApp)"
                       t-esc="activeApp.name"/>
                </div>

                <!-- The menu of the current app (Dashboard, Customers, Vendors, ...). -->
                <ul class="cy_menu_sidebar_menu" role="menu">
                    <t t-foreach="sidebarSections" t-as="section" t-key="section.id">
                        <t t-call="cyllo_web.SidebarMenuItem">
                            <t t-set="item" t-value="section"/>
                            <t t-set="depth" t-value="0"/>
                        </t>
                    </t>
                </ul>

                <div class="cy_menu_sidebar_search">
                    <div class="cy_menu_sidebar_search_container" t-on-click="handleSearchClick" data-hotkey="f">
                        <i class="ri-search-line"/>
                        <div class="cy_menu_sidebar_search_text_col">
                            <span class="cy_menu_sidebar_search_text text-truncate">Search...</span>
                            <span class="cy_menu_sidebar_search_text_hotkey text-truncate"><t t-esc="searchShortcutKey"/> + F</span>
                        </div>
                    </div>
                </div>
            </nav>
        </xpath>
    </t>
</templates>
```

### 4.2 `sidebar/sidebar.js` (top half; tail = unchanged original members, see section 3)

```js
/** @odoo-module **/
import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { useEffect, useState, useRef, onWillDestroy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { isMacOS } from "@web/core/browser/feature_detection";
import { CYLLO_BASE } from "@cyllo_web/core/browser/router";
import { LAUNCHPAD_TAG, LAUNCHPAD_PATH } from "@cyllo_web/webclient/launchpad/launchpad";
import { getHomeApp } from "@cyllo_web/webclient/launchpad/apps";
import { LaunchpadBreadcrumbs } from "@cyllo_web/webclient/launchpad/breadcrumbs";

NavBar.components = { ...NavBar.components, LaunchpadBreadcrumbs };

/** Chain of menus (outermost first) to the first LEAF menu accepted by `predicate`, else null. */
function findLeafPath(menus, predicate) {
    for (const menu of menus) {
        const children = menu.childrenTree || [];
        if (!children.length) {
            if (predicate(menu)) {
                return [menu];
            }
            continue;
        }
        const path = findLeafPath(children, predicate);
        if (path) {
            return [menu, ...path];
        }
    }
    return null;
}

patch(NavBar.prototype, {
    setup() {
        super.setup();
        this.ui = useService("ui");
        this.commandService = useService("command");
        this.actionService = useService("action");
        this.cyMenuSidebarRef = useRef("cyMenuSidebar");
        this.launchpadState = useState({ isOpen: this.isLaunchpadOpen() });
        this.sidebarState = useState({
            selectedMenuId: null,   // last clicked menu: disambiguates entries sharing one action
            activeActionId: this.actionService.currentController?.action?.id ?? null,
            toggledGroups: {},      // { [menuId]: boolean } groups opened/closed by hand
        });

        const onActionUiUpdated = ({ detail: mode }) => {
            if (mode === "new") {
                return; // dialogs do not change the current page
            }
            this.launchpadState.isOpen = this.isLaunchpadOpen();
            if (!this.launchpadState.isOpen) {
                // the launchpad never replaces it: keep highlighting the page behind it
                this.sidebarState.activeActionId =
                    this.actionService.currentController?.action?.id ?? null;
            }
        };
        this.env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", onActionUiUpdated);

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
        this.websiteContext = this.websiteService ? useState(this.websiteService.context) : null;

        // keep the active entry in view when the menu is taller than the sidebar
        useEffect(
            (activeMenuId) => {
                if (!activeMenuId) {
                    return;
                }
                this.cyMenuSidebarRef.el
                    ?.querySelector(".cy_sidebar_active > .cy_sidebar_link")
                    ?.scrollIntoView({ block: "nearest", behavior: "auto" });
            },
            () => [this.sidebarActiveMenuId]
        );
    },

    onNavBarDropdownItemSelection(menu) {
        if (menu) {
            this.sidebarState.selectedMenuId = menu.id;
        }
        return super.onNavBarDropdownItemSelection(menu);
    },

    handleSearchClick() {
        this.commandService.openMainPalette({ searchValue: "/" });
    },

    get currentApp() {
        return this.menuService.getCurrentApp();
    },

    /** App whose menu the sidebar shows: Home for a directly-opened launchpad, else the current app. */
    get activeApp() {
        if (this.launchpadState.isOpen && !this.launchpadHasContext) {
            const homeApp = getHomeApp(this.menuService);
            if (homeApp) {
                return homeApp;
            }
        }
        return this.currentApp;
    },

    get sidebarSections() {
        const app = this.activeApp;
        return (app && this.menuService.getMenuAsTree(app.id).childrenTree) || [];
    },

    /** Menus (outermost first) leading to the entry of the page being displayed, or []. */
    get sidebarActivePath() {
        const { selectedMenuId, activeActionId } = this.sidebarState;
        if (!activeActionId) {
            return [];
        }
        const sections = this.sidebarSections;
        const matchesAction = (menu) => menu.actionID === activeActionId;
        const path =
            (selectedMenuId &&
                findLeafPath(sections, (menu) => menu.id === selectedMenuId && matchesAction(menu))) ||
            findLeafPath(sections, matchesAction);
        return path || [];
    },

    get sidebarActiveMenuId() {
        return this.sidebarActivePath.at(-1)?.id ?? null;
    },

    isSidebarItemActive(menu) {          // the leaf of the current page
        return menu.id === this.sidebarActiveMenuId;
    },

    isSidebarItemParentOfActive(menu) {  // a group containing it
        return menu.id !== this.sidebarActiveMenuId && this.sidebarActivePath.some((m) => m.id === menu.id);
    },

    isSidebarItemOpen(menu) {            // manual toggle wins, else open when it holds the active entry
        const toggled = this.sidebarState.toggledGroups[menu.id];
        return toggled ?? this.isSidebarItemParentOfActive(menu);
    },

    toggleSidebarItem(menu) {
        this.sidebarState.toggledGroups[menu.id] = !this.isSidebarItemOpen(menu);
    },

    get isWebsiteEditing() {
        return !!(this.websiteContext && this.websiteContext.edition);
    },

    // ... launchpadBreadcrumbs, _launchpadAppCrumb, searchShortcutKey, isLaunchpadOpen,
    //     launchpadHasContext, openLaunchpad, onAllAppsBtnClick, toggleLaunchpad,
    //     closeLaunchpad: UNCHANGED from the original file.
});
```

### 4.3 `sidebar/sidebar.scss` (whole file)

The two `.o_action_manager` blocks near the top are the content offset. The original used
`padding-left`; at the time of writing the owner had switched them to `margin-left` plus a
border/radius. Keep whichever the file already uses, but use the **same property** in the
mobile reset at the bottom (see section 6).

```scss
// Sidebar: the menu of the current app (Dashboard, Customers, Vendors, ...)
// as a vertical list. Menus with children are collapsible groups.
$cy-sidebar-width: 240px;
$cy-sidebar-navbar-height: 46px;

// The navbar logo block (webclient/navbar) is as wide as the sidebar.
:root {
    --cy-sidebar-width: #{$cy-sidebar-width};
}

body:has(.cy_menu_sidebar) .o_action_manager {
    margin-left: $cy-sidebar-width !important;   // original: padding-left
}

body:has(header.o_navbar[style*="display: none"]) .o_navbar,
body:has(header.o_navbar[style*="display: none"]) .o_action_manager {
    margin-left: 0 !important;                   // original: padding-left
}

.cy_menu_sidebar {
    --sidebar-text-color: var(--cy-navbar-text);
    --sidebar-text-color-active: var(--cy-navbar-text-hover);
    --sidebar-bg-color: var(--cy-navbar-bg);
    --sidebar-border-color: var(--cy-navbar-border);
    --sidebar-bg-hover: var(--cy-navbar-hover-bg);
    --sidebar-bg-active: var(--cy-navbar-active-bg);

    position: fixed;
    top: $cy-sidebar-navbar-height;
    bottom: 0;              // NOT height:100% -> that overflowed the viewport by 46px and hid the search row
    left: 0;
    width: $cy-sidebar-width;
    background-color: var(--sidebar-bg-color);
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 0;
    overflow-x: hidden;
    overflow-y: auto;
    scrollbar-width: none;
}

.cy_menu_sidebar::-webkit-scrollbar {
    display: none;
}

.cy_menu_sidebar_header {
    width: 100%;
    display: flex;
    align-items: center;
    // Same inset as the menu entries below (8px list + 12px entry padding).
    padding: 0 20px;
    position: sticky;
    top: 0;
    height: 60px;
    flex-shrink: 0;
    background-color: var(--sidebar-bg-color);
    z-index: 1;
    border-bottom: 1px solid var(--sidebar-border-color);
}

.cy_menu_sidebar_app_name {
    min-width: 0;
    color: var(--sidebar-text-color-active);
    font-size: 16px;
    font-weight: 600;
    text-decoration: none;

    &:hover {
        color: var(--sidebar-text-color-active);
        text-decoration: none;
    }
}

.cy_menu_sidebar_menu,
.cy_sidebar_children {
    list-style: none;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.cy_menu_sidebar_menu {
    width: 100%;
    padding: 8px;
}

.cy_sidebar_children {
    padding: 2px 0 0;
}

.cy_sidebar_link {
    // Nested entries are indented by --cy-sidebar-depth (set by the template).
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    min-height: 36px;
    padding: 6px 12px 6px calc(12px + var(--cy-sidebar-depth, 0) * 16px);
    border: 0;
    border-radius: 8px;
    background-color: transparent;
    color: var(--sidebar-text-color);
    font-size: 14px;
    text-align: left;
    text-decoration: none;
    cursor: pointer;
    transition: background-color 0.2s, color 0.2s;

    &:hover {
        background-color: var(--sidebar-bg-hover);
        color: var(--sidebar-text-color-active);
        text-decoration: none;
    }

    &:focus-visible {
        outline: 2px solid $o-brand-primary;
        outline-offset: -2px;
    }
}

.cy_sidebar_label {
    min-width: 0;
}

.cy_sidebar_chevron {
    flex-shrink: 0;
    font-size: 18px;
    line-height: 1;
    transition: transform 0.2s ease;
}

.cy_sidebar_open>.cy_sidebar_link .cy_sidebar_chevron {
    transform: rotate(180deg);
}

// A group that holds the page being displayed.
.cy_sidebar_has_active>.cy_sidebar_link {
    color: var(--sidebar-text-color-active);
    font-weight: 600;
}

// The entry of the page being displayed.
.cy_sidebar_active>.cy_sidebar_link {
    background-color: var(--sidebar-bg-active);
    color: var(--sidebar-text-color-active);
    font-weight: 600;
    // optional accent used originally: box-shadow: inset 3px 0 0 $o-brand-primary;
}

// Search shortcut, pinned to the bottom of the sidebar.
.cy_menu_sidebar_search {
    margin-top: auto;
    width: 100%;
    padding: 0;
    position: sticky;
    bottom: 0;
    flex-shrink: 0;
    background-color: var(--sidebar-bg-color);
    border-top: 1px solid var(--sidebar-border-color);
}

.cy_menu_sidebar_search_container {
    display: flex;
    align-items: center;
    width: 100%;
    height: 60px;
    padding: 2.5px;
    cursor: pointer;
    color: var(--sidebar-text-color);
    transition: background-color 0.2s;

    &:hover {
        background-color: var(--sidebar-bg-hover);
    }

    .ri-search-line {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 44px;
        height: 40px;
        font-size: 22px;
        flex-shrink: 0;
    }
}

.cy_menu_sidebar_search_text_col {
    min-width: 0;
    overflow: hidden;
    display: flex;
    justify-content: space-between;
    align-items: center;
    width: 100%;
    padding-right: 12px;
}

.cy_menu_sidebar_search_text {
    display: block;
    font-size: 14px;
    white-space: nowrap;
}

.cy_menu_sidebar_search_text_hotkey {
    background-color: var(--sidebar-bg-active);
    border-radius: 4px;
    font-size: 12px;
    padding: 0 6px;
}

// Desktop-only pattern: on mobile the burger menu handles apps/sections.
@include media-breakpoint-down(md) {
    .cy_menu_sidebar {
        display: none !important;
    }

    body:has(.cy_menu_sidebar) .o_navbar,
    body:has(.cy_menu_sidebar) .o_action_manager {
        padding-left: 0 !important;   // must match the property used for the offset above
    }
}
```

### 4.4 `navbar/navbar.xml` (the `web.NavBar` extension block)

Keep the `cyllo_web.NavBar.AppsMenuRemoveDesktop` template at the top untouched. In the
`web.NavBar` extension, the two old `position="attributes"` xpaths become:

```xml
<xpath expr="//DropdownItem[@t-esc='currentApp.name']" position="replace">
    <div t-if="!env.isSmall" class="cy_navbar_brand">
        <img src="/cyllo_web/static/src/img/cyllo_logo.svg" class="cy_navbar_brand_icon" alt="Cyllo"/>
        <button type="button" class="cy_navbar_launchpad_toggle"
                t-att-data-tooltip="launchpadState.isOpen ? 'Close' : 'Apps'"
                data-tooltip-position="bottom"
                t-att-aria-label="launchpadState.isOpen ? 'Close' : 'Apps'"
                t-on-click="toggleLaunchpad">
            <i t-attf-class="{{ launchpadState.isOpen ? 'ri-arrow-left-s-line' : 'ri-apps-2-fill' }}"/>
        </button>
    </div>
</xpath>
<xpath expr="//t[@t-call='web.NavBar.SectionsMenu']" position="replace"/>
<!-- the existing .o_navbar_breadcrumbs "before" xpath with .cy_launchpad_navbar stays -->
```

Safe to remove the sections call: no other module in `cyllo/` or `odoo/addons` xpaths
`web.NavBar.SectionsMenu` (grep'd). To keep the sections in the top bar as well, drop only
the second xpath.

### 4.5 `navbar/navbar.scss` (inside the `.o_main_navbar { ... }` block)

Add after `.cy_launchpad_navbar`:

```scss
    // Cyllo logo + launchpad (Apps) toggle, as wide as the sidebar.
    .cy_navbar_brand {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-shrink: 0;
        width: var(--cy-sidebar-width, 240px);
        padding: 0 8px 0 16px;
    }

    .cy_navbar_brand_icon {
        width: auto;
        height: 28px;
        object-fit: contain;
        flex-shrink: 0;
    }

    .cy_navbar_launchpad_toggle {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 36px;
        height: 36px;
        padding: 0;
        border: 0;
        border-radius: 8px;
        background: transparent;
        color: var(--cy-navbar-text);
        font-size: 22px;
        cursor: pointer;
        flex-shrink: 0;
        transition: background-color 0.2s;

        &:hover {
            background-color: var(--cy-navbar-hover-bg);
            color: var(--cy-navbar-text-hover);
        }

        >i {
            line-height: normal;
        }
    }
```

Delete (dead now): both `.o_menu_brand { ... }` blocks, `.o_menu_sections_more { ... }`,
`.o_menu_sections { ... }`; and in the `prefers-reduced-motion` list remove the
`.o_main_navbar .o_menu_brand` and `.o_main_navbar .o_menu_sections` selectors (keep
`.o_main_navbar .cy_launchpad_navbar`).

### 4.6 `navbar/navbar.dark.scss`

```scss
// The sidebar is rendered inside the navbar header but outside .o_main_navbar,
// so it needs the navbar tokens too.
.o_main_navbar,
.cy_menu_sidebar {
    /* existing --cy-navbar-* tokens unchanged */
}
```

### 4.7 `launchpad/launchpad.scss`

Delete the rule (and its 2-line comment above it):
`body.cy_launchpad_open.cy_menu_sidebar_open .o_navbar, body.cy_launchpad_open.cy_menu_sidebar_open .o_action_manager { padding-left: 0 !important; }`
(the `cy_menu_sidebar_open` body class no longer exists).

## 5. Why it is built this way (pitfalls already hit)

- **Sidebar is outside `.o_main_navbar`.** The dark `--cy-navbar-*` tokens are declared only
  on `.o_main_navbar`, so without 4.6 the sidebar falls back to the light `:root` values in
  dark mode. Navbar-side styles (brand block, toggler) are inside `.o_main_navbar` and are fine.
- **Sass variables do not cross files.** `navbar/**` compiles before `sidebar/**`, so
  `$cy-sidebar-width` is invisible to `navbar.scss`; hence the `--cy-sidebar-width` custom
  property on `:root` (with a `240px` fallback in `navbar.scss`).
- **Upstream `NavBar.onNavBarDropdownItemSelection` does not return the `selectMenu` promise**,
  so the active entry cannot be set after awaiting it. Active state is therefore *derived*:
  `currentController.action.id === menu.actionID`, refreshed on `ACTION_MANAGER:UI-UPDATED`
  (skipped for the launchpad and for `mode === "new"` dialogs). `selectedMenuId` only breaks
  ties when two menus share one action.
- **Leaf vs ancestor classes**: `cy_sidebar_active` = leaf only, `cy_sidebar_has_active` =
  its ancestors. The scroll-into-view selector relies on this (`.cy_sidebar_active > .cy_sidebar_link`
  would otherwise hit the outermost group first).
- **Recursive `t-call`** works with `t-set` of `item`/`depth` inside the call body (same
  pattern as `web.SectionMenu`); the caller's scope is not modified.
- **No app icons any more**: `AppIcon` template, `getSvg`, `orderedApps` are gone; apps are
  reached through the Apps toggler (launchpad). `getOrderedApps` is still used by `launchpad.js`.
- **Toggler/brand render only on desktop** (`!env.isSmall`), like the old brand item.
- Menus with children ignore their own action (same rule as Odoo's top bar); only leaves link.

## 6. Known limits / things to flag to the owner

- A menu whose action is an `ir.actions.server` opens a *different* action, so it is not
  highlighted (window/client actions are fine).
- If the owner uses `margin-left` for the content offset, the mobile reset in the SCSS must
  reset `margin-left`, not `padding-left`, or phones keep a 240px gap.
- `Home` app has no sub-menus: the list is empty there (expected).
- Opening the website editor hides the sidebar (`t-if="!isWebsiteEditing"`) but the navbar logo
  block stays; the app name is then not shown anywhere.

## 7. Verification recipe (cheap path)

Rules from `AGENTS.md`: test on **port 8119** only; never stop the owner's server (it runs on
8019); stop only the process you started. `odoo-bin` lives at `odoo/odoo-bin` (repo root has
none): run from `/home/cybrosys/Cyllo`:

```bash
.venv/bin/python3 odoo/odoo-bin -c odoo.conf --http-port=8119 &     # keep its PID, kill it afterwards
```

A running server caches the compiled asset bundle: **restart the test server after every edit**.
Databases seen: `cyllo` and `cyllo_demo` (both have Accounting; `cyllo` was used).

**Log in without a password** (no DB write; creates only a session file), then use the SID as the
`session_id` cookie for `localhost`:

```bash
cat > /path/to/scratchpad/mksession.py <<'EOF'
from odoo.http import root
user = env.ref('base.user_admin')
sess = root.session_store.new()
sess.update({'db': env.cr.dbname, 'login': user.login, 'uid': user.id,
             'context': dict(user.context_get()),
             'session_token': user._compute_session_token(sess.sid)})
root.session_store.save(sess)
print("SID", sess.sid)
EOF
.venv/bin/python3 odoo/odoo-bin shell -c odoo.conf -d cyllo --no-http < /path/to/scratchpad/mksession.py | grep ^SID
```

**Browser**: `google-chrome --headless=new --remote-debugging-port=9333 --user-data-dir=<tmp> --no-sandbox`
and drive it over CDP with `websocket-client` (already in `.venv`): `Network.setCookie`
(`session_id`, domain `localhost`), `Emulation.setDeviceMetricsOverride` 1440x900,
`Page.navigate http://localhost:8119/cyllo/customer-invoices`, wait for
`.cy_menu_sidebar_menu .cy_sidebar_item`, then `Runtime.evaluate` / `Page.captureScreenshot`.

Expected (Accounting, 1440x900):

- Top-level sidebar entries: Dashboard, Customers, Vendors, Bank Statement, Accounting, Review,
  Reporting, Configuration (groups except Dashboard). `.o_menu_sections` and `.o_menu_brand`
  do not exist.
- On `/cyllo/customer-invoices`: `Invoices` has `.cy_sidebar_active`; `Customers` has
  `.cy_sidebar_open.cy_sidebar_has_active`. Clicking a group toggles `.cy_sidebar_open`.
- Rects `[left, top, w, h]`: `.cy_navbar_brand` [0,0,240,~45]; `.cy_navbar_launchpad_toggle`
  [~196,5,36,36]; `.cy_menu_sidebar_header` [0,46,240,60]; `.cy_menu_sidebar_app_name` text
  "Accounting" at left=20.
- Click `.cy_navbar_launchpad_toggle`: URL gains `/launchpad`, icon `ri-arrow-left-s-line`,
  sidebar highlight kept; click again returns. Click `.cy_menu_sidebar_app_name` -> `/cyllo/accounting`.
- No `Runtime.exceptionThrown` / console errors.

Dark bundle compile check (convention from `CONVENTIONS.md` section 5), in the odoo shell:
`b = env['ir.qweb']._get_asset_bundle('cyllo_web.assets_backend_dark', css=True, js=False)`;
`len(b.css_errors) == 0` and the CSS contains `.o_main_navbar,.cy_menu_sidebar{--cy-navbar-bg`.
Do the same for `web.assets_backend`.
