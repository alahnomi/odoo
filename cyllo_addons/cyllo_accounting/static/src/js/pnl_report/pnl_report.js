/** @odoo-module **/
import { proxy, useLayoutEffect } from "@odoo/owl";
import {registry} from "@web/core/registry";
import {AccountingReportBase} from "../accounting_report_base/accounting_report_base";

/**
 * PnLReport class represents a Profit and Loss report.
 * It extends the AccountingReportBase class.
 */
export class PnlReport extends AccountingReportBase {
    model = "abstract.financial.report"
    ledgerId = 7;
    sidebarClass = {
        off: "",
        on: "",
        bodyOn:"balance_body_on",
        bodyOff: "balance_body_off",
    }

    setup() {
        super.setup()
        this.filterState = proxy({
            journal_ids: [],
            account_ids: [],
            analytic_ids: [],
            target_move: ['posted'], //['draft', 'posted']
            get_filters: true
        })
        this.state = proxy({
            comparison: 1, //defaults to 1
            comparisonCopy: 1,
            comparisonType: "month", //year or month
            data: [],
            journals: [],
            accounts: [],
            analytics: [],
            isFolded: true,
        })
        /**
        * Loads the data when the comparison value, comparison type, or the
        * date filter value changes. comparisonType must be tracked here too:
        * periodData (the header labels) is a getter that reflects it
        * immediately on every render, but state.data only updates when this
        * effect re-runs - without comparisonType in the dependency list,
        * changing only the type (e.g. "Previous Period" vs "Same Period
        * Last Year" with the same comparison count) updates the headers
        * but leaves the values stale from the previous comparison type.
        */
        useLayoutEffect(() => {
            this.loadData()
        }, () => [this.state.comparison, this.state.comparisonType, this.filters.dateFilterValue, this.filters.startDate, this.filters.endDate])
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
        const {startDate: start_date, endDate: end_date} = this.filters
        return {...this.filterState, start_date, end_date, filter_type: this.filters.dateFilterValue}
    }

    get args() {
        const {comparison, comparisonType} = this.state
        return [comparison, comparisonType]
    }

    get pdfData() {
        const report = "cyllo_accounting.report_profit_n_loss"
        const {comparison, comparisonType} = this.state
        const filterData = {...this.filterContext, comparison_value: comparison, comparison_type_value: comparisonType}
        return [report, report, {
            reportName: "Profit And Loss Report",
            filterData,
            periods: this.periodData,
            filterBy: this.dateFilterValue
        }]
    }

    get xlsxData() {
        const report = "report.cyllo_accounting.report_profit_n_loss"
        const {comparison, comparisonType} = this.state
        const filterData = {...this.filterContext, comparison_value: comparison, comparison_type_value: comparisonType}
        return [report, {
            reportName: "Profit And Loss Report",
            filterData,
            periods: this.periodData,
            filterBy: this.dateFilterValue
        }]
    }


    get records() {
        // The backend (abstract.financial.report.get_report) returns one
        // entry per comparison period with the most recent period first and
        // the oldest last - the opposite of periodData's header order
        // (oldest first, most recent last). Reverse here, once, so every
        // value column lines up with its header.
        return [...this.state.data].reverse()
    }

    get currencySymbol() {
        return this.records[0]?.currency_symbol ?? "$"
    }

    get commonReportDropdownProps() {
        return {
            records: this.records,
            parentTemplate: "commonPNLParent",
            currencySymbol: this.currencySymbol,
            getAccountLine: this.getAccountLine.bind(this),
            childTemplate: "commonPNLChild",
            ledgerId: this.ledgerId,
            openGeneralLedger: this.openGeneralLedger.bind(this),
            openAnnotation: this.openAnnotation.bind(this),
            removeAnnotation: this.removeAnnotation.bind(this)
        }
    }

    async loadData() {
        const {startDate, endDate} = this.filters
        if (!startDate || !endDate) return;
        const [accountingReportData, filters] = await this.getReport()
        this.state.data = accountingReportData
        Object.assign(this.state, {...filters})
        this.filterState.get_filters = false
    }

    async addFilters(filterId, filterKey) {
        if (this.filterState[filterKey].includes(filterId)) {
            const index = this.filterState[filterKey].indexOf(filterId);
            if (index !== -1) {
                this.filterState[filterKey].splice(index, 1);
            }
        } else {
            this.filterState[filterKey].push(filterId)
        }
        await this.loadData()
    }

    toggleUnfold() {
        const {isFolded} = this.state
        if (isFolded) {
            this.env.bus.trigger('UNFOLD_ALL:REPORT_LINE')
            this.state.isFolded = false
        } else {
            this.env.bus.trigger('FOLD_ALL:REPORT_LINE')
            this.state.isFolded = true
        }
    }

    getAccountLines(field) {
        const records = this.records.map(item => item[field][0]);
        const shouldHaveData = this.records.some(item => item[field][2] !== 0)
        return shouldHaveData ? records : []
    }


    getAccountLine(accountId, accountLines) {
        const accountInfo = accountLines.flatMap(item => item.filter(acc => acc.id === accountId))
        return accountInfo.some(item => item.amount !== 0) ? accountInfo : []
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

    applyComparisonPeriod(period) {
        // Only the comparison count/type change here - the active
        // month/quarter/year period is left untouched, so committing a
        // comparison count never resets whatever period is selected.
        if (!this.state.comparisonCopy) return
        const {comparisonCopy} = this.state
        const selectedPeriod = this.filters.dateFilterValue.split('_')[0]
        this.state.comparisonType = ['quarter', 'year'].includes(selectedPeriod) ? selectedPeriod : period
        this.state.comparison = comparisonCopy
    }

    async writeAnnotation(accountId, value, account) {
        await this.orm.call("account.account", "write_annotations", [accountId, this.ledgerId, value])
        for (const rec of this.state.data) {
            const record = rec[account][0].find(acc => acc.id === accountId)
            record.annotations = {[this.ledgerId]: value}
        }
    }

    async removeAnnotation(accountId, account) {
        await this.orm.call("account.account", "remove_annotations", [accountId, this.ledgerId])
        for (const rec of this.state.data) {
            const record = rec[account][0].find(acc => acc.id === accountId)
            record.annotations = {}
        }
    }

}

PnlReport.template = "PnlReport"
registry.category("actions").add("pnl_report", PnlReport);
