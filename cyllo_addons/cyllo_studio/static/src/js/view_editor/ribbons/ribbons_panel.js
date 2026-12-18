/** @odoo-module **/

/**
 * RibbonsPanel
 *
 * Single properties panel owning every ribbon of a view, for form and kanban
 * alike. Replaces the drag-a-Ribbon-tile-onto-the-canvas flow and the
 * one-ribbon-at-a-time RibbonProperties / RibbonDialog pair.
 *
 * The whole list is always sent to ``/cyllo_studio/ribbons/sync``; the backend
 * addresses ribbons by their stable ``cy-ribbon-id`` and rewrites the set in a
 * single arch write, so add / edit / delete / reorder are all the same call and
 * none of them can drift onto the wrong node.
 */
import { Component, onMounted, onWillUnmount, onWillUpdateProps, signal, proxy, t, useProps } from "@odoo/owl";
import { ExpressionEditorDialog } from "@web/core/expression_editor_dialog/expression_editor_dialog";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";

import { handleUndoRedo } from "@cyllo_studio/js/utils/undo_redo_utils";
import { getSoloRibbonId, setSoloRibbonId } from "@cyllo_studio/js/view_editor/ribbons/ribbon_preview";

/** Colour swatches, mirroring the backend allow-list in controllers/ribbons.py. */
export const RIBBON_COLORS = {
    "text-bg-primary": _t("Primary"),
    "text-bg-secondary": _t("Secondary"),
    "text-bg-success": _t("Success"),
    "text-bg-info": _t("Info"),
    "text-bg-warning": _t("Warning"),
    "text-bg-danger": _t("Danger"),
    "text-bg-light": _t("Light"),
    "text-bg-dark": _t("Dark"),
};

const DEFAULT_COLOR = "text-bg-danger";
const AUTOSAVE_DELAY = 400;

export class RibbonsPanel extends Component {
    static template = "cyllo_studio.RibbonsPanel";
    static components = {};
    props = useProps({
        viewType: t.string(),
        viewId: t.any(),
        model: t.string(),
        activeFields: t.object().optional({}),
        allFields: t.object().optional({}),
    });

    setup() {
        this.addDialog = useOwnedDialogs();
        // The core notification service, NOT the "effect" one the rest of
        // cyllo_studio reaches for: the custom "notification_panel" effect those
        // call sites pass lives in cyllo_web/static/src/js/effect/effectRegistry.js,
        // which this tree no longer ships. Asking the effect service for a type
        // nothing registered throws KeyNotFoundError, which is how a refused
        // save turned into an "Oops!" crash dialog instead of its own message.
        this.notification = useService("notification");
        this.action = useService("action");
        this.rowsRef = signal.ref();

        this.state = proxy({
            ribbons: [],
            warnings: [],
            selectedId: null,
            /**
             * Id of the ribbon the user explicitly picked for the canvas, or
             * null to fall back to the first one. Editor-only, never saved.
             *
             * Every ribbon is top-right, so a view with more than one of them
             * piles them all in the same corner, unreadable. The canvas
             * therefore shows exactly one at a time and this is the choice of
             * which - see the `soloId` getter.
             */
            previewSoloId: null,
            open: true,
            loading: true,
        });

        // Serialised autosave: a save in flight parks the next one instead of
        // racing it, which is what let a second save land before the first and
        // silently lose an edit.
        this._autoSaving = false;
        this._autoSavePending = false;
        this._saveTimer = null;
        this._sortable = null;

        this._onCanvasSelect = ({ detail }) => this.selectRibbon(detail?.id, false);
        this.env.bus.addEventListener("RIBBON-SELECT", this._onCanvasSelect);
        this._canvasClickHandler = (ev) => this._onCanvasClick(ev);
        document.addEventListener("click", this._canvasClickHandler, { capture: true });

        onMounted(async () => {
            await this.loadRibbons();
            this.setupSortable();
        });
        onWillUpdateProps((next) => {
            if (next.viewId !== this.props.viewId || next.viewType !== this.props.viewType) {
                this.loadRibbons(next);
            }
        });
        onWillUnmount(() => {
            this.env.bus.removeEventListener("RIBBON-SELECT", this._onCanvasSelect);
            document.removeEventListener("click", this._canvasClickHandler, { capture: true });
            this._sortable?.destroy?.();
            // Flush, do not drop. The panel is re-created whenever the editor
            // reloads, so simply clearing the timer threw away whatever the
            // user had just typed - which is what "autosave is not working"
            // looked like from the outside.
            if (this._saveTimer) {
                clearTimeout(this._saveTimer);
                this._saveTimer = null;
                this.save();
            }
        });
    }

