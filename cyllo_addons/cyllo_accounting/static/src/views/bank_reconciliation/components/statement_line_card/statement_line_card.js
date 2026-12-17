/** @odoo-module **/

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { formatCurrency } from "@web/core/currency";
import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { ActionButtonRow } from "../action_button_row/action_button_row";
import { EditLineDialog } from "../edit_line_dialog/edit_line_dialog";
import { EditTransactionDialog } from "../edit_transaction_dialog/edit_transaction_dialog";
import { computeHasOpenBalance, unwrapRelationLabel } from "../../reconcile_state_utils";

/**
 * One statement line, rendered as a single card that expands in place -
 * Odoo 19 Enterprise's bank-reconciliation layout, built from scratch for
 * cyllo_accounting: no left-list/right-detail split, no notebook tabs, no separate
 * "Validate" step. Unreconciled lines stay unfolded, showing whatever is
 * already matched on them (read straight from reconcile_data_json, which
 * account.bank.statement.line keeps in sync with the real journal entry on
 * every action) plus the action button row; reconciled lines collapse to a
 * one-line summary.
 */
export class StatementLineCard extends Component {
    static template = "cyllo_accounting.StatementLineCard";
    static components = { ActionButtonRow, Chatter };
    props = useProps({
        record: t.object(),
        onChanged: t.function(),
        onDeleted: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.dialogService = useService("dialog");
        this.action = useService("action");
        this.formatCurrency = formatCurrency;
        this.state = proxy({
            // Unreconciled lines start unfolded so their action buttons
            // are immediately usable. Every reconciled line - including
            // one that still has an open-balance line to redirect - starts
            // folded to a one-line summary regardless, and only expands on
            // click; this is purely transient component state (useState,
            // reset to this default on every mount), never persisted on
            // the statement line itself.
            isUnfolded: !this.props.record.data.is_reconciled,
            showChatter: false,
            reconcileModels: [],
        });

        onWillStart(() => this.loadReconcileModels());
    }

    get data() {
        return this.props.record.data;
    }

    get reconcileState() {
        return this.data.reconcile_data_json || {};
    }

    /** Every currently-committed other/counterpart line, tagged with where
     * it lives (kind/index) so the edit/delete icons can target it. */
    get otherLineRows() {
        const lineIds = this.reconcileState.line_ids || [];
        const counterPartLines = this.reconcileState.counter_part_lines || [];
        return [
            ...lineIds.map((line, index) => ({ kind: "line_ids", index, line })),
            ...counterPartLines.map((line, index) => ({ kind: "counter_part_lines", index, line })),
        ];
    }

    /** Folded summary of what this line was matched against - the invoice/
     * bill/payment name when a row was matched to one, otherwise its
     * account (so a plain write-off still shows something useful). */
    get matchSummary() {
        return this.otherLineRows
            .map((row) => this.getReconciledRecordLabel(row) || row.line.account_id?.[1] || row.line.name)
            .filter(Boolean)
            .join(", ");
    }

    /** The id of the invoice/bill/payment (account.move) a "line_ids" row
     * was matched against - move_id is a [id, display_name] tuple when the
     * row came from the interactive "Reconcile" action, but a bare id when
     * it came from the auto-reconcile cron; ad hoc counter_part_lines rows
     * (write-offs, not matched to any existing record) have none. */
    /** Debit/credit for the bank/liquidity line itself - not part of
     * otherLineRows (it's the statement line's own move line, not a
     * matched counterpart) but the debit/credit table shows it as the
     * first row so the full double entry is visible in one place. */
    get bankLineDebit() {
        return this.data.amount >= 0 ? this.data.amount : 0;
    }

    get bankLineCredit() {
        return this.data.amount < 0 ? -this.data.amount : 0;
    }

    /** Debit/credit for one otherLineRows entry, derived from its signed
     * amount_residual the same way validate_transaction derives the real
     * journal item's debit/credit server-side (see
     * account_bank_statement_line.py): negative residual -> debit,
     * positive -> credit. */
    getRowDebit(row) {
        const residual = row.line.amount_residual || 0;
        return residual < 0 ? -residual : 0;
    }

    getRowCredit(row) {
        const residual = row.line.amount_residual || 0;
        return residual > 0 ? residual : 0;
    }

    getRowAccountLabel(row) {
        return unwrapRelationLabel(row.line.account_id);
    }

    getRowPartnerLabel(row) {
        return unwrapRelationLabel(row.line.partner_id);
    }

    /** Column totals for the debit/credit table - the bank line plus
     * every otherLineRows entry - so the two always match at a glance
     * (a balanced journal entry always has totalDebit === totalCredit). */
    get totalDebit() {
        return this.otherLineRows.reduce((sum, row) => sum + this.getRowDebit(row), this.bankLineDebit);
    }

    get totalCredit() {
        return this.otherLineRows.reduce((sum, row) => sum + this.getRowCredit(row), this.bankLineCredit);
    }

    getReconciledRecordId(row) {
        if (row.kind !== "line_ids") {
            return false;
        }
        const moveId = row.line.move_id;
        return (Array.isArray(moveId) ? moveId[0] : moveId) || false;
    }

    /** Display label for the record a "line_ids" row was reconciled
     * against - falls back to the row's own stored name when move_id
     * doesn't carry a display name (the auto-reconcile cron's shape). */
    getReconciledRecordLabel(row) {
        if (row.kind !== "line_ids") {
            return "";
        }
        if (Array.isArray(row.line.move_id) && row.line.move_id[1]) {
            return row.line.move_id[1];
        }
        return row.line.name || "";
    }

    async onOpenReconciledRecord(row) {
        const moveId = this.getReconciledRecordId(row);
        if (!moveId) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: moveId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async loadReconcileModels() {
        if (this.data.is_reconciled && !computeHasOpenBalance(this.data)) {
            this.state.reconcileModels = [];
            return;
        }
        const result = await this.orm.call(
            "account.bank.statement.line",
            "get_available_reconcile_model_per_statement_line",
            [[this.props.record.resId]]
        );
        this.state.reconcileModels = result[this.props.record.resId] || [];
    }

    toggleUnfolded() {
        this.state.isUnfolded = !this.state.isUnfolded;
        if (!this.state.isUnfolded) {
            // Folding also closes the chatter - it has nowhere to render
            // while folded, and should stay closed afterward rather than
            // silently reopening the next time the card is unfolded.
            this.state.showChatter = false;
        }
    }

    /** Clicking the chat icon always makes the chatter visible - if the
     * card is currently folded, unfold it first instead of opening a
     * chatter the user can't see yet. */
    toggleChatter() {
        if (!this.state.isUnfolded) {
            this.state.isUnfolded = true;
            this.state.showChatter = true;
            return;
        }
        this.state.showChatter = !this.state.showChatter;
    }

    async onActionDone() {
        await this.props.record.load();
        await this.loadReconcileModels();
        this.props.onChanged();
    }

    onEditTransaction() {
        this.dialogService.add(EditTransactionDialog, {
            record: this.props.record,
            onConfirmed: () => this.onActionDone(),
        });
    }

    onEditRow(row) {
        this.dialogService.add(EditLineDialog, {
            statementLineId: this.props.record.resId,
            kind: row.kind,
            index: row.index,
            line: row.line,
            onConfirmed: () => this.onActionDone(),
        });
    }

    async onRemoveRow(row) {
        await this.orm.call("account.bank.statement.line", "action_remove_other_line", [
            [this.props.record.resId],
            row.kind,
            row.index,
        ]);
        await this.onActionDone();
    }
}
