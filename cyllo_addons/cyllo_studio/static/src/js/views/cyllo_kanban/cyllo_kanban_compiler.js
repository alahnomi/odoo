/** @odoo-module **/
/**
 * CylloKanbanCompiler
 *
 * Extends Odoo's KanbanCompiler to provide custom compilation logic
 * for Cyllo Studio Kanban views.
 *
 * Key Features:
 * - Adds click handlers for ribbon, field, and span elements.
 * - Handles conditional visibility using "invisible" attribute and session flags.
 * - Preserves original attributes like 'cy-xpath', 'name', and 'field-tag'.
 * - Enhances field, node, Kanban card, and generic node compilation.
 */
import {
    append,
    combineAttributes,
    createElement,
    extractAttributes,
    getTag,
} from "@web/core/utils/xml";
import {
    toStringExpression
} from "@web/views/utils";
import {
    toInterpolatedStringExpression,
    getModifier,
    isComponentNode,
    isTextNode,
} from "@web/views/view_compiler";
import { CardCompiler } from "@web/views/card/card_compiler";
import {
    patch
} from "@web/core/utils/patch";
import {
    isRibbonPreviewHidden,
    RIBBON_HIDDEN_CLASS,
} from "@cyllo_studio/js/view_editor/ribbons/ribbon_preview";


/**
 * Tell whether an arch node is a kanban ribbon (native widget or legacy div).
 *
 * @param {Element} node - Arch node.
 * @returns {boolean}
 */
function isKanbanRibbonNode(node) {
    if (!node || node.nodeType !== 1) {
        return false;
    }
    if (node.tagName?.toLowerCase() === "widget" && node.getAttribute("name") === "web_ribbon") {
        return true;
    }
    return Boolean(node.classList?.contains("ribbon"));
}

/**
 * Tell whether a ribbon was switched off by the Ribbons panel's master toggle.
 *
 * It stays in the arch so the toggle can restore it untouched, but it must not
 * be drawn - "Show Invisible Elements" turns `evalInvisible` off, so the
 * `invisible="1"` it also carries would otherwise be ignored here.
 *
 * @param {Element|null} node - Arch node.
 * @returns {boolean}
 */
function isKanbanRibbonOff(node) {
    return Boolean(node && node.nodeType === 1 && node.getAttribute("cy-ribbon-off"));
}

/**
 * Editor-only classes identifying a ribbon on the kanban canvas.
 *
 * Carried as classes rather than attributes because the compiled <widget>
 * becomes an Owl <Widget>, and only `className` reaches the rendered div.
 *
 * @param {Element} node - Arch node of the ribbon.
 * @returns {string}
 */
function kanbanRibbonCanvasClasses(node) {
    const classes = ["cy-ribbon"];
    const ribbonId = node.getAttribute("cy-ribbon-id");
    if (ribbonId) {
        classes.push(`cy-ribbon-id-${ribbonId}`);
    }
    // See the form compiler: the canvas draws one ribbon at a time and the
    // choice has to outlive the panel.
    if (isRibbonPreviewHidden(node)) {
        classes.push(RIBBON_HIDDEN_CLASS);
    }
    return classes.join(" ");
}

export class CylloKanbanCompiler extends CardCompiler {
    setup() {
        super.setup();
        this.isKanbanView = true;
    }

    /**
     * Compile a field element in the Kanban view.
     *
     * Adds custom attributes, click handlers, and handles visibility.
     *
     * @param {Element} el - The DOM element representing the field.
     * @param {Object} params - Additional compilation parameters.
     * @returns {Element} - The compiled field element.
     */
    compileField(el, params) {
        const compiled = super.compileField(el, params);
        if (!el.hasAttribute("widget")) {
            const path = el.getAttribute('cy-xpath')
            const name = el.getAttribute('name')
            compiled.setAttribute('cy-xpath', path)
            compiled.setAttribute('name', name)
            compiled.setAttribute('field-tag', true)
            compiled.setAttribute("t-on-click.self", `(el)=>__comp__.handleSelectField(el)`)
        }
        const invisible = getModifier(el, "invisible");
        const invisible_session = sessionStorage.getItem('invisible');

        if (invisible_session && invisible && invisible !== "False" && invisible !== "0") {
            let isVisibleExpr;
            if (invisible === "True" || invisible === "1" || invisible) {
                isVisibleExpr = "false";
            } else {
                isVisibleExpr = `!__comp__.evaluateBooleanExpr(${JSON.stringify(
                    invisible
                )}, __comp__.props.record.evalContextWithVirtualIds)`;
            }
            compiled.setAttribute('striped', `!${isVisibleExpr}`)
            compiled.setAttribute('invisible', `${invisible}`)
        }

        return compiled
    }