    // ------------------------------------------------------------------
    // Derived state
    // ------------------------------------------------------------------
    /** @returns {Array} ribbons this panel is allowed to change. */
    get editableRibbons() {
        return this.state.ribbons.filter((ribbon) => !ribbon.readonly);
    }

    /** @returns {Array} ribbons inherited from a non-Studio view. */
    get readonlyRibbons() {
        return this.state.ribbons.filter((ribbon) => ribbon.readonly);
    }

    /**
     * Ribbons the panel actually lists: editable and not switched off.
     *
     * A ribbon the master toggle switched off stays in `state.ribbons` (and in
     * the arch) so it can be restored exactly as it was; it is simply not shown
     * while the toggle is off.
     *
     * @returns {Array}
     */
    get activeRibbons() {
        return this.editableRibbons.filter((ribbon) => !ribbon.disabled);
    }

    /** @returns {boolean} whether this view has any ribbon switched on. */
    get enabled() {
        return this.activeRibbons.length > 0;
    }

    /** @returns {Object|undefined} the ribbon whose row is expanded. */
    get selected() {
        return this.state.ribbons.find((ribbon) => ribbon.id === this.state.selectedId);
    }

    /** @returns {Object} colour class -> human label. */
    get colors() {
        return RIBBON_COLORS;
    }

    /**
     * Human-readable summary of a ribbon's condition, for the row chip.
     *
     * @param {Object} ribbon
     * @returns {string}
     */
    conditionLabel(ribbon) {
        return ribbon.invisible ? ribbon.invisible : _t("Always visible");
    }

    /**
     * Tell whether a ribbon is flagged as potentially overlapping another.
     *
     * @param {Object} ribbon
     * @returns {boolean}
     */
    hasWarning(ribbon) {
        return this.state.warnings.includes(ribbon.id);
    }

    /**
     * Id of the one ribbon the canvas draws.
     *
     * Falls back to the first active ribbon so there is always exactly one on
     * screen, including right after a load when nothing has been picked yet.
     *
     * @returns {string|null}
     */
    get soloId() {
        const active = this.activeRibbons;
        const picked = this.state.previewSoloId || getSoloRibbonId();
        if (picked && active.some((ribbon) => ribbon.id === picked)) {
            return picked;
        }
        return active.length ? active[0].id || null : null;
    }

    /**
     * Tell whether this ribbon is the one currently drawn on the canvas.
     *
     * @param {Object} ribbon
     * @returns {boolean}
     */
    isSoloed(ribbon) {
        return Boolean(ribbon.id) && this.soloId === ribbon.id;
    }

