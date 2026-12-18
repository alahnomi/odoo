/** @odoo-module **/

/**
 * CylloKanbanRecord
 *
 * Extends Odoo's KanbanRecord component to provide advanced functionality
 * for Cyllo Studio's Kanban view editor.
 *
 * Features:
 * 1. Dynamic Scaling: Responds to 'KanbanScale' events to scale Kanban cards
 *    according to user-selected percentages (50%, 100%, 150%, etc.) and
 *    automatically fits cards to the screen width.
 *
 * 2. Drag-and-Drop Editing:
 *    - Supports rearranging Kanban elements and cards via drag-and-drop.
 *    - Integrates with Trash for removing elements.
 *    - Enforces restrictions on fields with 't-if', 't-elif', 't-else', or
 *      'data-restrict' attributes.
 *    - Supports Undo/Redo functionality using sessionStorage.
 *
 * 3. Ribbon Management:
 *    - Ribbons are listed and edited in the Studio RibbonsPanel; this component
 *      only renders them. Selection is handled by a delegated listener there.
 *
 * 4. Field & Span Interaction:
 *    - Captures clicks on fields or spans within Kanban cards.
 *    - Triggers detailed events with properties such as name, path, styling,
 *      invisibility, and restrictions.
 *    - Provides formatted display of field values using Odoo utilities.
 *
 * 5. Color Management:
 *    - Determines card classes based on colors or a cardColorField.
 *    - Includes a mapping function to assign consistent colors for string or
 *      numeric values.
 *
 * 6. Integration with Odoo Services:
 *    - Uses rpc, action, dialog, and notification services.
 *    - Communicates with bus events for property updates, field selection,
 *      and scaling.
 *
 * 7. Components & Compiler:
 *    - Uses CylloKanbanCompiler for compiling custom Kanban cards.
 *    - Supports CylloField component for rendering custom fields inside cards.
 *
 * This component is primarily designed for use in Cyllo Studio, where
 * developers and users can visually edit Kanban views, manipulate fields,
 * ribbons, and spans, and preview dynamic behaviors in real-time.
 */
import { KanbanRecord } from "@web/views/kanban/kanban_record";
import { proxy, onMounted, signal, useProps } from "@odoo/owl";
import { CylloKanbanCompiler } from "./cyllo_kanban_compiler";
import { useService } from "@web/core/utils/hooks";
import { getFormattedValue } from "@web/views/utils";
import { ColorList } from "@web/core/colorlist/colorlist";
import { CylloField } from "@cyllo_studio/js/view_editor/fields/field";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";


export const scaleMapping = {
    '50%': 0.5,
    '100%': 1,
    '150%': 1.5,
    '200%': 2,
    '250%': 2.5,
    '300%': 3,
};

const { COLORS } = ColorList;

/**
 * Returns the class name of a record according to its color.
 */
function getColorClass(value) {
    return `oe_kanban_color_${getColorIndex(value)}`;
}

/**
 * Returns the index of a color determined by a given record.
 */
function getColorIndex(value) {
    if (typeof value === "number") {
        return Math.round(value) % COLORS.length;
    } else if (typeof value === "string") {
        const charCodeSum = [...value].reduce((acc, _, i) => acc + value.charCodeAt(i), 0);
        return charCodeSum % COLORS.length;
    } else {
        return 0;
    }
}

