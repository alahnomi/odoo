/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpcBus } from "@web/core/network/rpc";

async function studioReload(env, action) {
    // CLEAR-CACHES is delivered on rpcBus, NOT env.bus: rpc.js:85 is the only
    // listener and every core trigger uses rpcBus (view_service.js:51,
    // search_model.js:553, action_service.js:148). Firing it on env.bus was a
    // no-op, so the get_views RAM cache kept serving the PRE-EDIT arch and a
    // studio change (e.g. deleting a kanban field) did not show up until a full
    // page reload. Studio writes views through its own controllers, so core's
    // automatic invalidation (RPC:RESPONSE on ir.ui.view writes) never fires
    // either -- this explicit trigger is the only thing that clears it.
    rpcBus.trigger("CLEAR-CACHES");
    const controller = env.services.action.currentController;
    if (controller) {
        // Prevent action_service from restoring old model config (which has stale
        // activeFields from before the arch change). Without this, ListController
        // reuses props.state.modelState.config → model fetches without the new
        // field → record.data lacks it → cell is invisible despite header showing.
        // Return an EMPTY state rather than removing the function: core 19 calls
        // controller.getLocalState() unconditionally whenever the controller is
        // mounted (action_service.js:1746-1748), with no null guard, so nulling it
        // threw "controller.getLocalState is not a function" and aborted the whole
        // studio reload -- which is why edits appeared not to apply.
        // An empty object still achieves the goal here: nothing stale is restored.
        const savedGetLocalState = controller.getLocalState;
        controller.getLocalState = () => ({});
        controller.exportedState = null;
        try {
            await env.services.action.doAction('soft_reload');
        } finally {
            controller.getLocalState = savedGetLocalState;
        }
    } else {
        env.services.action.doAction('soft_reload');
    }
}

registry.category("actions").add("studio_reload", studioReload);
