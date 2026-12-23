/* @odoo-module */
import { Component, proxy, onWillStart, signal, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { SheetDomainSelector } from "./sheetDomainSelector";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { getPsqlOperatorsAndValues } from "./fieldDef";
import { parseQueryToDomain } from "./queryParserToDomain";
import { useLayoutEffect } from "@web/owl2/utils";

export class SheetFilterDomain extends Component {
    props = useProps();
    static template = "SheetFilterDomain"
    static components = { Dialog, SheetDomainSelector, Dropdown, DropdownItem }

    setup() {
        this.root = signal.ref()
        this.state = proxy({
            name: this.props.where.name || "",
            showWarn: false,
            domains: this.props.where?.domain_py_expression || [],
            query: this.props.where?.domain || "",
            domainWarn: false,
            domainNoEdit: false,
        })
        useLayoutEffect(() => {
            this.state.domainWarn = false
        }, () => [...this.state.domains]);

        onWillStart(this.parseDomain)
    }

    parseDomain() {
        if (this.state.query && !this.state.domains.length) {
            const tables = this.props.models.map(item => {
                return {
                    fields: item.fields,
                    table: item.table,
                    model: item.model,
                    modelName: item.name
                }
            })
            const parsed = parseQueryToDomain(this.state.query, tables)
            if (!parsed.error) {
                this.state.domains = parsed.domains
                this.state.domainNoEdit = false
            } else {
                this.state.domainNoEdit = true
            }
        }
    }

    addModel(model) {
        this.state.domains.push({ table: model.table, model: model.model, modelName: model.name, domain: "[]" })
    }

    onModelSelect(ev) {
        const index = ev.target.value;
        if (index !== "") {
            const model = this.resModels[index];
            if (model) {
                this.addModel(model);
            }
            ev.target.value = "";
        }
    }

    /**
     * Turn the selected domains into one SQL condition.
     *
     * Each model's domain is in Odoo prefix notation, so "|" / "&" / "!" are
     * honoured: a date range (>= start AND <= end) or a "Match all" group has to
     * stay an AND. Leaves with no operator in front are ANDed, as in Odoo.
     * Different models are still combined with OR.
     */
    getOrWhereClause(domains) {
        const parts = [];
        let isValidDomain = domains.length;
        for (const rec of domains) {
            const items = JSON.parse(rec.domain.replace(/\(/g, '[').replace(/\)/g, ']').replace(/True/g, 'true').replace(/False/g, 'false'));
            const model = this.props.models.find(item => item.model === rec.model)
            const leafCount = items.filter(item => !["|", "&", "!"].includes(item)).length;
            if (isValidDomain) {
                isValidDomain = leafCount
            }
            const state = { pos: 0, valid: true };
            const nodes = [];
            while (state.pos < items.length) {
                nodes.push(this._domainNodeToSql(items, state, model));
            }
            if (!state.valid) {
                isValidDomain = false;
            }
            const sql = nodes.filter(Boolean);
            if (sql.length) {
                parts.push(sql.length > 1 ? `(${sql.join(' AND ')})` : sql[0]);
            }
        }
        return [parts.join(' OR '), isValidDomain]
    }

    /** Read one domain node (a leaf or an operator and its operands) from items[state.pos]. */
    _domainNodeToSql(items, state, model) {
        const item = items[state.pos++];
        if (item === "|" || item === "&") {
            const left = this._domainNodeToSql(items, state, model);
            const right = this._domainNodeToSql(items, state, model);
            const sql = [left, right].filter(Boolean);
            if (sql.length < 2) {
                return sql[0] || "";
            }
            return `(${sql.join(item === "|" ? " OR " : " AND ")})`;
        }
        if (item === "!") {
            const operand = this._domainNodeToSql(items, state, model);
            return operand ? `NOT (${operand})` : "";
        }
        if (!Array.isArray(item)) {
            state.valid = false;
            return "";
        }
        const [lhs, opr, rhs] = item;
        // Check if this is a virtual preset field
        const virtualField = (this.props.fields || []).find(f => f.name === lhs && f.is_preset);

        let fieldExpr;
        let fieldType;

        if (virtualField) {
            fieldExpr = `(${virtualField.raw_formula})`;
            fieldType = virtualField.type;
        } else {
            const field = model.fields[lhs];
            fieldExpr = `${model.table}.${lhs}`;
            fieldType = field.type;
        }

        const [, groupRhs, isvalid] = getPsqlOperatorsAndValues({
            type: fieldType,
            operator: opr,
            value: rhs
        });
        if (!isvalid) {
            state.valid = false;
        }

        // Replace {field} placeholder for period operators that reference field twice
        const resolvedRhs = groupRhs.replace(/\{field\}/g, fieldExpr);
        return `${fieldExpr} ${resolvedRhs}`;
    }

    get warnClass() {
        return this.state.showWarn ? this.state.name.length ? "" : "cy_analytics_sheet_show_danger_input" : ""
    }

    handleSaveFilter() {
        if (!this.state.name.length) {
            this.root().querySelector(".cy_analytics_sheet_filter_name_input").focus();
            this.state.showWarn = true
            setTimeout(() => {
                if (owl.status(this) !== "destroyed") {
                    this.state.showWarn = false
                }
            }, 5000)
            return
        }
        const [query, isValidDomain] = this.getOrWhereClause(this.state.domains)
        if (!isValidDomain) {
            this.state.domainWarn = true
            return;
        } else {
            this.state.domainWarn = false
        }
        this.state.query = query
        const data = this.props.where.id ? {
            ...this.props.where,
            domain: this.state.query,
            domain_py_expression: this.state.domains,
        } : {
            id: new Date().toISOString(), //Temp id
            active: this.props.where.active || true,
            domain: this.state.query,
            name: this.state.name,
            domain_py_expression: this.state.domains,
        }
        data.isEdit = this.props.isEdit
        this.props.confirm(data)
        this.props.close()
    }

    get resModels() {
        const stateModels = new Set(this.state.domains.map(item => item.model));
        return this.props.models.filter(model => !stateModels.has(model.model));
    }


    getDomainSelectorProps(model) {
        return {
            readonly: false,
            isDebugMode: false,
            resModel: model.model,
            modelName: model.modelName,
            defaultConnector: "|",
            domain: model.domain,
            handleDeleteDomain: this.handleDeleteDomain.bind(this),
            update: (domain) => {
                model.domain = domain;
                const [query, isValidDomain] = this.getOrWhereClause(this.state.domains)
                this.state.domainWarn = !isValidDomain
            }
        };
    }
    handleDeleteDomain(model) {
        this.state.domains = this.state.domains.filter(item => item.model !== model)
    }
}