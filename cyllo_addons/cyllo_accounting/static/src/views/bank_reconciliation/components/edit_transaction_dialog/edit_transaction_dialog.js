/** @odoo-module **/

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { parseAmountInput, getCurrencySymbolInfo } from "../../amount_utils";

/**
 * Dialog to directly edit a statement line's own header fields (payment
 * reference, date, partner, amount, foreign currency) from its kanban
 * card. Only reachable while the line is still unreconciled - the edit
 * icon that opens it is hidden once is_reconciled is true, matching the
 * readonly rule the editable list view applies at that point (see
 * account_bank_statement_line_views.xml, `readonly="is_reconciled and
 * amount != 0"`), since editing these fields afterward would desync the
 * journal entry validate_transaction already posted.
 */
export class EditTransactionDialog extends Component {
    static template = "cyllo_accounting.EditTransactionDialog";
    static components = { Dialog, Many2XAutocomplete, DateTimeInput };
    props = useProps({
        close: t.function(),
        record: t.object(),
        onConfirmed: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.title = _t("Edit Transaction");
        const data = this.props.record.data;
        this.currencyId = data.currency_id?.id || false;
        this.state = proxy({
            date: data.date,
            paymentRef: data.payment_ref || "",
            partner: data.partner_id ? { id: data.partner_id.id, display_name: data.partner_id.display_name } : null,
            amount: data.amount,
            foreignCurrency: data.foreign_currency_id
                ? { id: data.foreign_currency_id.id, display_name: data.foreign_currency_id.display_name }
                : null,
            foreignAmount: data.amount_currency,
            isSaving: false,
        });
    }

    get amountCurrency() {
        return getCurrencySymbolInfo(this.currencyId);
    }

    get foreignAmountCurrency() {
        return getCurrencySymbolInfo(this.state.foreignCurrency);
    }

    onDateChange(date) {
        this.state.date = date;
    }

    onUpdatePartner(selected) {
        this.state.partner = selected?.length ? selected[0] : null;
    }

    onUpdateForeignCurrency(selected) {
        this.state.foreignCurrency = selected?.length ? selected[0] : null;
    }

    onChangeAmount(ev) {
        this.state.amount = parseAmountInput(ev.target.value);
    }

    onChangeForeignAmount(ev) {
        this.state.foreignAmount = parseAmountInput(ev.target.value);
    }

    async onConfirm() {
        this.state.isSaving = true;
        try {
            await this.orm.write("account.bank.statement.line", [this.props.record.resId], {
                payment_ref: this.state.paymentRef,
                date: this.state.date.toISODate(),
                partner_id: this.state.partner?.id || false,
                amount: this.state.amount,
                foreign_currency_id: this.state.foreignCurrency?.id || false,
                amount_currency: this.state.foreignAmount || 0,
            });
            await this.props.onConfirmed();
            this.props.close();
        } finally {
            this.state.isSaving = false;
        }
    }
}
