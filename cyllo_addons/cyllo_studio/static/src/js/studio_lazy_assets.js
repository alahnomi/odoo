/** @odoo-module **/
import { loadBundle } from "@web/core/assets";

/**
 * Studio patches views that Odoo 19 lazy-loads.
 *
 * 19 moved the pivot, graph and activity views OUT of web.assets_backend and into
 * web.assets_backend_lazy (web/__manifest__.py:110/142, mail/__manifest__.py), and
 * core only pulls that bundle in on demand, when a view type is missing from the
 * registry (web/views/view.js:347).
 *
 * Studio's own extensions of those views therefore have to live in the lazy bundle
 * too -- but the eager Studio UI (studio_wrapper -> ActivityDialog ->
 * CylloActivityRecord -> @mail/.../activity_record) imports them statically. Odoo's
 * module loader simply PARKS such modules until their dependencies show up, so
 * without this nothing fails loudly: 20 modules stay queued forever and the Studio
 * client never mounts.
 *
 * Requesting the bundle as soon as Studio is active makes those definitions arrive,
 * which releases the parked modules.
 */
// UNCONDITIONAL on purpose. This file ships in cyllo_studio.assets_backend, and
// that bundle is only merged into web.assets_web while Studio is active (the
// AssetsBundle override filters its paths out otherwise). So the mere fact that
// this module is executing means Studio is on.
//
// Do NOT gate this on session.studio or on ?studio=1: `studio` is not published in
// session_info, and the query parameter is only present on the request that TURNS
// Studio on -- every later navigation kept Studio enabled server-side but skipped
// this call, leaving the modules below parked forever.
loadBundle("web.assets_backend_lazy");