export class CylloKanbanRecord extends KanbanRecord {
    props = useProps();
    setup() {
        super.setup();
        this.rpc = rpc;
        this.action = useService("action");
        this.dialogService = useService('dialog');
        this.notification = useService("effect")
        this.trashRef = signal.ref()
        this.state = proxy({
            ...this.state,
            scale: 1,
        })
        this.env.bus.addEventListener('KanbanScale', ({ detail }) => {
            this.state.scale = scaleMapping[detail.scale] || (() => {
                //@Fixme:- Fit screen not correctly fit all kanban view correctly
                //@Todo: debug the scale calculation formula
                const kanbanRenderer = document.querySelector('.o_kanban_renderer');
                const kanbanRendererComputedStyle = window.getComputedStyle(kanbanRenderer);
                if (!this.rootRef()) {
                    return 1
                }
                let width = this.rootRef().offsetWidth
                const kanbanRecordComputedStyle = window.getComputedStyle(this.rootRef());
                let marginLeft = parseFloat(kanbanRecordComputedStyle.marginLeft);
                let marginRight = parseFloat(kanbanRecordComputedStyle.marginRight);
                width = marginLeft + width + marginRight
                return parseFloat(kanbanRendererComputedStyle.width) / width;

            })();
        })
        onMounted(() => {
            const self = this;
            this.rootRef().addEventListener("mousemove", (el) => {
                this.rootRef().querySelectorAll(".cy-studio-kanban-border")
                    .forEach(e => e.classList.remove("cy-studio-kanban-border"));
                el.target.closest('[cy-xpath]')?.classList.add('cy-studio-kanban-border');
            });

            const trashEl = this.trashRef();
            const divElements = Array.from(this.rootRef().querySelectorAll('[data-drag="1"]'));

            divElements.forEach(div => {
                div.addEventListener('click', (event) => {
                    if (event.target === div) {
                        document.querySelectorAll('.border-class')
                            .forEach(e => e.classList.remove('border-class'));
                        div.classList.add('border-class');
                        this.env.bus.trigger("KANBAN_DIV", {
                            view_id: this.env.config.viewId,
                            type: "KanbanDivProperties",
                            view_type: this.env.config.viewType,
                            model: this.action.currentController.props.resModel,
                            path: div.getAttribute('cy-xpath'),
                            div,
                        });
                    }
                });
            });
            const showTrash = () => {
                if (!trashEl) return;
                trashEl.style.setProperty('opacity', '1', 'important');
            };

            const hideTrash = () => {
                if (!trashEl) return;
                trashEl.style.setProperty('opacity', '0', 'important');
                trashEl.style.backgroundImage = '';
            };

            const glowTrash = () => {
                if (!trashEl) return;
                trashEl.style.setProperty('opacity', '100', 'important');
                trashEl.style.backgroundImage = 'radial-gradient(white, #fde0e0, #feaaaa)';
            };

            const unglowTrash = () => {
                if (!trashEl) return;
                trashEl.style.setProperty('opacity', '75', 'important');
                trashEl.style.backgroundImage = '';
            };
            const doRemove = async (el, withFieldCheck = true) => {
                el.classList.add('d-none');
                const path = el.getAttribute('cy-xpath');
                const fieldName = el.getAttribute('name');
                const regex = /field(\[\d+\])?$/;
                const isField = withFieldCheck && regex.test(path);

                let field = "";
                if (isField) {
                    const fieldNodes = self.props.archInfo.fieldNodes;
                    const nameExists = Object.keys(fieldNodes).filter(k => k.startsWith(fieldName));
                    const isPathIncluded = nameExists.some(n => fieldNodes[n].MainPath.includes('/kanban/field'));
                    field = isPathIncluded ? "" : fieldName;
                }
                try {
                    self.env.services.ui.block();
                    const response = await self.rpc("/cyllo_studio/kanban/remove", {
                        view_id: self.env.config.viewId,
                        view_type: self.env.config.viewType,
                        model: self.action.currentController.props.resModel,
                        path,
                        field_name: field,
                    });
                    if (response) {
                        let arr = JSON.parse(sessionStorage.getItem('UndoRedo')) || [];
                        arr.push(response.replace(/\s+/g, ' ').trim());
                        sessionStorage.setItem('UndoRedo', JSON.stringify(arr));
                        sessionStorage.setItem('ReDO', JSON.stringify([]));
                    }
                } catch (err) {
                    console.error("Remove RPC error:", err);
                } finally {
                    self.env.services.ui.unblock();
                }
                self.env.bus.trigger('resetProperties');
                self.action.doAction('studio_reload');
            };
            const doMove = async (el, target, newIndex) => {
                const path = el.getAttribute('cy-xpath') || el.querySelector('[cy-xpath]')?.getAttribute('cy-xpath');
                const targetChildren = Array.from(target.children);
                let siblingPath = null;
                for (let i = newIndex + 1; i < targetChildren.length; i++) {
                    const sp = targetChildren[i]?.getAttribute('cy-xpath') || targetChildren[i]?.querySelector?.('[cy-xpath]')?.getAttribute('cy-xpath');
                    if (sp && sp !== 'None') {
                        siblingPath = sp;
                        break;
                    }
                }
                const sibling_path = siblingPath || target.getAttribute('cy-xpath');
                const position = siblingPath ? 'before' : 'inside';

                if (!sibling_path || sibling_path === 'None' || !path) {
                    console.error("Invalid sibling_path or path:", sibling_path, path);
                    return;
                }

                try {
                    self.env.services.ui.block();
                    const response = await self.rpc("/cyllo_studio/kanban/move", {
                        view_type: self.env.config.viewType,
                        model: self.action.currentController.props.resModel,
                        view_id: self.env.config.viewId,
                        path,
                        position,
                        sibling_path,
                    });
                    if (response) {
                        let arr = JSON.parse(sessionStorage.getItem('UndoRedo')) || [];
                        arr.push(response.replace(/\s+/g, ' ').trim());
                        sessionStorage.setItem('UndoRedo', JSON.stringify(arr));
                        sessionStorage.setItem('ReDO', JSON.stringify([]));
                    }
                } catch (err) {
                    console.error("Move RPC error:", err);
                } finally {
                    self.env.services.ui.unblock();
                }
                self.env.bus.trigger('resetProperties');
                self.action.doAction('studio_reload');
            };
            divElements.forEach((el) => {
                const existing = Sortable.get(el);
                if (existing) {
                    existing.destroy();
                }
            });
            if (trashEl) {
                const existingTrash = Sortable.get(trashEl);
                if (existingTrash) existingTrash.destroy();

                Sortable.create(trashEl, {
                    group: {
                        name: 'trash',
                        pull: false,
                        put: ['kanban-fields', 'kanban-components'],
                    },
                    animation: 0,
                    onAdd: async function (evt) {
                        hideTrash();
                        const isFromSidebar = evt.from?.options?.group?.name === 'kanban-components' || !evt.item.getAttribute('cy-xpath');
                        if (isFromSidebar) {
                            evt.item.remove();
                            return;
                        }

                        const CONTAINER_TAGS = ['DIV', 'FOOTER', 'HEADER', 'MAIN', 'SECTION', 'ASIDE'];
                        const isContainerDrag = CONTAINER_TAGS.includes(evt.item.tagName.toUpperCase())
                            && !evt.item.getAttribute('data-drag');
                        await doRemove(evt.item, !isContainerDrag);
                        evt.item.style.visibility = 'visible';
                    },
                });
            }

            divElements.forEach((container) => {
                Sortable.create(container, {
                    group: {
                        name: 'kanban-fields',
                        pull: true,
                        put: function (to, from, dragEl) {
                            // Always accept drops from the sidebar component panel
                            if (from.options?.group?.name === 'kanban-components') {
                                return true;
                            }
                            // Reject restricted elements
                            if ((dragEl.tagName === 'BUTTON' || dragEl.closest?.('button'))
                                && dragEl.getAttribute('data-restrict')) return false;
                            return !dragEl.getAttribute('data-restrict');
                        },
                    },
                    animation: 150,
                    ghostClass: 'sortable-ghost',

                    onStart: function (evt) {
                        if (evt.item.getAttribute('data-restrict')) {
                            self.triggerWarning("Elements with 't-if', 't-elif', or 't-else' attributes cannot be moved.");
                            return;
                        }
                        showTrash();
                        divElements.forEach(el => el.classList.add('cy-studio-kanban-container'));
                    },

                    onMove: function (evt) {
                        if (evt.to === trashEl) {
                            glowTrash();
                        } else {
                            unglowTrash();
                        }
                        return !evt.dragged.contains(evt.related);
                    },

                    onEnd: function (evt) {
                        hideTrash();
                        divElements.forEach(el => el.classList.remove('cy-studio-kanban-container'));
                    },

                    onAdd: async function (evt) {
                        if (evt.to === trashEl) return;
                        const isFromSidebar = evt.from?.options?.group?.name === 'kanban-components' || !evt.item.getAttribute('cy-xpath');
                        if (isFromSidebar) {
                            self.env.bus.trigger('KANBAN_PALETTE_ADD', {
                                item: evt.item,
                                target: evt.to,
                                sibling: evt.item.nextElementSibling,
                            });
                            return;
                        }

                        await doMove(evt.item, evt.to, evt.newIndex);
                    },

                    onUpdate: async function (evt) {
                        await doMove(evt.item, evt.to, evt.newIndex);
                    },
                });
            });

            divElements.forEach((el, i) => {
                const s = Sortable.get(el);
            });
        })

    }

