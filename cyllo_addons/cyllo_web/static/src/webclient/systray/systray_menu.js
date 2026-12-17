/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { ErrorHandler } from "@web/core/utils/components";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { useService } from "@web/core/utils/hooks";
import { Component, onPatched, onWillUnmount, proxy, useProps } from "@odoo/owl";


const systrayRegistry = registry.category("systray");

const FIXED_KEYS = new Set(["web.debug_mode_menu", "web.user_menu", "SwitchCompanyMenu"]);

const MOBILE_FIXED_KEYS = new Set(["burger_menu"]);

const ORDER_STORAGE_KEY = "systray_order";
const LEGACY_PIN_STORAGE_KEY = "systray_pinned_keys";

const ITEM_META = {
    "mail.messaging_menu": { label: "Messages", icon: "ri-wechat-2-line" },
    "mail.activity_menu": { label: "Activities", icon: "ri-calendar-line" },
    "StickyNotesSystray": { label: "Sticky Notes", icon: "ri-sticky-note-line" },
    "cyllo_web.master_search": { label: "Master Search", icon: "ri-search-line" },
    "burger_menu": { label: "Mobile Menu", icon: "ri-menu-line" },
    "discuss.CallMenu": { label: "Call Menu", icon: "ri-phone-line" },
    "WhatsappIcon": { label: "Whatsapp", icon: "ri-whatsapp-line" },
};

const ICON_OVERLAY_KEYS = new Set(["discuss.CallMenu"]);

function itemLabel(key) {
    if (ITEM_META[key]?.label) {
        return ITEM_META[key].label;
    }
    return key
        .split(".")
        .pop()
        .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
        .replace(/_/g, " ")
        .trim();
}

function itemIcon(key) {
    return ITEM_META[key]?.icon || "ri-shapes-line";
}

function itemMetaIcon(key) {
    return ICON_OVERLAY_KEYS.has(key) ? itemIcon(key) : null;
}

export class SystrayMenu extends Component {
    static template = "cyllo_web.SystrayMenu";
    static components = { Dropdown, ErrorHandler };
    props = useProps({});

    setup() {
        super.setup(...arguments);
        this.ui = useService("ui");
        this.state = proxy({
            order: this._loadOrder(),
            rev: 0,
            dragging: null,
            hoverSuppressed: false,
        });
        this._dragStartOrder = null;
        this._hoverReleaseHandler = null;
        this._flipFrom = null;
        this._flipAnimations = new Map();
        this._flipRetries = 0;

        onPatched(() => this._flushFlip());

        const render = () => this.state.rev++;
        systrayRegistry.addEventListener("UPDATE", render);
        onWillUnmount(() => {
            systrayRegistry.removeEventListener("UPDATE", render);
            this._detachDocumentDragListeners();
            this._detachHoverReleaseListeners();
        });
    }


    get items() {
        return systrayRegistry
            .getEntries()
            .map(([key, value]) => ({ key, ...value }))
            .filter((item) => ("isDisplayed" in item ? item.isDisplayed(this.env) : true))
            .reverse();
    }

    _isFixed(item) {
        return (
            FIXED_KEYS.has(item.key) ||
            (this.ui.isSmall && MOBILE_FIXED_KEYS.has(item.key))
        );
    }

    get fixedItems() {
        return this.items.filter((item) => this._isFixed(item));
    }

    get flexItems() {
        return this.items.filter((item) => !this._isFixed(item));
    }

    _orderedKeys() {
        const flexKeys = this.flexItems.map((item) => item.key);
        const stored = (this.state.order || []).filter((key) => flexKeys.includes(key));
        const fresh = flexKeys.filter((key) => !stored.includes(key));
        return [...stored, ...fresh];
    }

    _orderedItems() {
        const byKey = new Map(this.flexItems.map((item) => [item.key, item]));
        return this._orderedKeys()
            .map((key) => byKey.get(key))
            .filter(Boolean);
    }

    get trayItems() {
        return this._orderedItems().map((item) => ({
            ...item,
            metaIcon: itemMetaIcon(item.key),
        }));
    }

    get managedItems() {
        return this._orderedItems().map((item) => ({
            ...item,
            label: itemLabel(item.key),
            icon: itemIcon(item.key),
            metaIcon: itemMetaIcon(item.key),
        }));
    }


