/** @odoo-module */

// Old toast types -> types of Odoo's notification service.
const TYPES = { error: "danger", danger: "danger", warning: "warning", success: "success", info: "info" };

/**
 * Show a standard Odoo notification (toast).
 *
 * @param {Object} notification the `notification` service
 * @param {Object} options
 * @param {string} [options.title]
 * @param {string} [options.message] main text
 * @param {string} [options.description] details, appended to the message
 * @param {"success"|"warning"|"danger"|"error"|"info"} [options.type="danger"]
 */
export function showToast(notification, { title, message, description, type = "danger" } = {}) {
    // Odoo renders the body as one text block: several lines become one line
    const body = [message, description]
        .filter(Boolean)
        .join(" ")
        .replace(/\s*\n\s*/g, " · ");
    notification.add(body || title || "", {
        title: body ? title : undefined,
        type: TYPES[type] || "info",
    });
}
