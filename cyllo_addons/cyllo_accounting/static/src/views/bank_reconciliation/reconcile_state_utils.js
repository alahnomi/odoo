/** @odoo-module **/

/** Whether a statement line's reconcile_data_json currently carries an
 * auto-booked "open balance" counterpart line (see
 * _book_remaining_open_balance on account.bank.statement.line): an
 * amount left over from a previous match that was parked on the
 * partner's receivable/payable account rather than matched to anything
 * specific. Such a line can still be re-matched against another
 * invoice/bill even though the transaction otherwise looks fully
 * reconciled - the action buttons and reconcile-model suggestions stay
 * available whenever this is true, instead of only while !is_reconciled. */
/** Unwrap an [id, display_name]-shaped relation value from
 * reconcile_data_json into just its display name, treating a falsy id as
 * genuinely unset rather than rendering it literally. Python's "no
 * partner/account" shape is [False, False] (see
 * _get_counterpart_line_vals), not a falsy value itself - it's a
 * non-empty array, so it's JS-truthy, and `value[1]` alone would render
 * the literal word "false" instead of nothing. */
export function unwrapRelationLabel(value) {
    if (!Array.isArray(value) || !value[0]) {
        return "";
    }
    return value[1] || "";
}

export function computeHasOpenBalance(data) {
    const lines = data.reconcile_data_json?.counter_part_lines || [];
    return lines.some((line) => line.is_open_balance);
}
