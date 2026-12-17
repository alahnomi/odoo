/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { CommandPalette } from "@web/core/commands/command_palette";
import { _t } from "@web/core/l10n/translation";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { patch } from "@web/core/utils/patch";
import { scrollTo } from "@web/core/utils/scrolling";

const APPS_LAYOUT_STORAGE_KEY = "commandPaletteAppsLayout";

const PALETTE_TABS = [
    { id: "all", label: _t("All") },
    { id: "shortcuts", label: _t("Shortcuts") },
    { id: "apps", label: _t("Apps") },
];
const GRID_CATEGORIES = ["shortcuts", "apps"];

patch(CommandPalette.prototype, {
    setup() {
        super.setup();
        const storedLayout = browser.localStorage.getItem(APPS_LAYOUT_STORAGE_KEY);
        this.state.appsLayout = ["grid", "list"].includes(storedLayout) ? storedLayout : "grid";
        this.state.activeTab = "all";

        useHotkey("ArrowLeft", () => this.selectCommandAndScrollTo("PREV", "horizontal"), {
            bypassEditableProtection: true,
            allowRepeat: true,
            isAvailable: () => this.isGridNavigationActive,
        });
        useHotkey("ArrowRight", () => this.selectCommandAndScrollTo("NEXT", "horizontal"), {
            bypassEditableProtection: true,
            allowRepeat: true,
            isAvailable: () => this.isGridNavigationActive,
        });
    },

    debounceSearch(value) {
        const { searchValue } = this.processSearchValue(value);
        if (searchValue) {
            this.state.activeTab = "all";
        }
        super.debounceSearch(value);
    },

    async setCommands(namespace, options) {
        await super.setCommands(namespace, options);
        this.ensureVisibleSelection();
    },

    get paletteTabs() {
        return PALETTE_TABS;
    },

    get showPaletteTabs() {
        return this.state.namespace === "/";
    },

    get visibleCommands() {
        return (this.state.commands || []).filter((command) => this.isCommandVisible(command));
    },

    get commandsByCategory() {
        return super.commandsByCategory.filter((category) =>
            this.isCommandVisible({ category: category.keyId })
        );
    },

    get hasLayoutSwitch() {
        return (
            this.state.namespace === "/" &&
            (this.state.commands || []).some((command) =>
                GRID_CATEGORIES.includes(command.category)
            )
        );
    },

    get paletteEmptyMessage() {
        if (this.state.namespace !== "/" || this.state.activeTab === "all") {
            return this.state.emptyMessage;
        }
        const hasSearch = Boolean(this.state.searchValue);
        if (this.state.activeTab === "shortcuts") {
            return hasSearch
                ? _t("No shortcut found")
                : _t('No shortcuts added yet. Use "Add to Shortcuts" on any screen.');
        }
        return hasSearch ? _t("No app found") : this.state.emptyMessage;
    },

    setPaletteTab(tab) {
        if (!PALETTE_TABS.some((item) => item.id === tab) || this.state.activeTab === tab) {
            return;
        }
        this.state.activeTab = tab;
        this.ensureVisibleSelection();
        this.inputRef()?.focus();
    },

    isCommandVisible(command) {
        if (
            this.state.namespace !== "/" ||
            !this.state.activeTab ||
            this.state.activeTab === "all"
        ) {
            return true;
        }
        return command?.category === this.state.activeTab;
    },

    ensureVisibleSelection() {
        const selected = this.state.selectedCommand;
        if (selected && this.isCommandVisible(selected)) {
            return;
        }
        const first = this.visibleCommands[0];
        this.selectCommand(first ? this.state.commands.indexOf(first) : -1);
    },

    setAppsLayout(mode) {
        this.state.appsLayout = mode;
        browser.localStorage.setItem(APPS_LAYOUT_STORAGE_KEY, mode);
    },

    get isGridNavigationActive() {
        return (
            this.state.appsLayout === "grid" &&
            GRID_CATEGORIES.includes(this.state.selectedCommand?.category) &&
            this.isCommandVisible(this.state.selectedCommand)
        );
    },

    getGridColumnCount(category) {
        const gridEl = this.listboxRef()?.querySelector(
            `.o_command_category[data-category="${category}"].o_command_category_grid`
        );
        if (!gridEl) {
            return 1;
        }
        const columns = getComputedStyle(gridEl).gridTemplateColumns
            .split(" ")
            .filter(Boolean).length;
        return columns || 1;
    },

    selectAndScroll(command) {
        if (!command) {
            return;
        }
        const index = this.state.commands.indexOf(command);
        this.selectCommand(index);
        const commandEl = this.listboxRef()?.querySelector(`#o_command_${index}`);
        if (commandEl) {
            scrollTo(commandEl, { scrollable: this.listboxRef() });
        }
    },

    selectVisibleCommand(type) {
        this.mouseSelectionActive = false;
        const commands = this.visibleCommands;
        if (!commands.length) {
            return;
        }
        let index = commands.indexOf(this.state.selectedCommand);
        if (index === -1) {
            index = 0;
        }
        const step = type === "NEXT" ? 1 : -1;
        const nextIndex = (index + step + commands.length) % commands.length;
        this.selectAndScroll(commands[nextIndex]);
    },

    selectGridCommand(type) {
        this.mouseSelectionActive = false;
        const selected = this.state.selectedCommand;
        if (!selected) {
            return;
        }
        const category = selected.category;
        const commands = this.visibleCommands.filter(
            (command) => command.category === category
        );
        const index = commands.indexOf(selected);
        if (index === -1) {
            return;
        }
        const columns = this.getGridColumnCount(category);
        const delta = type === "NEXT" ? columns : -columns;
        const nextIndex = index + delta;
        if (nextIndex >= 0 && nextIndex < commands.length) {
            this.selectAndScroll(commands[nextIndex]);
            return;
        }

        const categories = this.commandsByCategory;
        const categoryIndex = categories.findIndex((item) => item.keyId === category);
        if (categoryIndex === -1) {
            return;
        }
        const step = type === "NEXT" ? 1 : -1;
        const adjacent = categories[categoryIndex + step];
        if (adjacent) {
            this.selectAndScroll(
                type === "NEXT" ? adjacent.commands[0] : adjacent.commands.at(-1)
            );
            return;
        }
        const edgeCommand = type === "NEXT" ? commands.at(-1) : commands[0];
        if (edgeCommand !== selected) {
            this.selectAndScroll(edgeCommand);
        }
    },

    selectCommandAndScrollTo(type, axis = "vertical") {
        if (axis === "horizontal" || !this.isGridNavigationActive) {
            return this.selectVisibleCommand(type);
        }
        return this.selectGridCommand(type);
    },
});
