/** @odoo-module **/
/**
 * KanbanComponents
 *
 * This module defines a draggable component panel for Kanban card editing
 * in Cyllo Studio. It allows users to dynamically add, move, and interact
 * with various Kanban elements such as fields, buttons, text, divs, and ribbons.
 *
 * Key Features:
 * 1. Drag-and-Drop Functionality:
 *    - Integrates with sortablejs to support dragging components onto Kanban cards.
 *    - Supports cloning, positioning, and restricting certain draggable elements.
 *    - Handles edge cases such as editing in progress or restricted elements.
 *
 * 2. Dynamic Element Handling:
 *    - Detects element type (field, button, text, div, ribbon) and triggers
 *      the appropriate action or dialog.
 *    - Ribbon elements have dedicated handling for position and styling.
 *
 * 3. Dialog Integration:
 *    - Opens `KanbanFieldDialog` for field selection when adding a field element.
 *    - Supports component-specific dialogs for ribbon, text, or buttons.
 *
 * 4. Undo/Redo Support:
 *    - Uses session storage to track changes for undo/redo functionality.
 *
 * 5. Scaling and Positioning:
 *    - Adjusts component position based on Kanban card scale.
 *    - Dynamically calculates top and left offsets for the draggable panel.
 *
 * 6. Lifecycle and State Management:
 *    - Uses OWL lifecycle hooks (`onMounted`, `useEffect`) to initialize drag-and-drop.
 *    - Maintains component state (`toggle`, `top`, `left`) using `useState`.
 *
 * Dependencies:
 * - RPC, action, dialog, notification, and other OWL services.
 * - KanbanFieldDialog for field insertion.
 * - scaleMapping from CylloKanbanRecord for handling card scaling.
 *
 * Purpose:
 * Enhances the Kanban editing experience in Cyllo Studio by enabling
 * intuitive drag-and-drop of components onto Kanban cards,
 * including dynamic handling of various component types and integration
 * with server-side updates.
 */
