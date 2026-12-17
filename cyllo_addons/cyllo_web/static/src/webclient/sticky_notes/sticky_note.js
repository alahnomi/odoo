/** @odoo-module **/
import { useService, useBus } from "@web/core/utils/hooks";
import { Component, onWillStart, proxy, signal, useListener, t, useProps, Portal } from "@odoo/owl";
import { StickyNoteAdd } from "./sticky_notes_add";
import { StickyNoteCreate } from "./sticky_notes_create";
import { StickyNoteItem } from "./sticky_notes_item";
import { StickyNoteUpdate } from "./sticky_notes_update";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";

const DRAG_THRESHOLD = 6;
const DRAG_SKIP_SELECTOR = 'button, input, textarea, select, a, .ri-close-line, .cy_sticky_notes_remove_icon, .cy_sticky_notes_pin_icon, .o_pin_view, .cy_sticky_notes_edit_btn, .o_cancel_edit, .form-check-input, [role="button"], .cy_sticky_notes_checklist_remove_btn, .cy_sticky_notes_checklist_add_btn, .o_floating_redock_btn';

export class StickyNotes extends Component {
    props = useProps({
        isPanelOpen: t.boolean().optional(),
    });

    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
        this.notificationService = useService("notification");
        this.action = useService("action");
        this.pallet = signal.ref();
        this.searchInputRef = signal.ref();
        this.notesListRef = signal.ref();
        this.menuRef = signal.ref();

        this.state = proxy({
            isEdit: false,
            startWithChecklist: false,
            startWithDrawing: false,
            notes: [],
            floatingNotes: [],
            edit_note_id: null,
            showSearch: false,
            searchQuery: "",
            showRedockZone: false,
            currentViewKey: null,
        });

        this._drag = null;
        this._ghostEl = null;

        useListener(document, "keydown", (ev) => this.onKeyDown(ev));
        useListener(document, "pointermove", (ev) => this._onDocPointerMove(ev));
        useListener(document, "pointerup", (ev) => this._onDocPointerUp(ev));
        useListener(document, "pointercancel", () => this._cancelActiveDrag());
        useListener(window, "blur", () => this._cancelActiveDrag());

        useListener(window, "storage", (ev) => {
            if (ev.key === `sticky_notes_floating_${user.userId}`) {
                this._syncFloatingNotesFromStorage();
            }
        });


        useBus(this.env.bus, "note_updates", ({ detail }) => {
            const newNote = { ...detail, id: Number(detail.id) };
            const existsFloating = this.state.floatingNotes.some((n) => Number(n.id) === newNote.id);
            const existsPanel = this.state.notes.some((n) => Number(n.id) === newNote.id);
            if (!existsFloating && !existsPanel) {
                this.state.notes.push(newNote);
                this._applyNotesSorting();
                this._saveNotesOrder();
            }
            this.state.isEdit = !this.state.isEdit;
        });

        useBus(this.env.bus, "note_remove", ({ detail }) => {
            const targetId = Number(detail);
            const panelIdx = this.state.notes.findIndex((note) => Number(note.id) === targetId);
            if (panelIdx !== -1) {
                this.state.notes.splice(panelIdx, 1);
                this._saveNotesOrder();
            }
            const floatIdx = this.state.floatingNotes.findIndex((n) => Number(n.id) === targetId);
            if (floatIdx !== -1) {
                this.state.floatingNotes.splice(floatIdx, 1);
                this._saveFloatingNotes();
            }
        });

        useBus(this.env.bus, "edit_button", ({ detail }) => {
            if (this.state.isEdit) {
                this.notificationService.add(
                    _t("Cancel the creating note to continue..."),
                    { type: "warning" }
                );
                return;
            }
            this.state.edit_note_id = Number(detail.id);
        });

        useBus(this.env.bus, "close_save", () => {
            this.state.edit_note_id = null;
        });

        useBus(this.env.bus, "close_create", () => {
            this.state.isEdit = false;
        });

