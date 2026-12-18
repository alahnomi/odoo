/** @odoo-module */

/**
 * CylloKanbanView
 *
 * This module defines a customized Kanban view for Cyllo Studio,
 * extending Odoo's default Kanban view functionality.
 *
 * Features:
 * 1. Custom Renderer:
 *    - Uses `CylloKanbanRenderer` to render Kanban cards with enhanced
 *      Cyllo Studio features such as ribbon integration, preview dialogs,
 *      and custom field handling.
 *
 * 2. Custom Controller:
 *    - Uses `CylloKanbanController` to manage RPC calls, bus events,
 *      and lifecycle handling for Kanban view interactions.
 *
 * 3. Registration:
 *    - Registers a new view type "n_kanban" for internal use.
 *    - Overrides the default "kanban" view to use CylloKanbanView,
 *      forcing the registry update to ensure the custom view is applied.
 *
 * Purpose:
 * Provides an interactive, fully customized Kanban editing experience
 * for Cyllo Studio users, maintaining full compatibility with Odoo's
 * Kanban infrastructure.
 */
import {registry} from "@web/core/registry";
import {CylloKanbanRenderer} from "./cyllo_kanban_renderer";
import {CylloKanbanController} from "./cyllo_kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { CylloKanbanCompiler } from "./cyllo_kanban_compiler";


export const CylloKanbanView = {
    ...kanbanView,
    Renderer: CylloKanbanRenderer,
    Controller: CylloKanbanController,
    // The compiler MUST be declared on the view. 19's KanbanRecord reads it from
    // its props -- `const { Compiler } = this.props; const ViewCompiler = Compiler
    // || KanbanCompiler` (kanban_record.js:191) -- and those props come from
    // kanbanView.Compiler (kanban_view.js:15,26). This module instead set it as a
    // static on the record class (CylloKanbanRecord.Compiler), which 17 honoured
    // and 19 ignores, so the spread above silently handed every card to CORE's
    // KanbanCompiler and the whole of CylloKanbanCompiler was dead code.
    //
    // Visible symptom: core compiles a widget-less <field> to a bare
    // `<span t-out="__comp__.getFormattedValue(...)"/>` with no name and no
    // attributes (kanban_compiler.js compileField), so those fields carried no
    // cy-xpath and no click handler and could not be selected in the editor --
    // while fields WITH a widget still worked, because core copies the arch
    // attributes onto those. Hence "the heading and the footer fields do nothing
    // but the amount total works".
    Compiler: CylloKanbanCompiler,
};

// force: n_kanban is also registered in the always-on bundle
// (js/native_view_types.js) so stored js_class="n_kanban" views still work
// outside Studio; without force this second add() would throw on duplicate.
registry.category("views").add("n_kanban", kanbanView, {force: true});
registry.category("views").add("kanban", CylloKanbanView, {force: true});