    /**
     * Displays a warning notification to the user.
     * @param {string} message - The message to display.
     */
    triggerWarning(message) {
        this.notification.add({
            title: _t("Validation Error"),
            message,
            type: "notification_panel",
            notificationType: "warning",
            time: 5000
        });
    }

    /**
     * In Studio a card is a LAYOUT BEING EDITED, never a record to open.
     *
     * Core 19 hangs t-custom-click="onGlobalClick" on the card root, and that
     * handler ends in openRecord()/doActionButton(). The per-element Studio
     * handlers the compiler installs (t-on-click -> handleSelectField /
     * handleSelectSpan) does not stop propagation, so every
     * click on a field bubbled to the root and navigated to the form view
     * instead of selecting the element -- the editor simply vanished.
     *
     * Suppressed here rather than by dropping the attribute from the template,
     * so the template stays a faithful copy of core's and the touch handlers,
     * selection tooltip and record menu keep working.
     */
    onGlobalClick() {
        return;
    }

    /**
     * Computes and returns the CSS classes to be applied to this Kanban card.
     * Includes color classes, draggable state, and global click settings.
     * @returns {string} Space-separated list of CSS class names.
     */
    getRecordClasses() {
        const { archInfo, canResequence, forceGlobalClick, record, progressBarState } = this.props;
        const classes = ["o_kanban_record d-flex", "o_kanban_record_headings"];

        // Match core KanbanRecord: preserve layout classes from
        // <t t-name="card" class="...">. Product kanban relies on `row g-0`
        // to keep <main> and <aside> side-by-side inside Studio.
        const cardClassName = (archInfo?.cardClassName || "").trim();
        if (cardClassName) {
            classes.push(...cardClassName.split(/\s+/).filter(Boolean));
        }

        if (canResequence) {
            classes.push("o_draggable");
        }
        if (forceGlobalClick || archInfo.openAction) {
            classes.push("oe_kanban_global_click");
        }
        if (progressBarState) {
            const { fieldName, colors } = progressBarState.progressAttributes;
            const value = record.data[fieldName];
            const color = colors[value];
            classes.push(`oe_kanban_card_${color}`);
        }
        if (archInfo.cardColorField) {
            const value = record.data[archInfo.cardColorField];
            classes.push(getColorClass(value));
        }
        return [...new Set(classes)].join(" ");
    }