    /**
     * Tell whether this ribbon is held back from the canvas because another one
     * is being shown (editor-only).
     *
     * @param {Object} ribbon
     * @returns {boolean}
     */
    isPreviewHidden(ribbon) {
        const solo = this.soloId;
        return Boolean(solo) && solo !== ribbon.id;
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    /**
     * Fetch the ribbons of the current view, including inherited read-only ones.
     *
     * @param {Object} [props] - props to read the view from, defaults to current.
     */
    async loadRibbons(props = this.props) {
        this.state.loading = true;
        try {
            const result = await rpc("/cyllo_studio/ribbons/list", {
                viewId: props.viewId,
                viewType: props.viewType,
                model: props.model,
            });
            this.state.ribbons = result.ribbons || [];
            this.state.warnings = result.warnings || [];
            if (!this.state.ribbons.some((r) => r.id === this.state.selectedId)) {
                this.state.selectedId = null;
            }
            if (!this.state.ribbons.some((r) => r.id === this.state.previewSoloId)) {
                this.state.previewSoloId = null;
            }
            // Keep the stored choice and the panel agreeing, so the ribbon on
            // the canvas does not change when the panel mounts or unmounts.
            setSoloRibbonId(this.soloId);
        } catch (error) {
            this._notifyError(error, _t("Could not load the ribbons of this view."));
        } finally {
            this.state.loading = false;
            this._syncCanvas();
        }
    }

    // ------------------------------------------------------------------
    // Saving
    // ------------------------------------------------------------------
    /**
     * Queue a debounced save of the whole ribbon list.
     *
     * @param {boolean} [reload=false] - reload the editor once saved. Needed for
     *   structural changes (add / delete / reorder) which the canvas cannot
     *   reflect by patching a node in place.
     */
    scheduleSave(reload = false) {
        this._reloadAfterSave = this._reloadAfterSave || reload;
        if (this._saveTimer) {
            clearTimeout(this._saveTimer);
        }
        this._saveTimer = setTimeout(() => {
            this._saveTimer = null;
            this.save();
        }, AUTOSAVE_DELAY);
    }

    /** Run a save now, parking it behind one already in flight. */
    save() {
        if (this._autoSaving) {
            this._autoSavePending = true;
            return;
        }
        this._autoSaving = true;
        this._doSave().finally(() => {
            this._autoSaving = false;
            if (this._autoSavePending) {
                this._autoSavePending = false;
                this.save();
            }
        });
    }

    /**
     * Send the complete editable list to the sync endpoint.
     *
     * @private
     */
    async _doSave() {
        const reload = this._reloadAfterSave;
        this._reloadAfterSave = false;
        const payload = this.editableRibbons.map((ribbon, order) => ({
            id: ribbon.id,
            string: ribbon.string,
            color: ribbon.color,
            invisible: ribbon.invisible || "",
            corner: "tr",
            order,
            // Sent for every ribbon, switched off included: the whole set is
            // rewritten on each sync, so omitting them would delete them.
            disabled: Boolean(ribbon.disabled),
        }));
        try {
            const result = await rpc("/cyllo_studio/ribbons/sync", {
                viewId: this.props.viewId,
                viewType: this.props.viewType,
                model: this.props.model,
                ribbons: payload,
                active_fields: this.props.activeFields || {},
            });
            if (result?.arch) {
                handleUndoRedo(result.arch);
            }
            const readonly = this.readonlyRibbons;
            this.state.ribbons = [...readonly, ...(result.ribbons || [])];
            this.state.warnings = result.warnings || [];
            if (reload) {
                this.action.doAction("studio_reload");
            } else {
                this._syncCanvas();
            }
        } catch (error) {
            this._notifyError(error, _t("Could not save the ribbons."));
            // The arch is the source of truth; pull it back so the panel never
            // shows something that was refused.
            await this.loadRibbons();
        }
    }

    /**
     * Surface a backend failure without swallowing it.
     *
     * @private
     * @param {Error} error
     * @param {string} title
     */
    _notifyError(error, title) {
        const detail = error?.data?.message || error?.message || "";
        this.notification.add(detail ? `${title}\n\n${detail}` : title, {
            title: _t("Ribbons"),
            type: "danger",
            sticky: false,
        });
    }

    // ------------------------------------------------------------------
    // Canvas wiring
    // ------------------------------------------------------------------
    /**
     * Reflect selection and preview state onto the ribbons drawn on the canvas.
     *
     * Editor-only classes, never written to the arch.
     *
     * @private
     */
    _syncCanvas() {
        for (const node of document.querySelectorAll(".cy-ribbon")) {
            const id = this._canvasRibbonId(node);
            if (!id) {
                continue;
            }
            node.classList.toggle("cy-ribbon-selected", id === this.state.selectedId);
            // Exactly one ribbon on the canvas: the rest keep their slot but
            // step out of sight, so nothing shifts when the choice changes.
            const solo = this.soloId;
            node.classList.toggle("cy-ribbon-hidden-preview", Boolean(solo) && solo !== id);
        }
    }

    /**
     * Read a ribbon id back off a canvas node.
     *
     * The id travels as a `cy-ribbon-id-<id>` class because the compiled
     * <widget> is an Owl component and only `className` reaches its div.
     *
     * @private
     * @param {Element} node
     * @returns {string|null}
     */
    _canvasRibbonId(node) {
        const match = [...node.classList].find((cls) => cls.startsWith("cy-ribbon-id-"));
        return match ? match.slice("cy-ribbon-id-".length) : null;
    }

    /**
     * Select the matching row when a ribbon is clicked on the canvas.
     *
     * Delegated rather than compiled: `t-on-click` on an Owl component element
     * is not a DOM binding, so the compilers only tag ribbons with classes.
     *
     * @private
     * @param {MouseEvent} ev
     */
    _onCanvasClick(ev) {
        const node = ev.target?.closest?.(".cy-ribbon");
        if (!node) {
            return;
        }
        const id = this._canvasRibbonId(node);
        if (id && this.state.ribbons.some((ribbon) => ribbon.id === id)) {
            ev.stopPropagation();
            ev.preventDefault();
            this.selectRibbon(id, false);
        }
    }

    /**
     * Select a ribbon row.
     *
     * @param {string} ribbonId
     * @param {boolean} [scroll=true] - scroll the row into view (canvas clicks).
     */
    selectRibbon(ribbonId, scroll = true) {
        if (!ribbonId) {
            return;
        }
        this.state.selectedId = this.state.selectedId === ribbonId ? null : ribbonId;
        if (this.state.selectedId) {
            // Show what is being edited: the live label/colour patching below
            // would otherwise be applied to a ribbon the user cannot see.
            this.state.previewSoloId = this.state.selectedId;
            setSoloRibbonId(this.state.selectedId);
        }
        this._syncCanvas();
        if (scroll === false && this.state.selectedId) {
            const row = this.rowsRef()?.querySelector(`[data-ribbon-row="${ribbonId}"]`);
            row?.scrollIntoView({ block: "nearest" });
        }
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------
    /**
     * Master toggle.
     *
     * OFF parks every ribbon instead of deleting it, ON brings the same ribbons
     * back with their labels, colours and conditions intact. Only a view that
     * has never had a ribbon gets a fresh one on the way up.
     *
     * Deleting on OFF is what made a round trip through the toggle silently
     * replace the user's ribbon with a blank "Ribbon".
     */
    toggleRibbons() {
        const editable = this.editableRibbons;
        if (this.enabled) {
            for (const ribbon of editable) {
                ribbon.disabled = true;
            }
            this.state.selectedId = null;
            this.state.previewSoloId = null;
            setSoloRibbonId(null);
        } else if (editable.length) {
            for (const ribbon of editable) {
                ribbon.disabled = false;
            }
        } else {
            this.state.ribbons = [...this.state.ribbons, this._defaultRibbon()];
        }
        this.scheduleSave(true);
    }

    /**
     * Build the ribbon created by the master toggle and "+ Add ribbon".
     *
     * @private
     * @returns {Object}
     */
    _defaultRibbon() {
        return {
            id: null,
            string: _t("Ribbon"),
            color: DEFAULT_COLOR,
            // Deliberately no condition: the first ribbon is always visible.
            invisible: "",
            corner: "tr",
            readonly: false,
            disabled: false,
        };
    }

    /** Append another ribbon to the list. */
    addRibbon() {
        const ribbon = this._defaultRibbon();
        // Every ribbon sits top-right, so anything after the first needs a
        // condition or the backend refuses the save. Seed a placeholder the user
        // is expected to edit, rather than failing on a button press.
        if (this.activeRibbons.length) {
            ribbon.string = _t("New ribbon");
            ribbon.invisible = "id != 0";
        }
        this.state.ribbons = [...this.state.ribbons, ribbon];
        this.scheduleSave(true);
    }

    /**
     * Copy a ribbon, keeping its look but giving it its own identity.
     *
     * @param {Object} ribbon
     */
    duplicateRibbon(ribbon) {
        const copy = {
            ...ribbon,
            id: null,
            string: _t("%s (copy)", ribbon.string),
            invisible: ribbon.invisible || "id != 0",
            disabled: false,
        };
        const index = this.state.ribbons.indexOf(ribbon);
        const next = [...this.state.ribbons];
        next.splice(index + 1, 0, copy);
        this.state.ribbons = next;
        this.scheduleSave(true);
    }

    /**
     * Remove a ribbon from the view.
     *
     * @param {Object} ribbon
     */
    deleteRibbon(ribbon) {
        this.state.ribbons = this.state.ribbons.filter((item) => item !== ribbon);
        if (this.state.selectedId === ribbon.id) {
            this.state.selectedId = null;
        }
        if (this.state.previewSoloId === ribbon.id || getSoloRibbonId() === ribbon.id) {
            // Otherwise the choice would outlive its ribbon and hide all the rest.
            this.state.previewSoloId = null;
            setSoloRibbonId(null);
        }
        this.scheduleSave(true);
    }

    /**
     * Put this ribbon on the canvas, taking the other ones off it.
     *
     * The eye is a picker, not an on/off switch: the canvas always draws one
     * ribbon, so there is no "show them all" state to go back to. Nothing here
     * reaches the arch - the ribbons that step aside are untouched.
     *
     * @param {Object} ribbon
     */
    togglePreview(ribbon) {
        if (!ribbon.id) {
            return;
        }
        this.state.previewSoloId = ribbon.id;
        setSoloRibbonId(ribbon.id);
        this._syncCanvas();
    }

    /**
     * Update a ribbon's label.
     *
     * @param {Object} ribbon
     * @param {Event} ev
     */
    onLabelChange(ribbon, ev) {
        ribbon.string = ev.target.value;
        this._patchCanvas(ribbon);
        this.scheduleSave();
    }

    /**
     * Pick a colour for a ribbon.
     *
     * @param {Object} ribbon
     * @param {string} color
     */
    onColorChange(ribbon, color) {
        ribbon.color = color;
        this._patchCanvas(ribbon);
        this.scheduleSave();
    }

    /**
     * Patch a ribbon already drawn on the canvas so typing feels live without
     * reloading the whole editor on every keystroke.
     *
     * @private
     * @param {Object} ribbon
     */
    _patchCanvas(ribbon) {
        const node = document.querySelector(`.cy-ribbon-id-${ribbon.id}`);
        if (!node) {
            return;
        }
        const span = node.querySelector("span") || node;
        span.textContent = ribbon.string;
        for (const cls of Object.keys(RIBBON_COLORS)) {
            span.classList.remove(cls);
        }
        span.classList.add(ribbon.color);
    }

    /**
     * Open the standard expression editor for a ribbon's condition.
     *
     * @param {Object} ribbon
     */
    editCondition(ribbon) {
        this.addDialog(ExpressionEditorDialog, {
            resModel: this.props.model,
            fields: this.props.allFields || {},
            expression: ribbon.invisible || "",
            onConfirm: (expression) => {
                ribbon.invisible = expression || "";
                this.scheduleSave(true);
            },
        });
    }

    /**
     * Tell whether clearing this ribbon's condition would be accepted.
     *
     * Ribbons are all top-right, so two of them with no condition would sit on
     * top of each other and the backend refuses the save. Catching it here
     * turns a rejected round trip into a disabled button with a reason.
     *
     * @param {Object} ribbon
     * @returns {boolean}
     */
    canClearCondition(ribbon) {
        return !this.activeRibbons.some(
            (other) => other !== ribbon && !other.invisible
        );
    }

    /** Clear a ribbon's condition so it is always visible. */
    clearCondition(ribbon) {
        if (!this.canClearCondition(ribbon)) {
            return;
        }
        ribbon.invisible = "";
        this.scheduleSave(true);
    }

    // ------------------------------------------------------------------
    // Reordering
    // ------------------------------------------------------------------
    /**
     * Attach SortableJS to the row list.
     *
     * Called from the template's t-ref mount so the handle only exists once the
     * rows are rendered.
     */
    setupSortable() {
        const el = this.rowsRef();
        if (!el || this._sortable) {
            return;
        }
        this._sortable = Sortable.create(el, {
            handle: ".cy-ribbon-drag",
            animation: 150,
            ghostClass: "cy-ribbon-row-ghost",
            onEnd: (ev) => this.onReorder(ev.oldIndex, ev.newIndex),
        });
    }

    /**
     * Apply a drag-reorder to the list and persist it.
     *
     * @param {number} from
     * @param {number} to
     */
    onReorder(from, to) {
        if (from === to || from === undefined || to === undefined) {
            return;
        }
        // Sortable's indices are over the rendered rows, which are the active
        // ribbons only; the parked ones keep their order at the end.
        const active = [...this.activeRibbons];
        const [moved] = active.splice(from, 1);
        active.splice(to, 0, moved);
        const parked = this.editableRibbons.filter((ribbon) => ribbon.disabled);
        this.state.ribbons = [...this.readonlyRibbons, ...active, ...parked];
        this.scheduleSave(true);
    }
}
