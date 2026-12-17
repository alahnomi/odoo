/** @odoo-module **/

import { Component, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { computeHasOpenBalance } from "../../reconcile_state_utils";

/**
 * The reconciliation action buttons for one statement line, matching Odoo 19
 * Enterprise's bank-reconciliation button set: Set Partner, Set Account,
 * Receivable, Payable, Reconcile (search existing open items), a three-dot
 * "..." reconcile-model menu after the To Check button (only lists models
 * whose own conditions already match this line - see
 * get_available_reconcile_model_per_statement_line), Reset and Delete
 * Transaction - plus cyllo_accounting's own Batch Payment and To Check actions
 * alongside them. There is no separate "Reviewed" toggle - cyllo_accounting's own To
 * Check flag already covers that.
 *
 * Every handler fires one RPC that both computes *and* commits the change
 * immediately (see action_bank_statement_line.py's action_apply_* methods) -
 * there is no separate "Validate" step anywhere in this row.
 */
export class ActionButtonRow extends Component {
    static template = "cyllo_accounting.ActionButtonRow";
    static components = { Dropdown, DropdownItem };
    props = useProps({
        record: t.object(),
        reconcileModels: t.array().optional([]),
        onDone: t.function(),
        onDeleted: t.function(),
    });
    

    setup() {
        this.orm = useService("orm");
        this.dialogService = useService("dialog");
        this.notificationService = useService("notification");
    }

    get data() {
        return this.props.record.data;
    }

    /** True once the transaction looks fully reconciled but still has an
     * auto-booked open-balance line - the match/apply buttons stay
     * available in that case so the parked remainder can be redirected
     * to another invoice/bill instead of being stuck. */
    get hasOpenBalance() {
        return computeHasOpenBalance(this.data);
    }

    get statementLineId() {
        return this.props.record.resId;
    }

    async callAndRefresh(method, args = [], kwargs = {}) {
        await this.orm.call("account.bank.statement.line", method, [[this.statementLineId], ...args], kwargs);
        await this.props.onDone();
    }

    onSetPartner() {
        this.dialogService.add(SelectCreateDialog, {
            resModel: "res.partner",
            title: _t("Set Partner"),
            multiSelect: false,
            domain: ["|", ["parent_id", "=", false], ["is_company", "=", true]],
            onSelected: async (resIds) => {
                if (!resIds.length) {
                    return;
                }
                const [partner] = await this.orm.read("res.partner", resIds, ["display_name"]);
                await this.callAndRefresh("update_statement_line_fields", [
                    { partner_id: [partner.id, partner.display_name] },
                ]);
            },
        });
    }

    onSetAccount() {
        this.dialogService.add(SelectCreateDialog, {
            resModel: "account.account",
            title: _t("Set Account"),
            multiSelect: false,
            domain: [
                ["reconcile", "=", true],
                ["company_ids", "in", this.data.company_id?.id || this.data.company_id],
            ],
            onSelected: async (resIds) => {
                if (!resIds.length) {
                    return;
                }
                await this.callAndRefresh("action_apply_account", [resIds[0]]);
            },
        });
    }

    async onSetReceivable() {
        await this.callAndRefresh("action_apply_account", [false, true, false]);
    }

    async onSetPayable() {
        await this.callAndRefresh("action_apply_account", [false, true, true]);
    }

    onReconcile() {
        const domain = [
            "&",
            ["amount_residual", "!=", 0],
            ["account_id.reconcile", "=", true],
            ["company_id", "=", this.data.company_id?.id || this.data.company_id],
            // account.move.line.statement_line_id mirrors its move's own
            // statement_line_id, so this excludes every line sitting on
            // ANY bank transaction's journal entry - the liquidity line,
            // an already-matched counterpart, or an open-balance line -
            // including this very transaction's own entry. None of those
            // are legitimate "open items" to reconcile against.
            ["statement_line_id", "=", false],
        ];
        const dynamicFilters = this.data.partner_id
            ? [{ description: _t("Partner: %s", this.data.partner_id.display_name), domain: [["partner_id", "=", this.data.partner_id.id]] }]
            : [];
        this.dialogService.add(SelectCreateDialog, {
            resModel: "account.move.line",
            title: _t("Reconcile"),
            multiSelect: true,
            domain,
            dynamicFilters,
            onSelected: async (resIds) => {
                if (!resIds.length) {
                    return;
                }
                await this.callAndRefresh("action_apply_open_items", [resIds]);
            },
        });
    }

    async onApplyReconcileModel(modelId) {
        await this.callAndRefresh("action_apply_reconcile_model", [modelId]);
    }

    onBatchPayment() {
        this.dialogService.add(SelectCreateDialog, {
            resModel: "batch.payment",
            title: _t("Batch Payment"),
            multiSelect: false,
            domain: [["state", "!=", "reconciled"]],
            onSelected: async (resIds) => {
                if (!resIds.length) {
                    return;
                }
                await this.callAndRefresh("action_apply_batch_payment", [resIds[0]]);
            },
        });
    }

    async onToggleToCheck() {
        await this.callAndRefresh("toggle_to_check");
    }

    async onReset() {
        await this.callAndRefresh("action_undo_reconciliation");
        this.notificationService.add(_t("Reconciliation undone."), { type: "success" });
    }

    onDeleteTransaction() {
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Delete this transaction?"),
            body: _t("This statement line and its journal entry will be permanently deleted."),
            confirmLabel: _t("Delete"),
            confirm: async () => {
                await this.orm.unlink("account.bank.statement.line", [this.statementLineId]);
                await this.props.onDeleted();
            },
            cancel: () => {},
        });
    }
}
