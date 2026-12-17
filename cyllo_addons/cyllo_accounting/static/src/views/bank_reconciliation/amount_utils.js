/** @odoo-module **/

import { getCurrency } from "@web/core/currency";

/** Strip thousand separators (spaces, commas) typed or pasted into an
 * amount field and parse what's left as a float. A plain <input
 * type="number"> silently turns a pasted "12,345.67" into an invalid/NaN
 * value that then fails on the server as an invalid float - amount
 * fields use type="text" plus this parser instead so a formatted paste
 * still saves correctly. */
export function parseAmountInput(value) {
    if (typeof value === "number") {
        return Number.isFinite(value) ? value : 0;
    }
    if (!value) {
        return 0;
    }
    const cleaned = String(value).replace(/[\s,]/g, "");
    const parsed = parseFloat(cleaned);
    return Number.isFinite(parsed) ? parsed : 0;
}

/** Symbol and position ('before'/'after') for a currency id, [id,
 * display_name] tuple, or {id} record - looked up from the session's
 * preloaded currency cache so no extra RPC is needed just to label an
 * amount input. */
export function getCurrencySymbolInfo(currencyIdOrRecord) {
    const id = Array.isArray(currencyIdOrRecord)
        ? currencyIdOrRecord[0]
        : currencyIdOrRecord?.id ?? currencyIdOrRecord;
    const currency = id && getCurrency(id);
    return {
        symbol: currency?.symbol || "",
        position: currency?.position || "before",
    };
}