        useBus(this.env.bus, "note_edit", ({ detail }) => {
            const updated = { ...detail, id: Number(detail.id) };
            const noteIndex = this.state.notes.findIndex((note) => Number(note.id) === updated.id);
            const floatIdx = this.state.floatingNotes.findIndex((n) => Number(n.id) === updated.id);

            if (floatIdx !== -1) {
                this.state.floatingNotes[floatIdx] = { ...this.state.floatingNotes[floatIdx], ...updated };
                this._saveFloatingNotes();
            } else if (noteIndex !== -1) {
                this.state.notes[noteIndex] = { ...this.state.notes[noteIndex], ...updated };
            } else {
                this.state.notes.push(updated);
            }
            this._applyNotesSorting();
            this.state.isEdit = false;
        });

        useBus(this.env.bus, "note_pinned", ({ detail }) => {
            const targetId = Number(detail.id);
            const noteIndex = this.state.notes.findIndex((note) => Number(note.id) === targetId);
            if (noteIndex !== -1) {
                this.state.notes[noteIndex].is_pinned = detail.is_pinned;
                this._applyNotesSorting();
                this._saveNotesOrder();
            }
            const floatIndex = this.state.floatingNotes.findIndex((note) => Number(note.id) === targetId);
            if (floatIndex !== -1) {
                this.state.floatingNotes[floatIndex].is_pinned = detail.is_pinned;
                this._saveFloatingNotes();
            }
        });

        useBus(this.env.bus, "note_redock", ({ detail }) => {
            this._redockNote(detail);
        });

        useBus(this.env.bus, "note_pin_context_toggle", ({ detail }) => {
            this._togglePinContext(detail.id);
        });

