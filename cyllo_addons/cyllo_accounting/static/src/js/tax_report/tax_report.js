/** @odoo-module **/
import { onWillStart, proxy, useLayoutEffect } from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {AccountingReportBase} from "../accounting_report_base/accounting_report_base";

const REPORT_TYPES = {
    'generic': 'Generic Tax Report',
    'account': 'Group By : Account > Tax',
    'tax': 'Group By : Tax > Account',
}

export class TaxReport extends AccountingReportBase {
    model = "tax.report"
    ledgerId = 10;
    sidebarClass = {
        off: "",
        on: "",
        bodyOn:"balance_body_on",
        bodyOff: "balance_body_off",
    }

    setup() {
        super.setup()
        this.filters = proxy({
            ...this.filters,
            options: ['posted'],
            report_type: "generic",
        })

        this.state = proxy({
            comparison: 1, //defaults to 0
            comparisonCopy: 1,
            comparisonType: "month", //year or month
            data: [],
            draft: false,
        })

        useLayoutEffect(
            () => {
                this.loadData()
            },
            () => [this.state.comparison, this.state.comparisonType, this.filters.dateFilterValue, this.filters.report_type, this.filters.options, this.filters.startDate, this.filters.endDate]
        );

        useLayoutEffect((comparison) => {
            if (!comparison) return
            if (comparison < 1) {
                this.state.comparisonCopy = 1
            } else if (comparison >= 5) {
                this.state.comparisonCopy = 5
            }
        }, () => [this.state.comparisonCopy])

    }

    get filterContext() {
        const {activeCompanyIds} = this.company
        return {company: activeCompanyIds, ...this.filters}
    }

    get args() {
        const {comparison, comparisonType} = this.state
        return [comparison, comparisonType]
    }

    get pdfData() {
        const data = this.filterContext
        const period_data = this.periodData
        const report_name = REPORT_TYPES[data['report_type']]
        return ["cyllo_accounting.tax_report", "cyllo_accounting.tax_report", {
            report_name,
            period_data,
            args: this.args,
            filters: {...data}
        }];
    }

    get xlsxData() {
        const data = this.filterContext
        const period_data = this.periodData
        const report_name = REPORT_TYPES[data['report_type']]
        return ["report.cyllo_accounting.tax_report", {
            report_name,
            period_data,
            args: this.args,
            filters: {...data}
        }]
    }

    async loadData() {
        const {startDate, endDate} = this.filters
        if (!startDate || !endDate) return;
        const {report_data} = await this.getReport()
        this.state.data = report_data;
    }

    get getTableData() {
        return this.state.data || []
    }

    applyComparisonPeriod(period) {
        // Only the comparison count/type change here - the active
        // month/quarter/year period is left untouched, so committing a
        // comparison count never resets whatever period is selected.
        const {comparisonCopy} = this.state
        const selectedPeriod = this.filters.dateFilterValue.split('_')[0]
        this.state.comparisonType = ['quarter', 'year'].includes(selectedPeriod) ? selectedPeriod : period
        this.state.comparison = comparisonCopy
    }

    onChangeReportType(type) {
        if (type === this.filters.report_type) return
        this.state.data = [];
        this.filters.report_type = type;
    }

    get reportTypes() {
        return REPORT_TYPES
    }

    toggleDraftEntries(value) {
        this.filters.options = value ? ['posted', 'draft'] : ['posted']
        this.state.draft = value
    }

    onSelectTimeFrame(time, force = true) {
        super.onSelectTimeFrame(time);
        if (force) {
            // Switching the period (month/quarter/year) should keep
            // whatever comparison count is already set - e.g. "3" stays
            // "3" when going from 3 months to 3 quarters - only the
            // comparison *type* follows the new period. Only the explicit
            // "No Comparison" button (setDefaultComparison) resets the
            // count itself.
            this.syncComparisonTypeWithPeriod()
        }
    }

    syncComparisonTypeWithPeriod() {
        const selectedPeriod = this.filters.dateFilterValue.split('_')[0]
        this.state.comparisonType = ['quarter', 'year'].includes(selectedPeriod) ? selectedPeriod : 'month'
    }

    setDefaultComparison() {
        this.state.comparison = 1
        this.state.comparisonCopy = 1
        this.syncComparisonTypeWithPeriod()
    }

    async writeAnnotation(taxID, value, account) {
        await this.orm.call("account.tax", "write_annotations", [taxID, this.ledgerId, value]);
        this.updateAnnotations(taxID, value);
    }

    async removeAnnotation(taxID, account) {
        await this.orm.call("account.tax", "remove_annotations", [taxID, this.ledgerId]);
        this.updateAnnotations(taxID, null);
    }

    updateAnnotations(targetTaxId, value) {
        const updateRecord = (record) => {
            if (record.tax_id === targetTaxId) {
                record.annotations = value ? {[this.ledgerId]: value} : null;
                return true; // Return true to break out of the loop
            }
            return false;
        };

        if (this.filters.report_type === 'generic') {
            for (const obj of this.state.data) {
                const found = obj.values.some(updateRecord);
                if (found) break;
            }
        } else if (this.filters.report_type === 'account') {
            for (const obj of this.state.data) {
                for (const account of obj.data) {
                    account.values.some(updateRecord);
                }
            }
        } else if (this.filters.report_type === 'tax') {
            for (const obj of this.state.data) {
                const found = obj.data.some(updateRecord);
                if (found) break;
            }
        }
    }

    viewJournalItems(tax) {
        // `tax_ids` on the journal items points at the tax that was applied on
        // the line, which for a group tax is the parent, not the expanded child
        // shown on the report row. `source_tax_ids` carries exactly the ids the
        // report summed for that row, so the drill-down matches the figures.
        const taxIds = tax.source_tax_ids && tax.source_tax_ids.length
            ? tax.source_tax_ids
            : [tax.tax_id];
        const context = {
            group_by: ["account_id"],
            search_default_date_between: 1,
            tax_ids: taxIds,
            search_default_tax_ids_in: 1,
            date_from: this.filters.startDate,
            date_to: this.filters.endDate,
            search_default_posted: this.filters.options.length === 1,
        };
        if (tax.account_id) {
            // "Group By: Account > Tax" rows are scoped to one account.
            context.account_ids = [tax.account_id];
            context.search_default_account_ids_in = 1;
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: 'account.move.line',
            name: tax.display_name || "Journal Items",
            // The `tax_ids_in` / `account_ids_in` filters only exist on this
            // search view; without it the defaults are silently dropped and the
            // list shows every journal item.
            search_view_id: [this.searchViewId, 'search'],
            views: [[false, "list"]],
            target: "current",
            context,
        });
    }
}

TaxReport.template = "TaxReport"
registry.category("actions").add("tax_r", TaxReport);