import { Component, proxy, signal, useEffect, onMounted, useProps } from "@odoo/owl";
import {
    useService,
    useBus,
} from "@web/core/utils/hooks";
import {
    KanbanFieldDialog
} from "./kanban_field_dialog"
import {
    scaleMapping
} from "./cyllo_kanban_record"
import { rpc } from "@web/core/network/rpc";
export class KanbanComponents extends Component {
    props = useProps();
    static template = "cyllo_studio.KanbanComponents";
    setup() {
        this.rpc = rpc;
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("effect");
        this.componentRef = signal.ref()
        this.state = proxy({
            toggle: false,
            top: 0,
            left: 0,
        })

        useBus(this.env.bus, 'KANBAN_PALETTE_ADD', async (ev) => {
            const detail = ev.detail || ev;
            const { item: el, target, sibling } = detail;

            let Edit = sessionStorage.getItem('KanbanEdit');
            if (Edit) {
                el?.remove?.();
                return this.notification.add({
                    title: "Validation Error",
                    message: "Edit is in progress.",
                    description: "Please save or cancel the current process.",
                    type: "notification_panel",
                    notificationType: "warning",
                    animation: false,
                });
            }

            const siblingPath = sibling?.getAttribute('cy-xpath') || sibling?.querySelector?.('[cy-xpath]')?.getAttribute('cy-xpath');
            const targetPath = target?.getAttribute('cy-xpath');
            const path = siblingPath || targetPath;
            const position = siblingPath ? 'before' : 'inside';
            const matchingClass = Array.from(el.classList).find(cls => cls.startsWith('cy-studio-'));

            const x2many = this.props.x2many;
            this.env.bus.trigger('resetProperties');
            const properties = {
                elementInfo: {
                    path,
                    position,
                },
                viewDetails: {
                    model: this.action.currentController.props.resModel,
                    view_type: this.env.config.viewType,
                    view_id: this.env.config.viewId,
                },
            };
            let item;
            switch (matchingClass) {
                case 'cy-studio-button':
                    item = 'button';
                    break;
                case 'cy-studio-field':
                    item = 'field';
                    break;
                case 'cy-studio-text':
                    item = 'text';
                    break;
                case 'cy-studio-div':
                    item = 'div';
                    break;
            }
            if (item == 'field') {
                this.dialog.add(KanbanFieldDialog, {
                    ...properties,
                    fields: this.props.fields,
                    x2many: x2many,
                });
            } else if (item == 'button') {
                this.env.bus.trigger('KANBAN_COMPONENT', {
                    type: item,
                    properties,
                    newButton: true,
                });
            } else if (item == 'text') {
                this.env.bus.trigger('kanbanSpanDetails', {
                    type: item,
                    properties,
                    element: el,
                    is_edit: false,
                });
            }
            if (item === 'div') {
                this.env.services.ui.block();
                try {
                    const response = await this.rpc("/cyllo_studio/kanban/add/div", {
                        ...properties.elementInfo,
                        ...properties.viewDetails,
                    });
                    if (response) {
                        let storedArray = JSON.parse(sessionStorage.getItem('UndoRedo')) || [];
                        let cleanedStr = response.replace(/\s+/g, ' ').trim();
                        storedArray.push(cleanedStr);
                        sessionStorage.setItem('UndoRedo', JSON.stringify(storedArray));
                        sessionStorage.setItem('ReDO', JSON.stringify([]));
                    }
                } finally {
                    this.env.services.ui.unblock();
                }
                this.action.doAction('studio_reload');
            }
            sessionStorage.setItem('KanbanEdit', true);
        });

        onMounted(() => {
            const self = this
            const draggableComponent = this.componentRef()
            const kanbanRecord = document.getElementById("cyKanbanRecord")

            const scaleKey = sessionStorage.getItem('kanbanScale') || '100%'
            const scale = scaleMapping[scaleKey] || 1
            if (kanbanRecord) {
                this.state.top = kanbanRecord.offsetTop
                this.state.left = kanbanRecord.offsetLeft + scale * kanbanRecord.offsetWidth + 10;
            }

            if (draggableComponent) {
                $(draggableComponent).draggable({
                    handle: ".cy-studio-handle",
                    containment: typeof this.props.rendererRef === "function" ? this.props.rendererRef() : this.props.rendererRef?.el,
                    drag: function(event, ui) {}
                })
            }
            sessionStorage.removeItem('KanbanEdit');
        })
        useEffect(() => {
            if (this.state.toggle) {
                return;
            }
            const draggableComponent = this.componentRef();
            const component = draggableComponent?.querySelector('.cy-studio-kanban-component');

            if (component) {
                const getDropContainers = () => {
                    const rec = document.getElementById("cyKanbanRecord");
                    return Array.from(rec?.querySelectorAll('[data-drag="1"]') || []);
                };

                const sourceSortable = Sortable.create(component, {
                    group: {
                        name: 'kanban-components',
                        pull: 'clone',
                        put: false,
                    },
                    removeCloneOnHide: true,
                    sort: false,
                    animation: 150,
                    ghostClass: 'sortable-ghost-source',
                    onStart: (evt) => {
                        getDropContainers().forEach((element) => {
                            element.classList.add('cy-studio-kanban-container');
                        });

                        const clone = evt.item;
                        clone.__originalHTML = clone.innerHTML;
                        clone.__originalClassName = clone.className;
                        clone.__originalStyle = clone.getAttribute('style') || '';

                        let Edit = sessionStorage.getItem('KanbanEdit');
                        if (Edit){
                            clone.classList.add('d-none');
                            return this.notification.add({
                                title: "Validation Error",
                                message: "Edit is in progress.",
                                description: "Please save or cancel the current process.",
                                type: "notification_panel",
                                notificationType: "warning",
                                animation: false,
                            });
                        }

                        clone.classList.remove('cy-studio-icon', 'bg-secondary', 'rounded', 'px-2', 'py-1', 'border', 'border-white', 'text-white', 'cy-component-container', 'kanban-component-text');
                        clone.removeAttribute('data-tooltip');
                        if (clone.classList.contains('cy-studio-field') || clone.classList.contains('cy-studio-button') || clone.classList.contains('cy-studio-text') || clone.classList.contains('cy-studio-div')) {
                            clone.classList.add('border-class', 'd-flex', 'justify-content-around', 'align-items-center');
                        }
                    },
                    onEnd: (evt) => {
                        getDropContainers().forEach((element) => {
                            element.classList.remove('cy-studio-kanban-container');
                        });
                        if (evt.to === evt.from) {
                            const clone = evt.item;
                            if (clone.__originalHTML !== undefined) {
                                clone.innerHTML = clone.__originalHTML;
                                clone.className = clone.__originalClassName;
                                clone.setAttribute('style', clone.__originalStyle);
                            }
                        }
                    },
                });

                return () => {
                    try { sourceSortable.destroy(); } catch(e) {}
                };
            }
        },
            () => [this.state.toggle]
        )

    }

}