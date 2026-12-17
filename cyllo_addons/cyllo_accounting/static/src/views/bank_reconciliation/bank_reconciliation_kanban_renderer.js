/** @odoo-module **/

import { onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { _t } from "@web/core/l10n/translation";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { StatementLineCard } from "./components/statement_line_card/statement_line_card";
import { StatementGroupHeader } from "./components/statement_group_header/statement_group_header";
import { parseAmountInput, getCurrencySymbolInfo } from "./amount_utils";

/**
 * Renderer of the cyllo_bank_rec_kanban view type: a single, full-width
 * column of StatementLineCard entries - Odoo 19 Enterprise's bank
 * reconciliation layout - with a header banded in above every run of
 * consecutive cards sharing the same account.bank.statement, exactly like
 * Enterprise's own kanban groups imported-statement lines together.
 *
 * Extending the stock KanbanRenderer (the same sanctioned pattern
 * cyllo_accounting already uses for ListRenderer, see
 * static/src/views/list/moveLineView.js) and fully overriding its template
 * means there is no custom view-type plumbing left anywhere in this
 * addon - the model, arch parser and controller are all the stock kanban
 * ones.
 */
export class BankReconciliationKanbanRenderer extends KanbanRenderer {
    static template = "cyllo_accounting.BankReconciliationKanbanRenderer";
    static components = {
        ...KanbanRenderer.components,
        StatementLineCard,
        StatementGroupHeader,
        Many2XAutocomplete,
        DateTimeInput,
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.currencies = [];
        this.baseCurrency = null;
        this.newTransactionState = proxy({
            isOpen: false,
            date: luxon.DateTime.now(),
            paymentRef: "",
            partner: null,
            amount: null,
            foreignCurrency: null,
            foreignAmount: null,
            errorMessage: "",
        });

        onWillStart(() => this.loadCurrencyData());
    }

    /** Flat records banded under a header whenever a run of consecutive
     * cards shares the same account.bank.statement - mirrors Enterprise's
     * own "group consecutive records sharing a statement_id" behavior,
     * without requiring the kanban view itself to be grouped. */
    get groupedRows() {
        const rows = [];
        let lastStatementId = null;
        for (const record of this.props.list.records) {
            const statementId = record.data.statement_id?.id || false;
            if (statementId && statementId !== lastStatementId) {
                rows.push({ type: "header", key: `header_${record.resId}`, record });
            }
            rows.push({ type: "record", key: `record_${record.resId}`, record });
            lastStatementId = statementId;
        }
        return rows;
    }

    /** Fetch every currency's rate plus the journal's own (base) currency,
     * so typing an amount in either Amount or Amount in Currency can
     * auto-fill the other - the user can still type over the auto-filled
     * value afterward, which simply recomputes the other field again. */
    async loadCurrencyData() {
        this.currencies = await this.orm.searchRead("res.currency", [], ["id", "name", "symbol", "rate", "inverse_rate"]);

        const activeId = this.action.currentController?.action?.context?.active_id;
        let currencyId = false;
        if (activeId) {
            const [journal] = await this.orm.read("account.journal", [activeId], ["currency_id"]);
            currencyId = journal?.currency_id?.[0];
        }
        if (!currencyId) {
            const [company] = await this.orm.searchRead("res.company", [["id", "=", user.activeCompany?.id]], ["currency_id"]);
            currencyId = company?.currency_id?.[0];
        }
        this.baseCurrency = this.currencies.find((c) => c.id === currencyId) || null;
    }

    get amountCurrency() {
        return getCurrencySymbolInfo(this.baseCurrency);
    }

    get foreignAmountCurrency() {
        return getCurrencySymbolInfo(this.newTransactionState.foreignCurrency);
    }

    toggleNewTransaction(isOpen = true) {
        this.newTransactionState.isOpen = isOpen;
        if (!isOpen) {
            this.newTransactionState.paymentRef = "";
            this.newTransactionState.partner = null;
            this.newTransactionState.amount = null;
            this.newTransactionState.foreignCurrency = null;
            this.newTransactionState.foreignAmount = null;
            this.newTransactionState.errorMessage = "";
        }
    }

    onDateChange(date) {
        this.newTransactionState.date = date;
    }

    onUpdatePartner(selected) {
        this.newTransactionState.partner = selected?.length ? selected[0] : null;
    }

    onUpdateForeignCurrency(selected) {
        this.newTransactionState.foreignCurrency = selected?.length ? selected[0] : null;
        if (this.newTransactionState.foreignCurrency) {
            // A rate just became available: auto-fill whichever amount is
            // still missing from the one already entered.
            if (this.newTransactionState.amount) {
                this.recomputeForeignAmount();
            } else if (this.newTransactionState.foreignAmount) {
                this.recomputeAmount();
            }
        }
    }

    onChangeAmount(ev) {
        this.newTransactionState.amount = parseAmountInput(ev.target.value);
        this.recomputeForeignAmount();
    }

    onChangeForeignAmount(ev) {
        this.newTransactionState.foreignAmount = parseAmountInput(ev.target.value);
        this.recomputeAmount();
    }

    /** Derive "Amount in Currency" from "Amount" using the current
     * exchange rate. Does nothing if either rate is unavailable, leaving
     * whatever the user already typed untouched. */
    recomputeForeignAmount() {
        const { amount, foreignCurrency } = this.newTransactionState;
        const foreignRate = foreignCurrency && this.currencies.find((c) => c.id === foreignCurrency.id)?.rate;
        if (!amount || !foreignRate || !this.baseCurrency?.inverse_rate) {
            return;
        }
        const amountInCompanyCurrency = amount * this.baseCurrency.inverse_rate;
        this.newTransactionState.foreignAmount = Math.round(amountInCompanyCurrency * foreignRate * 100) / 100;
    }

    /** The reverse of recomputeForeignAmount: derive "Amount" from "Amount
     * in Currency". Called both when the user types an amount-in-currency
     * directly, and once at save time if "Amount" was left empty. */
    recomputeAmount() {
        const { foreignAmount, foreignCurrency } = this.newTransactionState;
        const foreignCurrencyData = foreignCurrency && this.currencies.find((c) => c.id === foreignCurrency.id);
        if (!foreignAmount || !foreignCurrencyData?.inverse_rate || !this.baseCurrency?.rate) {
            return;
        }
        const amountInCompanyCurrency = foreignAmount * foreignCurrencyData.inverse_rate;
        this.newTransactionState.amount = Math.round(amountInCompanyCurrency * this.baseCurrency.rate * 100) / 100;
    }

    async onSaveNewTransaction() {
        this.newTransactionState.errorMessage = "";

        if (!this.newTransactionState.paymentRef) {
            this.newTransactionState.errorMessage = _t("Payment Reference is required.");
            return;
        }

        if (!this.newTransactionState.amount && this.newTransactionState.foreignAmount && this.newTransactionState.foreignCurrency) {
            // The user only filled in the foreign amount: derive the base
            // amount from it instead of silently refusing to save.
            this.recomputeAmount();
        }

        if (!this.newTransactionState.amount) {
            this.newTransactionState.errorMessage = this.newTransactionState.foreignAmount
                ? _t("Could not convert the foreign amount: no exchange rate is available for that currency.")
                : _t("Enter an amount.");
            return;
        }

        const activeId = this.action.currentController?.action?.context?.active_id;
        await this.orm.create("account.bank.statement.line", [
            {
                partner_id: this.newTransactionState.partner?.id,
                payment_ref: this.newTransactionState.paymentRef,
                amount: this.newTransactionState.amount,
                journal_id: activeId,
                date: this.newTransactionState.date.toISODate(),
                amount_currency: this.newTransactionState.foreignAmount,
                foreign_currency_id: this.newTransactionState.foreignCurrency?.id,
            },
        ]);
        this.toggleNewTransaction(false);
        await this.props.list.load();
    }

    async onCardChanged() {
        // Each card reloads its own record; nothing to do at the list level.
    }

    async onCardDeleted() {
        await this.props.list.load();
    }
}