    /**
    * Handles a click on a field within the Kanban card.
    * Triggers the 'KANBAN_FIELD_DETAILS' event with detailed field information.
    * @param {Event} el - The click event object.
    */
    handleSelectField(el) {
        const getRestrictAttribute = (el, level = 0) => {
            if (level > 5 || !el) {
                return false; // Stop the recursion if level exceeds 5 or no element is found
            }
            const isRestricted = el.getAttribute('data-restrict');
            if (isRestricted) {
                return !!isRestricted;
            }
            return getRestrictAttribute(el.parentElement, level + 1);
        }
        const name = el.target.getAttribute("name") || el.srcElement.parentElement.getAttribute('name')
        if (name) {
            // Only a real <field> placement (field-tag) carries a meaningful invisible
            // modifier. A t-out/t-esc reference (e.g. <span t-out="record.partner_id.value"/>)
            // renders regardless of the field declaration's invisible, so it is always visible.
            const isFieldTag = !!el.target.getAttribute("field-tag");
            this.env.bus.trigger('KANBAN_FIELD_DETAILS', {
                view_id: this.env.config.viewId,
                view_type: this.env.config.viewType,
                active_fields: this.props.list.activeFields,
                model: this.action.currentController.props.resModel,
                name: name,
                path: el.target.getAttribute("cy-xpath") || el.target.parentElement.getAttribute('cy-xpath'),
                invisible: isFieldTag ? (this.props.list.activeFields?.[name]?.invisible || null) : null,
                isRestricted: getRestrictAttribute(el.target),
                isFieldTag: isFieldTag,
                type: "KanbanFieldProperties",
                allfields: this.props.record.fields,
            });
        }
    }

