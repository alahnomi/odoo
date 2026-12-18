/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/**
 * "notification_panel" effect.
 *
 * Studio's editors report results with
 * `effect.add({ type: "notification_panel", title, message, notificationType })`.
 * That effect used to be registered by cyllo_web, which no longer ships it, so
 * every one of those calls threw `KeyNotFoundError` and surfaced as an "Oops!"
 * crash dialog instead of the intended message. Register it here and render it
 * as a regular notification toast.
 *
 * Handlers of the "effects" registry run inside the effect plugin's scope, so
 * `useService` is available (same as the core "rainbow_man" effect).
 */
const NOTIFICATION_TYPES = {
    success: "success",
    warning: "warning",
    info: "info",
    danger: "danger",
    error: "danger",
};

function notificationPanel(params = {}) {
    const notification = useService("notification");
    const message = params.message || params.description || "";
    notification.add(message, {
        title: params.title,
        type: NOTIFICATION_TYPES[params.notificationType] || "info",
        sticky: Boolean(params.sticky),
    });
}

registry.category("effects").add("notification_panel", notificationPanel, { force: true });