        this.state.currentViewKey = JSON.stringify(this._getCurrentContext());
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.currentViewKey = JSON.stringify(this._getCurrentContext());
        });


        const self = this;
        const current_user = user.userId;
        onWillStart(async () => {
            await this.orm.call(
                "sticky.note",
                "search_read",
                [[["create_uid", "=", current_user]]],
                { order: "is_pinned desc, id desc" }
            ).then(function (result) {
                const formattedResult = result.map((n) => ({ ...n, id: Number(n.id) }));
                const savedFloating = self._loadFloatingNotes();
                const floatingIds = new Set(savedFloating.map((f) => Number(f.id)));

                self.state.notes = self._applyNotesSorting(
                    formattedResult.filter((n) => !floatingIds.has(Number(n.id)))
                );

                self.state.floatingNotes = savedFloating
                    .map((f) => {
                        const noteData = formattedResult.find((n) => Number(n.id) === Number(f.id));
                        return noteData
                            ? { ...noteData, id: Number(noteData.id), x: f.x, y: f.y }
                            : null;
                    })
                    .filter(Boolean);
            });
        });
    }

    _cancelActiveDrag() {
        if (this._drag) {
            this._cleanupDragVisuals(this._drag);
            this._drag = null;
            this.state.showRedockZone = false;
        }
    }


    onNotePointerDown(ev) {
        if (this.state.isEdit || this.state.edit_note_id || this.state.searchQuery) return;
        if (ev.target.closest(DRAG_SKIP_SELECTOR)) return;

        const wrapper = ev.target.closest(".cy_sticky_notes_note_wrapper");
        if (!wrapper) return;

        const noteId = Number(wrapper.dataset.id);
        if (!noteId) return;

        const rect = wrapper.getBoundingClientRect();
        this._drag = {
            type: "panel",
            noteId,
            wrapper,
            startX: ev.clientX,
            startY: ev.clientY,
            offsetX: ev.clientX - rect.left,
            offsetY: ev.clientY - rect.top,
            width: rect.width,
            height: rect.height,
            started: false,
            outsidePanel: false,
            placeholder: null,
        };
        ev.preventDefault();
    }

    onFloatingNotePointerDown(ev, noteId) {
        if (ev.target.closest(DRAG_SKIP_SELECTOR)) return;
        if (this.state.edit_note_id === noteId) return;

        const wrapper = ev.currentTarget;
        const rect = wrapper.getBoundingClientRect();

        this._drag = {
            type: "float",
            noteId,
            wrapper,
            startX: ev.clientX,
            startY: ev.clientY,
            offsetX: ev.clientX - rect.left,
            offsetY: ev.clientY - rect.top,
            width: rect.width,
            height: rect.height,
            started: false,
        };
        ev.preventDefault();
    }


    _onDocPointerMove(ev) {
        if (!this._drag) return;
        const d = this._drag;

        const dx = ev.clientX - d.startX;
        const dy = ev.clientY - d.startY;

        if (!d.started) {
            if (Math.sqrt(dx * dx + dy * dy) < DRAG_THRESHOLD) return;
            d.started = true;
            this._startDragVisuals(d);
        }

        if (d.type === "panel") {
            if (this._ghostEl) {
                this._ghostEl.style.left = `${ev.clientX - d.offsetX}px`;
                this._ghostEl.style.top = `${ev.clientY - d.offsetY}px`;
            }

            const panelEl = this.menuRef();
            const panelRect = panelEl?.getBoundingClientRect();
            const outsidePanel =
                !panelRect ||
                ev.clientX < panelRect.left ||
                ev.clientX > panelRect.right ||
                ev.clientY < panelRect.top ||
                ev.clientY > panelRect.bottom;

            d.outsidePanel = outsidePanel;

            if (d.placeholder) {
                if (outsidePanel) {
                    d.placeholder.style.display = "none";
                } else {
                    d.placeholder.style.display = "";
                    if (this.notesListRef()) {
                        this._updatePanelPlaceholder(ev.clientY, d);
                    }
                }
            }
        } else if (d.type === "float") {
            const newX = Math.min(Math.max(ev.clientX - d.offsetX, 0), window.innerWidth - d.width);
            const newY = Math.min(Math.max(ev.clientY - d.offsetY, 0), window.innerHeight - 60);
            if (d.wrapper) {
                d.wrapper.style.left = `${newX}px`;
                d.wrapper.style.top = `${newY}px`;
            }

            if (this.props.isPanelOpen) {
                const panelEl = this.menuRef();
                const panelRect = panelEl?.getBoundingClientRect();
                const overPanel =
                    !!panelRect &&
                    ev.clientX >= panelRect.left &&
                    ev.clientX <= panelRect.right;
                if (overPanel !== this.state.showRedockZone) {
                    this.state.showRedockZone = overPanel;
                }
            }
        }
    }

    _onDocPointerUp(ev) {
        if (!this._drag) return;
        const d = this._drag;
        this._drag = null;

        if (!d.started) return;

        if (d.type === "panel") {
            if (d.outsidePanel) {
                const x = Math.min(
                    Math.max(ev.clientX - d.offsetX, 0),
                    window.innerWidth - d.width
                );
                const y = Math.min(
                    Math.max(ev.clientY - d.offsetY, 0),
                    window.innerHeight - 60
                );
                this._cleanupDragVisuals(d);
                this._floatNote(d.noteId, x, y);
            } else {
                const afterNoteId = this._getReorderTarget(d);
                this._cleanupDragVisuals(d);
                this._commitPanelReorder(d.noteId, afterNoteId);
            }
        } else if (d.type === "float") {
            const panelEl = this.menuRef();
            const panelRect = panelEl?.getBoundingClientRect();
            const overPanel =
                this.props.isPanelOpen &&
                !!panelRect &&
                ev.clientX >= panelRect.left &&
                ev.clientX <= panelRect.right;

            this.state.showRedockZone = false;
            this._cleanupDragVisuals(d);

            if (overPanel) {
                this._redockNote(d.noteId);
            } else {
                const x = parseFloat(d.wrapper?.style.left) || 0;
                const y = parseFloat(d.wrapper?.style.top) || 0;
                this._moveFloatingNote(d.noteId, x, y);
            }
        }
    }


    _startDragVisuals(d) {
        if (d.type === "panel") {
            if (d.wrapper) d.wrapper.style.display = "none";

            const ph = document.createElement("div");
            ph.className = "cy_sticky_notes_drag_placeholder";
            ph.style.height = `${d.height}px`;
            if (d.wrapper?.parentNode) {
                d.wrapper.parentNode.insertBefore(ph, d.wrapper);
            }
            d.placeholder = ph;

            const noteData = this.state.notes.find((n) => n.id === d.noteId);

            const ghost = document.createElement("div");
            ghost.className = "cy_sticky_notes_drag_ghost";
            const color = noteData?.colour || "rgb(255, 233, 163)";
            const title = noteData?.title ? `<div class="cy_sticky_notes_ghost_title">${noteData.title}</div>` : "";
            const desc = noteData?.description
                ? `<div class="cy_sticky_notes_ghost_desc">${noteData.description}</div>`
                : "";
            ghost.style.cssText = `
                position: fixed;
                width: ${d.width}px;
                left: ${d.startX - d.offsetX}px;
                top: ${d.startY - d.offsetY}px;
                z-index: 9999;
                pointer-events: none;
                border-radius: 10px;
                box-shadow: 0 16px 40px rgba(0,0,0,0.25);
                transform: rotate(1.5deg) scale(1.02);
                opacity: 0.95;
                background-color: ${color};
                padding: 28px 15px 10px 15px;
                min-height: 80px;
            `;
            ghost.innerHTML = title + desc;
            document.body.appendChild(ghost);
            this._ghostEl = ghost;
        } else if (d.type === "float") {
            if (d.wrapper) {
                d.wrapper.classList.add("cy_sticky_notes_is_dragging");
            }
        }
    }

    _cleanupDragVisuals(d) {
        if (this._ghostEl) {
            this._ghostEl.remove();
            this._ghostEl = null;
        }
        if (d) {
            if (d.wrapper) {
                d.wrapper.style.display = "";
                d.wrapper.classList.remove("cy_sticky_notes_is_dragging");
            }
            if (d.placeholder) {
                d.placeholder.remove();
                d.placeholder = null;
            }
        }
    }

    _updatePanelPlaceholder(clientY, d) {
        if (!d.placeholder || !this.notesListRef()) return;
        const wrappers = [
            ...this.notesListRef().querySelectorAll(".cy_sticky_notes_note_wrapper"),
        ].filter((w) => w !== d.wrapper);

        let insertBefore = null;
        for (const w of wrappers) {
            const rect = w.getBoundingClientRect();
            if (clientY < rect.top + rect.height / 2) {
                insertBefore = w;
                break;
            }
        }

        if (insertBefore) {
            this.notesListRef().insertBefore(d.placeholder, insertBefore);
        } else {
            this.notesListRef().appendChild(d.placeholder);
        }
    }

    _getReorderTarget(d) {
        if (!d.placeholder || !this.notesListRef()) return null;
        const parent = this.notesListRef();
        const allChildren = [...parent.children];
        const phIndex = allChildren.indexOf(d.placeholder);
        let afterNoteId = null;
        for (let i = phIndex - 1; i >= 0; i--) {
            const el = allChildren[i];
            if (el !== d.wrapper && el.classList.contains("cy_sticky_notes_note_wrapper")) {
                afterNoteId = Number(el.dataset.id) || null;
                break;
            }
        }
        return afterNoteId;
    }


    _commitPanelReorder(noteId, afterNoteId) {
        const targetId = Number(noteId);
        const targetAfterId = afterNoteId !== null ? Number(afterNoteId) : null;
        const notes = [...this.state.notes];
        const currentIdx = notes.findIndex((n) => Number(n.id) === targetId);
        if (currentIdx === -1) return;

        const [movedNote] = notes.splice(currentIdx, 1);

        if (targetAfterId === null) {
            notes.unshift(movedNote);
        } else {
            const afterIdx = notes.findIndex((n) => Number(n.id) === targetAfterId);
            if (afterIdx !== -1) {
                notes.splice(afterIdx + 1, 0, movedNote);
            } else {
                notes.push(movedNote);
            }
        }

        this.state.notes = notes;
        this._saveNotesOrder();
    }

    _floatNote(noteId, x, y) {
        const id = Number(noteId);
        const idx = this.state.notes.findIndex((n) => Number(n.id) === id);
        if (idx === -1) return;
        const [noteData] = this.state.notes.splice(idx, 1);
        this.state.floatingNotes = this.state.floatingNotes.filter((n) => Number(n.id) !== id);
        this.state.floatingNotes.push({ ...noteData, id, x, y });
        this._saveFloatingNotes();
        this._saveNotesOrder();
    }

    _redockNote(noteId) {
        const id = Number(noteId);
        const idx = this.state.floatingNotes.findIndex((n) => Number(n.id) === id);
        if (idx === -1) return;
        const [floatData] = this.state.floatingNotes.splice(idx, 1);
        const { x, y, ...noteWithoutPos } = floatData; // eslint-disable-line no-unused-vars
        this.state.notes = this.state.notes.filter((n) => Number(n.id) !== id);
        this.state.notes.unshift({ ...noteWithoutPos, id });
        this._applyNotesSorting();
        this._saveFloatingNotes();
        this._saveNotesOrder();
    }

    _moveFloatingNote(noteId, x, y) {
        const id = Number(noteId);
        const idx = this.state.floatingNotes.findIndex((n) => Number(n.id) === id);
        if (idx === -1) return;
        this.state.floatingNotes[idx].x = x;
        this.state.floatingNotes[idx].y = y;
        this._saveFloatingNotes();
    }


    _getCurrentContext() {
        const controller = this.action.currentController;
        if (!controller) {
            return { actionKey: null, viewType: null, resModel: null, resId: null };
        }
        const actionKey = controller.action?.id ?? controller.action?.tag ?? null;
        const viewType = controller.props?.type ?? null;
        const resModel = controller.props?.resModel ?? null;
        const resId = controller.props?.resId ?? null;
        return { actionKey, viewType, resModel, resId };
    }

    _noteMatchesCurrentContext(note) {
        if (!note.pin_scope) return true;
        const ctx = this._getCurrentContext();
        if (note.pin_scope === "record") {
            return (
                !!ctx.resId &&
                note.pinned_res_model === ctx.resModel &&
                Number(note.pinned_res_id) === Number(ctx.resId)
            );
        }
        if (note.pin_scope === "view") {
            return (
                String(note.pinned_action_key) === String(ctx.actionKey) &&
                (note.pinned_view_type || "") === (ctx.viewType || "")
            );
        }
        return true;
    }

    async _togglePinContext(noteId) {
        const id = Number(noteId);
        const note =
            this.state.notes.find((n) => Number(n.id) === id) ||
            this.state.floatingNotes.find((n) => Number(n.id) === id);
        if (!note) return;

        let vals;
        if (note.pin_scope) {
            vals = {
                pin_scope: false,
                pinned_action_key: false,
                pinned_view_type: false,
                pinned_res_model: false,
                pinned_res_id: false,
            };
        } else {
            const ctx = this._getCurrentContext();
            if (ctx.resModel && ctx.resId) {
                vals = {
                    pin_scope: "record",
                    pinned_res_model: ctx.resModel,
                    pinned_res_id: ctx.resId,
                    pinned_action_key: false,
                    pinned_view_type: false,
                };
            } else if (ctx.actionKey) {
                vals = {
                    pin_scope: "view",
                    pinned_action_key: String(ctx.actionKey),
                    pinned_view_type: ctx.viewType || "",
                    pinned_res_model: false,
                    pinned_res_id: false,
                };
            } else {
                this.notificationService.add(_t("This screen can't be pinned to."), { type: "warning" });
                return;
            }
        }

        await this.orm.call("sticky.note", "edit_note", [{ id, ...vals }]);
        Object.assign(note, vals);
        this._applyNotesSorting();
    }

    get visibleFloatingNotes() {
        void this.state.currentViewKey;
        return this.state.floatingNotes.filter((n) => this._noteMatchesCurrentContext(n));
    }


    _applyNotesSorting(notesList) {
        const list = notesList || this.state.notes;
        try {
            const orderKey = `sticky_notes_order_${user.userId}`;
            const savedOrder = JSON.parse(localStorage.getItem(orderKey) || "[]");
            if (Array.isArray(savedOrder) && savedOrder.length > 0) {
                const orderMap = new Map();
                savedOrder.forEach((id, index) => orderMap.set(Number(id), index));
                list.sort((a, b) => {
                    const idA = Number(a.id);
                    const idB = Number(b.id);
                    if (a.is_pinned && !b.is_pinned) return -1;
                    if (!a.is_pinned && b.is_pinned) return 1;
                    const indexA = orderMap.has(idA) ? orderMap.get(idA) : 99999;
                    const indexB = orderMap.has(idB) ? orderMap.get(idB) : 99999;
                    return indexA - indexB;
                });
                return list;
            }
        } catch (e) {
        }
        list.sort((a, b) => {
            const idA = Number(a.id);
            const idB = Number(b.id);
            if (a.is_pinned && !b.is_pinned) return -1;
            if (!a.is_pinned && b.is_pinned) return 1;
            return idB - idA;
        });
        return list;
    }

    _saveNotesOrder() {
        try {
            const orderKey = `sticky_notes_order_${user.userId}`;
            localStorage.setItem(orderKey, JSON.stringify(this.state.notes.map((n) => Number(n.id))));
        } catch (e) {}
    }

    _saveFloatingNotes() {
        try {
            const key = `sticky_notes_floating_${user.userId}`;
            const toSave = this.state.floatingNotes.map(({ id, x, y }) => ({
                id: Number(id), x, y,
            }));
            localStorage.setItem(key, JSON.stringify(toSave));
        } catch (e) {}
    }

    _loadFloatingNotes() {
        try {
            const key = `sticky_notes_floating_${user.userId}`;
            const raw = JSON.parse(localStorage.getItem(key) || "[]");
            if (Array.isArray(raw)) {
                return raw
                    .map((item) => ({ ...item, id: Number(item.id) }))
                    .filter((item) => !isNaN(item.id));
            }
            return [];
        } catch (e) {
            return [];
        }
    }

    _syncFloatingNotesFromStorage() {
        const saved = this._loadFloatingNotes();
        const savedIds = new Set(saved.map((f) => Number(f.id)));
        const savedById = new Map(saved.map((f) => [Number(f.id), f]));

        for (const note of this.state.floatingNotes) {
            const s = savedById.get(Number(note.id));
            if (s) {
                note.x = s.x;
                note.y = s.y;
            }
        }

        const redockedIds = this.state.floatingNotes
            .filter((n) => !savedIds.has(Number(n.id)))
            .map((n) => Number(n.id));
        if (redockedIds.length) {
            for (const id of redockedIds) {
                const idx = this.state.floatingNotes.findIndex((f) => Number(f.id) === id);
                if (idx === -1) continue;
                const [floatData] = this.state.floatingNotes.splice(idx, 1);
                const { x, y, ...noteWithoutPos } = floatData; // eslint-disable-line no-unused-vars
                if (!this.state.notes.some((p) => Number(p.id) === id)) {
                    this.state.notes.unshift({ ...noteWithoutPos, id });
                }
            }
            this._applyNotesSorting();
        }

        for (const s of saved) {
            const id = Number(s.id);
            if (this.state.floatingNotes.some((f) => Number(f.id) === id)) continue;
            const panelIdx = this.state.notes.findIndex((n) => Number(n.id) === id);
            if (panelIdx === -1) continue;
            const [noteData] = this.state.notes.splice(panelIdx, 1);
            this.state.floatingNotes.push({
                ...noteData, id, x: s.x, y: s.y,
            });
        }
    }


    get filteredNotes() {
        void this.state.currentViewKey;
        const contextNotes = this.state.notes.filter((n) => this._noteMatchesCurrentContext(n));

        const query = (this.state.searchQuery || "").trim().toLowerCase();
        if (!query) return contextNotes;
        return contextNotes.filter((note) => {
            const titleMatch = note.title && note.title.toLowerCase().includes(query);
            const descMatch = note.description && note.description.toLowerCase().includes(query);
            let checklistMatch = false;
            if (note.checklist) {
                try {
                    const items = JSON.parse(note.checklist);
                    checklistMatch =
                        Array.isArray(items) &&
                        items.some(
                            (item) => item.text && item.text.toLowerCase().includes(query)
                        );
                } catch (e) {
                    checklistMatch = note.checklist.toLowerCase().includes(query);
                }
            }
            return Boolean(titleMatch || descMatch || checklistMatch);
        });
    }

    _toggleSearch() {
        this.state.showSearch = !this.state.showSearch;
        if (!this.state.showSearch) {
            this.state.searchQuery = "";
        } else {
            setTimeout(() => {
                if (this.searchInputRef()) this.searchInputRef().focus();
            }, 50);
        }
    }

    _onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
    }

    _clearSearch() {
        this.state.searchQuery = "";
        if (this.searchInputRef()) this.searchInputRef().focus();
    }

    async _close_note() {
        this.env.bus.trigger("close_sticky_notes");
    }

    onKeyDown(ev) {
        if (ev.key === "Escape" && !this.state.isEdit) {
            if (!this.props.isPanelOpen) return;
            if (this.state.showSearch) {
                this.state.showSearch = false;
                this.state.searchQuery = "";
                return;
            }
            this._close_note();
        }
    }
}

StickyNotes.template = "cyllo_web.StickyNotes";
StickyNotes.components = { Portal, StickyNoteAdd, StickyNoteCreate, StickyNoteItem, StickyNoteUpdate };