    /**
     * Handles a click on a span (text) element inside the Kanban card.
     * Triggers the 'kanbanSpanDetails' event with formatting and content info.
     * @param {Event} el - The click event object.
     */
    handleSelectSpan(el) {
        const spanEl = el.target;
        this.env.bus.trigger('kanbanSpanDetails', {
            string: spanEl.textContent,
            bold: spanEl.classList.contains("fw-bold") || (!spanEl.classList.contains("fw-normal") && (window.getComputedStyle(spanEl)?.fontWeight === "bold" || parseInt(window.getComputedStyle(spanEl)?.fontWeight) >= 500)),
            italic: spanEl.classList.contains("fst-italic") || (!spanEl.classList.contains("fst-normal") && (window.getComputedStyle(spanEl)?.fontStyle === "italic" || window.getComputedStyle(spanEl)?.fontStyle === "oblique")),
            underline: spanEl.classList.contains("text-decoration-underline") || (!spanEl.classList.contains("text-decoration-none") && (window.getComputedStyle(spanEl)?.textDecorationLine?.includes("underline") || window.getComputedStyle(spanEl)?.textDecoration?.includes("underline"))),
            is_edit: true,
            element: spanEl,
            view_id: this.env.config.viewId,
            model: this.action.currentController.props.resModel,
            view_type: this.env.config.viewType,
            type: "text",
        });
    }

    /**
     * Returns a formatted value for a field using Odoo utilities.
     * @param {string} fieldId - The ID of the field node.
     * @returns {string} Formatted string value for the field.
     */
    getFormattedValue(fieldId) {
        const { archInfo, record } = this.props;
        const fieldNode = archInfo.fieldNodes[fieldId];
        // 19 hands the WHOLE field node to the formatter, not just its attrs
        // (kanban_record.js:216-220). The formatters then read fieldInfo.options
        // (formatChar.extractOptions -> options.password), so passing `attrs`
        // threw "Cannot read properties of undefined (reading 'password')".
        return getFormattedValue(record, fieldNode.name, fieldNode) || fieldNode.string;
    }

}

CylloKanbanRecord.components = {
    ...KanbanRecord.components,
    Field: CylloField
};
CylloKanbanRecord.Compiler = CylloKanbanCompiler;
CylloKanbanRecord.template = "cyllo_studio.KanbanRecord";
