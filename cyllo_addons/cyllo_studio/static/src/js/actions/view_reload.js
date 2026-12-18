/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpcBus } from "@web/core/network/rpc";
/**
 * Reloads the current view in Odoo.
 *
 * This function triggers a cache clear event and performs a soft reload
 * of the current action. It can be used to refresh the UI after changes
 * to data, views, or configurations.
 *
 * @param {Object} env - The Owl component environment, containing bus and services.
 * @param {Object} action - The current action object (not used directly in this implementation).
 */
export async function viewReload(env, action) {
     // CLEAR-CACHES is delivered on rpcBus, NOT env.bus: rpc.js:85 is the only
     // listener and every core trigger uses rpcBus (view_service.js:51,
     // search_model.js:553, action_service.js:148). Firing it on env.bus was a
     // no-op, so the get_views RAM cache kept serving the PRE-EDIT arch and a
     // studio change (e.g. deleting a kanban field) did not show up until a full
     // page reload. Studio writes views through its own controllers, so core's
     // automatic invalidation (RPC:RESPONSE on ir.ui.view writes) never fires
     // either -- this explicit trigger is the only thing that clears it.
     rpcBus.trigger("CLEAR-CACHES");
     env.services.action.doAction('soft_reload')

}

registry.category("actions").add("view_reload", viewReload);