    /**
     * Compile a generic node in the Kanban view.
     *
     * Adds click handlers, manages visibility, and adjusts classes for striped styling.
     *
     * @param {Node} node - The DOM node to compile.
     * @param {Object} params - Compilation parameters.
     * @param {boolean} evalInvisible - Whether to evaluate "invisible" modifiers.
     * @returns {Node} - The compiled node.
     */
    compileNode(node, params = {}, evalInvisible = true) {
        if (isKanbanRibbonOff(node)) {
            return;
        }
        const invisible_session = sessionStorage.getItem('invisible');
        if (invisible_session) {
            evalInvisible = false;
        }
        let compiledNode = super.compileNode(node, params, evalInvisible);
        if (!compiledNode) {
            return compiledNode;
        }
        // Ribbons: show every one of them, identified by their stable id.
        //
        // This used to hide all but one, driven by sessionStorage
        // 'SelectedRibbonXPath' holding a positional cy-xpath. That meant a
        // kanban with several ribbons only ever showed the last selected one,
        // and the key drifted as soon as a sibling node was added or removed.
        // Ghosting (applied by the generic branch below) replaces it.
        if (node.nodeType === 1 && isKanbanRibbonNode(node)) {
            // applyInvisible() in core's ViewCompiler may already have added a
            // t-if from the node's own modifier; drop it so a conditioned
            // ribbon is still drawn instead of disappearing from the editor.
            // See the form compiler: it is drawn like a live ribbon, not dimmed.
            compiledNode.removeAttribute("t-if");
            const classes = kanbanRibbonCanvasClasses(node);
            if (isComponentNode(compiledNode)) {
                compiledNode.setAttribute("className", `'${classes}'`);
            } else {
                // t-att-class, not class: Owl merges the two, while writing
                // `class` would drop whatever the arch node already carried
                // (a legacy <div class="ribbon ribbon-top-right">, say).
                compiledNode.setAttribute("t-att-class", `'${classes}'`);
            }
        }
        if (node.nodeType === 1) {
            const invisible = getModifier(node, "invisible");

            if (invisible && invisible !== "False" && invisible !== "0") {
                let isVisibleExpr;
                if (invisible === "True" || invisible === "1") {
                    isVisibleExpr = "false";
                } else {
                    isVisibleExpr = `!__comp__.evaluateBooleanExpr(${JSON.stringify(
                        invisible
                    )}, __comp__.props.record.evalContextWithVirtualIds)`;
                }

                if (isComponentNode(compiledNode)) {
                    compiledNode.setAttribute('striped', `!${isVisibleExpr}`)
                } else {
                    const currentClass = compiledNode.getAttribute("t-att-class") || "";
                    const stripedClass = `(!${isVisibleExpr}) ? 'cy-studio-striped' : ''`;

                    if (currentClass) {
                        compiledNode.setAttribute("t-att-class", `${currentClass} + ' ' + (${stripedClass})`);
                    } else {
                        compiledNode.setAttribute("t-att-class", stripedClass);
                    }
                }
            }
        }
        const validAttributes = ["t-out", "t-esc"];
        if (compiledNode?.attributes) {
            const AttrArray = Array.from(compiledNode.attributes);
            const hasValidAttribute = validAttributes.some(attr =>
                AttrArray.some(nodeAttr => nodeAttr.name === attr)
            );
            if (node.tagName.toLowerCase() === 'span' && !compiledNode.children.length > 0) {
                compiledNode.setAttribute("t-on-click", `(el)=>__comp__.handleSelectSpan(el)`);
            }
            if (hasValidAttribute) {
                AttrArray.forEach(nodeAttr => {
                    if (validAttributes.includes(nodeAttr.name)) {
                        const match = nodeAttr.value.match(/record\.([^.]+)\.value/);
                        if (match) {
                            const extractedValue = match[1];
                            compiledNode.setAttribute('name', extractedValue);
                        }
                    }
                });
                if (compiledNode.tagName.toLowerCase() === 't') {
                    const span = document.createElement('span');
                    Array.from(compiledNode.attributes).forEach(attr => {
                        span.setAttribute(attr.name, attr.value);
                    });
                    while (compiledNode.firstChild) {
                        span.appendChild(compiledNode.firstChild);
                    }
                    compiledNode = span;
                }
                compiledNode.setAttribute("t-on-click", `(el)=>__comp__.handleSelectField(el)`);
                if (node?.tagName?.toLowerCase() === "a") {
                    const fragment = document.createDocumentFragment();
                    while (compiledNode.firstChild) {
                        fragment.appendChild(compiledNode.firstChild);
                    }
                    // replace with the first child (span in your case)
                    compiledNode = fragment.firstChild;
                }
            }
            if (node.nodeType === 1 && node.tagName.toLowerCase() === "img") {
                const srcAttr = node.getAttribute("t-att-src");
                let fieldName = null
                if (srcAttr && srcAttr.includes("kanban_image")) {
                    // Extract the second argument inside kanban_image('model', 'field', ...)
                    const match = srcAttr.match(/kanban_image\([^,]+,\s*'([^']+)'/);
                    if (match) {
                        fieldName = match[1];
                    }
                }
                // fallback (if no t-att-src, try src query param)
                if (!fieldName) {
                    const src = node.getAttribute("src") || "";
                    const paramMatch = src.match(/field=([^&]+)/);
                    if (paramMatch) {
                        fieldName = paramMatch[1];
                    }
                }
                if (fieldName) {
                    compiledNode.setAttribute("name", fieldName);
                    compiledNode.setAttribute("field-tag", true);
                    compiledNode.setAttribute(
                        "t-on-click",
                        `(ev)=>__comp__.handleSelectField(ev)`
                    );
                    compiledNode.style =
                        (compiledNode.getAttribute("style") || "") + "cursor:pointer;";
                }
            }

        }
        return compiledNode;
    }
    /**
     * Compile a Kanban card element.
     *
     * Adds striped visibility handling for cards based on the invisible modifier.
     *
     * @param {Element} el - The DOM element representing the Kanban card.
     * @param {Object} params - Compilation parameters.
     * @returns {Element} - The compiled Kanban card element.
     */
    compileKanbanCard(el, params) {
        const compiled = super.compileKanbanCard ? super.compileKanbanCard(el, params) : el;

        const invisible_session = sessionStorage.getItem('invisible');
        if (invisible_session) {
            const invisible = getModifier(el, "invisible");

            if (invisible && invisible !== "False" && invisible !== "0") {
                let isVisibleExpr;
                if (invisible === "True" || invisible === "1") {
                    isVisibleExpr = "false";
                } else {
                    isVisibleExpr = `!__comp__.evaluateBooleanExpr(${JSON.stringify(
                        invisible
                    )}, __comp__.props.record.evalContextWithVirtualIds)`;
                }

                compiled.setAttribute('invisibleStriped', `!${isVisibleExpr}`)
                compiled.setAttribute('isVisible', true);
            }
        }

        return compiled;
    }