    onDragStart(item, ev) {
        this._releaseHoverSuppression();
        this.state.dragging = item.key;
        this._dragStartOrder = this._orderedKeys();
        this._flipFrom = null;
        this._flipRetries = 0;
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("text/plain", item.key);
        }
        document.addEventListener("dragenter", this._onDocumentDragEnter, true);
        document.addEventListener("dragover", this._onDocumentDragOver, true);
        document.addEventListener("drop", this._onDocumentDrop, true);
    }

    _onDocumentDragEnter = (ev) => {
        this._onDocumentDragMove(ev);
    };

    _onDocumentDragOver = (ev) => {
        this._onDocumentDragMove(ev);
    };

    _onDocumentDragMove(ev) {
        if (!this.state.dragging || !this._pointerInManager(ev)) {
            return;
        }
        ev.preventDefault();
        if (ev.dataTransfer) {
            ev.dataTransfer.dropEffect = "move";
        }
        this._moveToPointer(ev.clientY);
    }

    _onDocumentDrop = (ev) => {
        if (!this.state.dragging || !this._pointerInManager(ev)) {
            return;
        }
        ev.preventDefault();
        this._moveToPointer(ev.clientY);
        this._commitDrop();
    };

    _moveToPointer(clientY) {
        const dragKey = this.state.dragging;
        const slot = dragKey && this._dropSlotAt(clientY);
        if (slot) {
            this._moveDraggedTo(dragKey, slot.targetKey, slot.after);
        }
    }

    _dropSlotAt(clientY) {
        const rows = this._visibleRowElements();
        if (!rows.length) {
            return null;
        }
        for (const row of rows) {
            if (clientY < this._rowTop(row) + row.offsetHeight / 2) {
                return { targetKey: row.dataset.systrayKey, after: false };
            }
        }
        const last = rows[rows.length - 1];
        return { targetKey: last.dataset.systrayKey, after: true };
    }

    _rowTop(row) {
        const parent = row.offsetParent;
        if (!parent) {
            return row.getBoundingClientRect().top;
        }
        const rect = parent.getBoundingClientRect();
        return rect.top + parent.clientTop - parent.scrollTop + row.offsetTop;
    }

    _moveDraggedTo(dragKey, targetKey, after) {
        const keys = this._orderedKeys();
        const from = keys.indexOf(dragKey);
        const hovered = keys.indexOf(targetKey);
        if (from < 0 || hovered < 0) {
            return;
        }
        let to = hovered + (after ? 1 : 0);
        if (from < to) {
            to -= 1;
        }
        if (to === from) {
            return;
        }

        this._flipFrom = new Map(
            this._rowElements().map((row) => [row.dataset.systrayKey, row.offsetTop])
        );
        this._flipRetries = 0;

        keys.splice(from, 1);
        keys.splice(to, 0, dragKey);
        this.state.order = keys;
    }

    onDragEnd(ev) {
        if (!this.state.dragging) {
            return;
        }
        const dropEffect = ev?.dataTransfer?.dropEffect;
        if (dropEffect && dropEffect !== "none") {
            this._saveOrder(this._orderedKeys());
        } else if (this._dragStartOrder) {
            this._flipFrom = new Map(
                this._rowElements().map((row) => [row.dataset.systrayKey, row.offsetTop])
            );
            this._flipRetries = 0;
            this.state.order = this._dragStartOrder;
        }
        this._clearDragState();
    }

    _commitDrop() {
        if (!this.state.dragging) {
            return;
        }
        this._saveOrder(this._orderedKeys());
        this._clearDragState();
    }

    _pointerInManager(ev) {
        const manager = document.querySelector(".tray_manager");
        const card = manager?.closest(".o-dropdown--menu") || manager;
        if (!card) {
            return false;
        }
        const rect = card.getBoundingClientRect();
        return (
            ev.clientX >= rect.left &&
            ev.clientX <= rect.right &&
            ev.clientY >= rect.top &&
            ev.clientY <= rect.bottom
        );
    }

    _visibleRowElements() {
        return this._rowElements().filter(
            (row) => row.getBoundingClientRect().height > 0
        );
    }

    _rowElements() {
        return [...document.querySelectorAll(".tray_manager .tray_row")];
    }

    _flushFlip() {
        if (!this._flipFrom) {
            return;
        }
        const previousPositions = this._flipFrom;
        const rows = this._rowElements();
        const previousKeys = [...previousPositions.keys()];
        const currentKeys = rows.map((row) => row.dataset.systrayKey);
        const moved =
            currentKeys.length !== previousKeys.length ||
            currentKeys.some((key, index) => key !== previousKeys[index]);
        if (!moved) {
            if (this._flipRetries++ < 4) {
                requestAnimationFrame(() => this._flushFlip());
            } else {
                this._flipFrom = null;
            }
            return;
        }
        this._flipFrom = null;
        this._flipRetries = 0;
        for (const row of rows) {
            const key = row.dataset.systrayKey;
            if (!previousPositions.has(key)) {
                continue;
            }
            const delta = previousPositions.get(key) - row.offsetTop;
            if (!delta) {
                continue;
            }
            this._flipAnimations.get(key)?.cancel();
            const animation = row.animate(
                [
                    { transform: `translateY(${delta}px)` },
                    { transform: "translateY(0)" },
                ],
                { duration: 160, easing: "ease-out" }
            );
            this._flipAnimations.set(key, animation);
            animation.onfinish = () => {
                if (this._flipAnimations.get(key) === animation) {
                    this._flipAnimations.delete(key);
                }
            };
        }
    }

    _clearDragState() {
        this.state.dragging = null;
        this._dragStartOrder = null;
        this._detachDocumentDragListeners();
        this._suppressHoverUntilPointerMoves();
    }

    _detachDocumentDragListeners() {
        document.removeEventListener("dragenter", this._onDocumentDragEnter, true);
        document.removeEventListener("dragover", this._onDocumentDragOver, true);
        document.removeEventListener("drop", this._onDocumentDrop, true);
    }

    _suppressHoverUntilPointerMoves() {
        this.state.hoverSuppressed = true;
        if (this._hoverReleaseHandler) {
            return;
        }
        this._hoverReleaseHandler = () => this._releaseHoverSuppression();
        document.addEventListener("pointermove", this._hoverReleaseHandler, true);
    }

    _releaseHoverSuppression() {
        this._detachHoverReleaseListeners();
        this.state.hoverSuppressed = false;
    }

    _detachHoverReleaseListeners() {
        if (!this._hoverReleaseHandler) {
            return;
        }
        document.removeEventListener("pointermove", this._hoverReleaseHandler, true);
        this._hoverReleaseHandler = null;
    }


    onMetaEntryClick(item, ev) {
        if (!item.metaIcon) {
            return;
        }
        const toggle =
            ev.currentTarget.querySelector(".o-discuss-CallMenu-dropdownMore") ||
            ev.currentTarget.querySelector("[aria-expanded]");
        if (!toggle || toggle.contains(ev.target)) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        toggle.click();
    }

    onRowClick(item, ev) {
        if (ev.target.closest(".tray_handle")) {
            return;
        }
        if (ev.target.closest(".tray_trigger")) {
            return;
        }
        const trigger =
            ev.currentTarget.querySelector(
                ".tray_trigger .o-discuss-CallMenu-dropdownMore"
            ) ||
            ev.currentTarget.querySelector(".tray_trigger [aria-expanded]") ||
            ev.currentTarget.querySelector(".tray_trigger button");
        if (trigger) {
            trigger.click();
        }
    }

    handleItemError(error, item) {
        item.isDisplayed = () => false;
        Promise.resolve().then(() => {
            throw error;
        });
    }


    _loadOrder() {
        try {
            const stored = JSON.parse(localStorage.getItem(ORDER_STORAGE_KEY) || "null");
            if (Array.isArray(stored)) {
                return stored.filter((key) => typeof key === "string");
            }
        } catch {
        }
        try {
            const pins = JSON.parse(localStorage.getItem(LEGACY_PIN_STORAGE_KEY) || "null");
            if (Array.isArray(pins)) {
                const migrated = pins.filter((key) => typeof key === "string");
                localStorage.setItem(ORDER_STORAGE_KEY, JSON.stringify(migrated));
                localStorage.removeItem(LEGACY_PIN_STORAGE_KEY);
                return migrated;
            }
        } catch {
        }
        return [];
    }

    _saveOrder(order) {
        try {
            localStorage.setItem(ORDER_STORAGE_KEY, JSON.stringify(order));
        } catch {
        }
    }
}

NavBar.components = { ...NavBar.components, SystrayMenu };

patch(Dropdown.prototype, {
    handleMouseEnter() {
        const target = this.target;
        if (target?.closest(".tray_menu, .tray_manager")) {
            return;
        }
        super.handleMouseEnter();
    },
});
