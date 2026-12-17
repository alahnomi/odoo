/** @odoo-module **/

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { unwrapRelationLabel } from "../../reconcile_state_utils";

/** Python's "no account/partner" shape is [False, False] (see
 * _get_counterpart_line_vals), not a falsy value - it's a non-empty
 * array, so `|| false` alone doesn't catch it, and passing it straight
 * through left state.accountId/partnerId holding [false, false] instead
 * of a clean `false`. */
function normalizeRelation(value) {
    return Array.isArray(value) && value[0] ? value : false;
}

/**
 * Small dialog to edit one already-committed counterpart/other line of a
 * statement line, used by the inline edit icon on an unfolded
 * StatementLineCard row. Confirming immediately re-commits the
 * reconciliation via account.bank.statement.line's
 * action_edit_other_line - there is no separate "Validate" step.
 *
 * A "line_ids" row is a real matched invoice/bill/payment: its account
 * and partner belong to that record, not to this screen, so only its
 * applied Amount is editable here - account_edit_other_line parks
 * whatever that edit leaves unmatched as an open-balance line rather
 * than requiring the two to stay in exact balance. A "counter_part_lines"
 * row (a write-off, or the open-balance line itself) isn't tied to any
 * specific record, so account/partner/amount all stay editable.
 */
export class EditLineDialog extends Component {
    static template = "cyllo_accounting.EditLineDialog";
    static components = { Dialog, Many2XAutocomplete };
    props = useProps({
        close: t.function(),
        statementLineId: t.number(),
        kind: t.string(),
        index: t.number(),
        line: t.object(),
        onConfirmed: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.title = _t("Edit Line");
        this.state = proxy({
            accountId: normalizeRelation(this.props.line.account_id),
            partnerId: normalizeRelation(this.props.line.partner_id),
            amount: this.props.line.amount_residual || 0,
            isSaving: false,
        });
    }

    /** A matched invoice/bill/payment row - only its Amount is editable. */
    get isInvoiceMatch() {
        return this.props.kind === "line_ids";
    }

    get accountValue() {
        return unwrapRelationLabel(this.state.accountId);
    }

    get partnerValue() {
        return unwrapRelationLabel(this.state.partnerId);
    }

    onUpdateAccount(selected) {
        this.state.accountId = selected?.length ? [selected[0].id, selected[0].display_name] : false;
    }

    onUpdatePartner(selected) {
        this.state.partnerId = selected?.length ? [selected[0].id, selected[0].display_name] : false;
    }

    onChangeAmount(ev) {
        this.state.amount = ev.target.valueAsNumber || 0;
    }

    async onConfirm() {
        if (!this.isInvoiceMatch && !this.state.accountId) {
            return;
        }
        const vals = { amount_residual: this.state.amount };
        if (!this.isInvoiceMatch) {
            vals.account_id = this.state.accountId;
            vals.partner_id = this.state.partnerId;
        }
        this.state.isSaving = true;
        try {
            await this.orm.call("account.bank.statement.line", "action_edit_other_line", [
                [this.props.statementLineId],
                this.props.kind,
                this.props.index,
                vals,
            ]);
            this.props.onConfirmed();
            this.props.close();
        } finally {
            this.state.isSaving = false;
        }
    }
}
