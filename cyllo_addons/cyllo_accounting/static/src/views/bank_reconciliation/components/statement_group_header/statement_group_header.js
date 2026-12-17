/** @odoo-module **/

import { Component, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { formatCurrency } from "@web/core/currency";

/**
 * A small header band shown above every run of statement-line cards that
 * share the same imported account.bank.statement, naming it and flagging
 * whether its running balance is complete/valid - Odoo 19 Enterprise bands
 * statement lines the same way in its own bank reconciliation kanban.
 */
export class StatementGroupHeader extends Component {
    static template = "cyllo_accounting.StatementGroupHeader";
    props = useProps({
        record: t.object(),
    });

    setup() {
        this.action = useService("action");
        this.formatCurrency = formatCurrency;
    }

    get data() {
        return this.props.record.data;
    }

    openStatement() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.bank.statement",
            res_id: this.data.statement_id.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}
