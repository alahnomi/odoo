/** @odoo-module **/

/**
 * "Native" view types: n_kanban / n_list.
 *
 * These are plain core views registered under different names so Studio can
 * render an UNMODIFIED kanban/list (the "kanban" and "list" entries themselves
 * are overridden by the Studio editor views).
 *
 * They must be registered in the ALWAYS-ON bundle, not the Studio-only one.
 * cyllo_studio.assets_backend is stripped out of web.assets_web whenever
 * session['studio'] != '1' (see models/assetsbundle.py), but stored views
 * reference these names permanently -- e.g.
 * views/ir_actions_report_views.xml has <kanban js_class="n_kanban">, and
 * views/ir_rule_views.xml / ir_model_access_views.xml use js_class="n_list".
 * A js_class that is not in the views registry is not a silent no-op: opening
 * the view throws `Invalid view type: n_kanban` from View.loadView.
 *
 * The Studio bundle re-registers these (with force) when it loads; that is
 * harmless and keeps Studio's own behaviour authoritative while it is open.
 */
import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { listView } from "@web/views/list/list_view";

const views = registry.category("views");
views.add("n_kanban", kanbanView, { force: true });
views.add("n_list", listView, { force: true });