    /**
     * Compile a generic node element in the Kanban view.
     *
     * Handles striped visibility and applies proper CSS classes.
     *
     * @param {Element} el - The DOM element to compile.
     * @param {Object} params - Compilation parameters.
     * @returns {Element} - The compiled element.
     */
    compileGenericNode(el, params) {
        const compiled = super.compileGenericNode(el, params);

        const invisible_session = sessionStorage.getItem('invisible');
        if (invisible_session && el.nodeType === 1) {
            const invisible = getModifier(el, "invisible");

            if (invisible && invisible !== "False" && invisible !== "0") {
                let isVisibleExpr;
                if (invisible === "True" || invisible === "1") {
                    isVisibleExpr = "false";
                } else {
                    isVisibleExpr = `!__comp__.evaluateBooleanExpr(${JSON.stringify(
                        invisible
                    )}, __comp__.props.record.evalContextWithVirtualIds)`;
                }

                if (el.hasAttribute("striped")) {
                    compiled.classList.add('cy-studio-striped')
                }

                const currentClass = compiled.getAttribute("t-att-class") || "";
                const stripedClass = `(!${isVisibleExpr}) ? 'cy-studio-striped' : ''`;

                if (currentClass) {
                    compiled.setAttribute("t-att-class", `${currentClass} + ' ' + (${stripedClass})`);
                } else {
                    compiled.setAttribute("t-att-class", stripedClass);
                }
            }
        }

        return compiled;
    }
}

CylloKanbanCompiler.OWL_DIRECTIVE_WHITELIST = [
    ...CardCompiler.OWL_DIRECTIVE_WHITELIST,
];
