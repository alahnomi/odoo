/** @odoo-module **/

import { registry } from "@web/core/registry";
import { viewService } from "@web/views/view_service";

/**
 * Keep Studio's view archs out of the browser's persistent RPC cache.
 *
 * Odoo 19 stores get_views() results in IndexedDB through
 * `orm.cache({ type: "disk" })` (web/static/src/views/view_service.js). The
 * cache key is `JSON.stringify({ url, params })` -- model, method, args and
 * kwargs. The Studio session flag is not in there.
 *
 * That is fatal for this module, because Studio deliberately returns a
 * DIFFERENT arch for identical RPC arguments: get_view() strips `js_class` so
 * that every view is rendered by Cyllo's editable renderers instead of the
 * view class the addon registered for itself. Sharing one cache entry between
 * the two modes means each poisons the other -- open a view normally and the
 * Studio session is served the js_class arch, so its column headers are core's
 * plain <th> with no click handler and no side panel; open it in Studio and a
 * normal session loses the addon's own view class. Which of the two you get
 * depends on who fetched it last, so it presents as "Studio works in some apps
 * but not others": only views that actually carry a js_class can differ, and
 * sale.order's quotation list is one of roughly a hundred in core that does.
 *
 * Nothing here weakens normal sessions: this file ships in
 * cyllo_studio.assets_backend, which the bundle builder only folds into
 * web.assets_web while Studio is on. Downgrading to a RAM cache is safe within
 * a page because entering and leaving Studio is always a full page load, and
 * it is desirable anyway -- Studio rewrites views as you edit them, and a
 * disk cache would happily serve yesterday's arch back.
 */
const cylloViewService = {
    ...viewService,
    start(env, deps) {
        const { orm } = deps;
        const ramOnlyOrm = Object.create(orm);
        ramOnlyOrm.cache = (options = {}) => orm.cache({ ...options, type: "ram" });
        return viewService.start(env, { ...deps, orm: ramOnlyOrm });
    },
};

registry.category("services").add("view", cylloViewService, { force: true });
