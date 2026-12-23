/** @odoo-module **/
import { proxy, signal, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { SheetFilterDomain } from "@cyllo_analytics/js/sheet_filter/sheetFilterDomain";
import { generateSqlAlias } from "@cyllo_analytics/js/utils";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { user } from "@web/core/user";
import { _t } from "@web/core/l10n/translation";
import { RenameDialog } from "@cyllo_analytics/js/rename_dialog";
import { useLayoutEffect } from "@web/owl2/utils";

const {Component, onWillStart} = owl;

const AGG_OPTIONS = ['', 'SUM', 'COUNT', 'AVG', 'MIN', 'MAX'];
// What an Aggregated calculation uses when the user has not picked a function.
const DEFAULT_AGGREGATE = 'SUM';

// ── Shared helpers ────────────────────────────────────────────────────────
// Used by the dialog's Apply and by the sheet when a preset template is
// dropped (applied directly, without the dialog), so both build the measure
// the same way.

/** Numeric, non-preset fields, one per column: what a variable can map to. */
export function measureFieldsOf(fields) {
    const seen = new Set();
    return (fields || []).filter(f => {
        if (!['float', 'integer', 'monetary'].includes(f.field_type) || f.isPreset) return false;
        if (seen.has(f.column)) return false;
        seen.add(f.column);
        return true;
    });
}

/**
 * Field / aggregate checks on the variables. Returns null when valid, else
 * { error, missingAggs }.
 */
export function validateVariableConfigs(calculationType, variables, variableConfigs) {
    for (const v of variables) {
        const cfg = variableConfigs[v.name];
        if (!cfg || !cfg.column) {
            return { error: `Please select a field for variable "{${v.name}}".`, missingAggs: [] };
        }
    }
    if (calculationType === 'aggregate') {
        const hasAggregated = variables.some(v => variableConfigs[v.name]?.aggregate);
        if (hasAggregated) {
            const missingAggs = variables.filter(v => !variableConfigs[v.name]?.aggregate);
            if (missingAggs.length > 0) {
                const names = missingAggs.map(v => `{${v.name}}`).join(', ');
                return {
                    error: `When using aggregated functions, all variables must have an aggregation function. Variable(s) ${names} are missing one.`,
                    missingAggs: missingAggs.map(v => v.name),
                };
            }
        }
    }
    return null;
}

/** Everything Apply checks. Returns null when valid, else { error, missingAggs }. */
export function validatePresetInputs({ fieldName, rawFormula, calculationType, variables, variableConfigs }) {
    if (!fieldName) {
        return { error: 'Please provide a field name.', missingAggs: [] };
    }
    const sanitized = fieldName
        .toLowerCase()
        .replace(/[^a-z0-9_]/g, '_')
        .replace(/_+/g, '_')
        .replace(/^_+|_+$/g, '');
    if (!sanitized || /^[0-9]/.test(sanitized)) {
        return { error: 'Field name must contain letters and cannot be only numbers or symbols.', missingAggs: [] };
    }
    if (!rawFormula) {
        return { error: 'No formula defined.', missingAggs: [] };
    }
    return validateVariableConfigs(calculationType, variables, variableConfigs);
}

function parseJsonList(value) {
    try {
        const parsed = typeof value === 'string' ? JSON.parse(value || '[]') : value;
        return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
        return [];
    }
}

/** A saved preset template (calculation.preset.template) as Apply inputs. */
export function presetInputsFromTemplate(template) {
    const rawFormula = template.formula || '';
    const calculationType = template.calculation_type || 'aggregate';
    const labels = {};
    for (const v of parseJsonList(template.variables)) {
        if (v && v.name) labels[v.name] = v.label || v.name;
    }
    const saved = {};
    for (const cfg of parseJsonList(template.variable_configs)) {
        if (cfg && cfg.name) saved[cfg.name] = cfg;
    }
    const names = [...new Set((rawFormula.match(/\{([^}]+)\}/g) || []).map(m => m.slice(1, -1)))];
    const variables = names.map(name => ({ name, label: labels[name] || name }));
    const variableConfigs = {};
    for (const { name } of variables) {
        const cfg = saved[name] || {};
        variableConfigs[name] = {
            name,
            column: cfg.original_column || cfg.column || '',
            aggregate: calculationType === 'aggregate'
                ? ('aggregate' in cfg ? (cfg.aggregate || '') : DEFAULT_AGGREGATE) : '',
            filter_domain: cfg.filter_domain || '',
            filter_domain_py: cfg.filter_domain_py || [],
            filter_name: cfg.filter_name || '',
        };
    }
    return {
        rawFormula,
        fieldName: template.field_name || template.name || '',
        calculationType,
        variables,
        variableConfigs,
        presetId: template.preset_id || false,
    };
}

function extractTables(varConfigList) {
    const tables = new Set();
    for (const vc of varConfigList) {
        if (vc.column && vc.column.includes('.')) {
            tables.add(vc.column.split('.')[0]);
        }
    }
    return Array.from(tables).join(', ');
}

/**
 * Build the measure object for a configured preset: currency conversion for
 * monetary fields, SQL translation on the server, alias. Throws on RPC error.
 */
export async function buildPresetMeasure({
    orm, fields, rawFormula, fieldName, calculationType, variables, variableConfigs, presetId,
}) {
    const companyId = user.activeCompany?.id;
    const alias = generateSqlAlias(fieldName, true);
    let hasMonetary = false;

    const varConfigList = variables.map(v => {
        const cfg = variableConfigs[v.name];
        const field = (fields || []).find(f => f.column === cfg.column);
        let colExpr = cfg.column;

        if (field?.field_type === 'monetary') {
            hasMonetary = true;
            const modelName = cfg.column.split(".")[0];
            const currency_rate = `COALESCE((
                    SELECT rate FROM res_currency_rate
                    WHERE currency_id = ${modelName}.currency_id
                    AND company_id = ${companyId}
                    ORDER BY name DESC
                    LIMIT 1
                ), 1) * COALESCE((
                    SELECT rate
                    FROM res_currency_rate
                    WHERE currency_id = {selectedCurrency}
                    AND company_id = ${companyId}
                    ORDER BY name DESC
                    LIMIT 1
                ), 1)`;
            colExpr = `ROUND(${cfg.column} / ${currency_rate}, 2)`;
        }

        return {
            name: v.name,
            column: colExpr,
            aggregate: cfg.aggregate,
            filter_domain: cfg.filter_domain,
            filter_domain_py: cfg.filter_domain_py,
            filter_name: cfg.filter_name,
            original_column: cfg.column, // Keep track of the actual column
        };
    });

    let columnExpr;
    if (varConfigList.length) {
        columnExpr = await orm.call(
            "calculation.preset",
            "translate_to_sql_advanced",
            [rawFormula, varConfigList, extractTables(varConfigList), calculationType]
        );
    } else {
        const bindings = {};
        for (const v of variables) {
            bindings[v.name] = variableConfigs[v.name].column;
        }
        columnExpr = await orm.call("calculation.preset", "translate_to_sql", [rawFormula, bindings]);
    }

    return {
        type: 'measure',
        isPreset: true,
        rawFormula,
        calculation_type: calculationType,
        aggregate_func: false,
        variables: JSON.stringify(variables.map(v => ({
            ...v,
            selection: variableConfigs[v.name].column,
        }))),
        variable_configs: JSON.stringify(varConfigList),
        value: fieldName,
        original_label: fieldName,
        alias,
        column: columnExpr,
        query: `${columnExpr} AS ${alias}`,
        preset_id: presetId || false,
        monetaryInBase: hasMonetary ? columnExpr : false,
    };
}

export class PresetApplyDialog extends Component {
    props = useProps();
    static template = "PresetApplyDialog";
    static components = { Dialog, AutoComplete };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialogService = useService("dialog");


        const dedupeByColumn = (arr) => {
            const seen = new Set();
            return arr.filter(f => {
                if (seen.has(f.column)) return false;
                seen.add(f.column);
                return true;
            });
        };
        this.measureFields = measureFieldsOf(this.props.fields);
        this.allFields = dedupeByColumn((this.props.fields || []).filter(f => !f.isPreset));

        // A preset template (props.template) seeds the dialog exactly like
        // editing an existing measure does: formula, method, field name and
        // the per-variable field / aggregate / filter all come pre-filled.
        const template = this.props.template;
        const edit = this.props.editMeasure || (template ? this._templateToEdit(template) : null);

        this.state = proxy({
            viewMode: edit ? 'apply' : (this.props.initialMode || 'apply'),
            presets: [],
            selectedPresetId: edit ? (edit.preset_id || 'custom') : '',
            selectedPresetLabel: '',
            rawFormula: edit ? (edit.rawFormula || '') : '',
            variables: [],
            variableConfigs: {},   // { varName: { column, aggregate, filter_domain, filter_domain_py, filter_name } }
            fieldName: edit ? (edit.value || edit.original_label || '') : '',
            calculationType: edit ? (edit.calculation_type || 'aggregate') : 'aggregate',
            showFormula: true,
            error: '',
            missingAggs: [],
            templateName: template ? (template.name || '') : '',
            templateNotice: '',
        });

        this.errorRef = signal.ref();

        useLayoutEffect(
            () => {
                if (this.state.error && this.errorRef()) {
                    this.errorRef().scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                }
            },
            () => [this.state.error]
        );

        onWillStart(async () => {
            const presets = await this.orm.call(
                "calculation.preset", "get_all_presets", [this.props.sheet_id || false]
            );
            this.state.presets = presets;

            if (edit) {
                this._loadEditMeasure(edit);
                if (template) {
                    this._dropUnavailableColumns();
                }
                if (this.state.selectedPresetId === 'custom') {
                    this.state.selectedPresetLabel = '-- Custom / Edited Formula --';
                } else if (this.state.selectedPresetId) {
                    const preset = this.state.presets.find(p => String(p.id) === String(this.state.selectedPresetId));
                    if (preset) {
                        this.state.selectedPresetLabel = preset.name;
                    }
                }
            }
        });
    }

    // ── Preset templates ─────────────────────────────────────────────────
    /** True when the dialog edits a saved template instead of applying one. */
    get isTemplateEdit() {
        return !!this.props.template && this.props.templateMode === 'edit';
    }

    _templateToEdit(template) {
        return {
            preset_id: template.preset_id ? String(template.preset_id) : undefined,
            rawFormula: template.formula || '',
            value: template.field_name || '',
            calculation_type: template.calculation_type || 'aggregate',
            variables: template.variables || '[]',
            variable_configs: template.variable_configs || '[]',
        };
    }

    /**
     * A template may point at fields of a table this sheet does not have.
     * Such a variable is left empty (with its filter, which would reference
     * the same table) rather than kept, since the SQL could not run here.
     */
    _dropUnavailableColumns() {
        const available = new Set(this.measureFields.map(f => f.column));
        const missingTables = new Set();
        for (const v of this.state.variables) {
            const cfg = this.state.variableConfigs[v.name];
            if (cfg && cfg.column && !available.has(cfg.column)) {
                missingTables.add(cfg.column.split('.')[0]);
                cfg.column = '';
                cfg.filter_domain = '';
                cfg.filter_domain_py = [];
                cfg.filter_name = '';
            }
        }
        if (missingTables.size) {
            this.state.templateNotice = _t(
                "Some fields of this template come from table(s) not on this sheet (%s), so those variables were left empty. Add the table under Setup, or pick another field.",
                [...missingTables].join(', ')
            );
        }
    }

    /**
     * Every variable needs a field and, for an Aggregated calculation, an
     * aggregate. Shared by Apply and the template save so both refuse the
     * same half-filled states. Returns false (with state.error set) on failure.
     */
    _validateVariables() {
        const { calculationType, variables, variableConfigs } = this.state;
        const invalid = validateVariableConfigs(calculationType, variables, variableConfigs);
        if (invalid) {
            this.state.error = invalid.error;
            this.state.missingAggs = invalid.missingAggs;
            return false;
        }
        return true;
    }

    /** The current configuration as save_template values, or null if invalid. */
    _templatePayload() {
        const { rawFormula, calculationType, variables, variableConfigs } = this.state;
        if (!rawFormula) {
            this.state.error = 'No formula defined.';
            return null;
        }
        if (!this._validateVariables()) {
            return null;
        }
        const presetId = this.state.selectedPresetId && this.state.selectedPresetId !== 'custom'
            ? parseInt(this.state.selectedPresetId) : false;
        return {
            formula: rawFormula,
            calculation_type: calculationType,
            field_name: this.state.fieldName || '',
            preset_id: presetId,
            variables: JSON.stringify(variables.map(v => ({ name: v.name, label: v.label || v.name }))),
            variable_configs: JSON.stringify(variables.map(v => {
                const cfg = variableConfigs[v.name];
                return {
                    name: v.name,
                    column: cfg.column,
                    aggregate: cfg.aggregate || '',
                    filter_domain: cfg.filter_domain || '',
                    filter_domain_py: cfg.filter_domain_py || [],
                    filter_name: cfg.filter_name || '',
                };
            })),
        };
    }

    async _saveTemplate(vals) {
        const templateId = await this.orm.call(
            "calculation.preset.template", "save_template", [vals]
        );
        this.env.bus.trigger("CY:PRESET_TEMPLATES_CHANGED");
        return templateId;
    }

    /** Footer button: "Save as Template" (new) or "Save Template" (edit). */
    async onClickSaveTemplate() {
        this.state.error = '';
        this.state.missingAggs = [];
        const payload = this._templatePayload();
        if (!payload) {
            return;
        }

        if (this.isTemplateEdit) {
            const name = (this.state.templateName || '').trim();
            if (!name) {
                this.state.error = 'Please provide a template name.';
                return;
            }
            try {
                await this._saveTemplate({ ...payload, id: this.props.template.id, name });
                this.notification.add(_t("Template updated."), { type: "success" });
                this.props.close();
            } catch (e) {
                this.state.error = e.data?.message || e.message || 'Failed to save template.';
            }
            return;
        }

        this.dialogService.add(RenameDialog, {
            title: _t("Save as Template"),
            name: this.state.fieldName || this.state.selectedPresetLabel || '',
            confirmLabel: _t("Save"),
            cancelLabel: _t("Cancel"),
            onConfirm: async (name) => {
                try {
                    await this._saveTemplate({ ...payload, name });
                    this.notification.add(
                        _t('Template "%s" saved. Find it under Preset Templates.', name),
                        { type: "success" }
                    );
                } catch (e) {
                    this.state.error = e.data?.message || e.message || 'Failed to save template.';
                }
            },
        });
    }

    // ── Constants exposed to template ────────────────────────────────────
    get aggOptions() { return AGG_OPTIONS; }
    get measureFieldOptions() { return this.measureFields; }

    get presetSources() {
        return [
            {
                options: (searchValue) => {
                    const search = (searchValue || "").toLowerCase();
                    const options = this.state.presets
                        .filter((p) => p.name.toLowerCase().includes(search))
                        .map((p) => ({
                            label: p.name,
                            value: String(p.id),
                            data: { isSelected: this.state.selectedPresetId === String(p.id) },
                            // 19's AutoComplete declares no onSelect PROP; the callback
                            // belongs on each option (see core's ModelSelector).
                            onSelect: () =>
                                this.onPresetSelect({ value: String(p.id), label: p.name }),
                        }));

                    if (this.state.selectedPresetId === 'custom' || this.props.editMeasure) {
                        if ("-- custom / edited formula --".includes(search)) {
                            options.unshift({
                                label: 'Custom/Edited Formula',
                                value: 'custom',
                                data: { isSelected: this.state.selectedPresetId === 'custom' },
                                onSelect: () => this.onPresetSelect({
                                    value: 'custom', label: 'Custom/Edited Formula',
                                }),
                            });
                        }
                    }
                    return options;
                },
                optionSlot: "presetOption",
            },
        ];
    }

    // ── Load from edit measure ───────────────────────────────────────────
    _loadEditMeasure(edit) {
        const formula = edit.rawFormula || '';
        this.state.rawFormula = formula;
        this.state.calculationType = edit.calculation_type || 'aggregate';
        this._parseVariables(formula);

        // Restore variable configs if available
        let savedConfigs = {};
        if (edit.variable_configs) {
            try {
                const parsed = typeof edit.variable_configs === 'string'
                    ? JSON.parse(edit.variable_configs) : edit.variable_configs;
                if (Array.isArray(parsed)) {
                    parsed.forEach(vc => { savedConfigs[vc.name] = vc; });
                }
            } catch (_) { /* ignore parse errors */ }
        }

        // Also restore from legacy variables if no variable_configs
        if (!Object.keys(savedConfigs).length && edit.variables) {
            try {
                const vars = typeof edit.variables === 'string'
                    ? JSON.parse(edit.variables) : edit.variables;
                if (Array.isArray(vars)) {
                    vars.forEach(v => {
                        savedConfigs[v.name] = {
                            name: v.name,
                            column: v.selection || '',
                            // Legacy measures stored no per-variable function.
                            aggregate: this.state.calculationType === 'aggregate'
                                ? DEFAULT_AGGREGATE : '',
                            filter_domain: '',
                            filter_domain_py: [],
                            filter_name: '',
                        };
                    });
                }
            } catch (_) { /* ignore */ }
        }

        // Merge saved configs into state
        for (const v of this.state.variables) {
            if (savedConfigs[v.name]) {
                const config = { ...this._emptyVarConfig(v.name), ...savedConfigs[v.name] };
                // Ensure we use the clean field name for the dropdown selector
                if (config.original_column) {
                    config.column = config.original_column;
                }
                this.state.variableConfigs[v.name] = config;
            }
        }
    }

    // ── Parse variables from formula ─────────────────────────────────────
    _parseVariables(formula) {
        const matches = formula.match(/\{([^}]+)\}/g) || [];
        const seen = new Set();
        const vars = [];
        for (const m of matches) {
            const name = m.slice(1, -1);
            if (!seen.has(name)) {
                seen.add(name);
                vars.push({ name, label: name });
            }
        }
        this.state.variables = vars;
        this._ensureVarConfigs();
    }

    /** Give every variable currently on show a config, defaults included. */
    _ensureVarConfigs() {
        for (const v of this.state.variables) {
            if (!this.state.variableConfigs[v.name]) {
                this.state.variableConfigs[v.name] = this._emptyVarConfig(v.name);
            }
        }
    }

    _emptyVarConfig(name) {
        return {
            name,
            column: '',
            // An Aggregated calculation needs a function per variable, so it
            // starts on SUM. Leaving it empty is what put the dialog in the
            // contradictory state of "Aggregated" with every variable on None.
            aggregate: this.state.calculationType === 'aggregate' ? DEFAULT_AGGREGATE : '',
            filter_domain: '',         // SQL WHERE string
            filter_domain_py: [],      // structured domain expressions
            filter_name: '',           // display name for the filter
        };
    }

    // ── Event handlers ──────────────────────────────────────────────────
    onPresetSelect(selected) {
        const val = selected.value;
        const label = selected.label;
        this.state.selectedPresetId = val;
        this.state.selectedPresetLabel = label;
        this._applyPreset(val);
    }

    _applyPreset(val) {
        this.state.error = '';

        if (val === 'custom' || !val) {
            this.state.rawFormula = '';
            this.state.variables = [];
            this.state.variableConfigs = {};
            this.state.calculationType = 'aggregate';
            return;
        }

        const preset = this.state.presets.find(p => String(p.id) === val);
        if (preset) {
            this.state.rawFormula = preset.formula || '';
            this.state.calculationType = preset.calculation_type || 'aggregate';
            this._parseVariables(preset.formula || '');

            try {
                const pVars = typeof preset.variables === 'string'
                    ? JSON.parse(preset.variables) : (preset.variables || []);
                if (Array.isArray(pVars)) {
                    this.state.variables = pVars.map(pv => ({
                        name: pv.name,
                        label: pv.label || pv.name,
                    }));
                    // This list can differ from the one parsed out of the
                    // formula, so the configs are topped up against it.
                    this._ensureVarConfigs();
                }
            } catch (_) { /* ignore */ }

            // Seed the per-variable defaults once the final variable list is
            // known — configs kept from a previously selected preset would
            // otherwise keep whatever function that one left behind.
            this.setCalculationType(this.state.calculationType);
        }
    }

    onFormulaChange() {
        this._parseVariables(this.state.rawFormula);
    }

    switchToCreate() {
        this.state.viewMode = 'create';
        this.state.rawFormula = '';
        this.state.variables = [];
        this.state.variableConfigs = {};
        this.state.fieldName = '';
        this.state.calculationType = 'aggregate';
        this.state.selectedPresetId = '';
        this.state.selectedPresetLabel = '';
        this.state.error = '';
    }

    switchToApply() {
        this.state.viewMode = 'apply';
        this.state.rawFormula = '';
        this.state.variables = [];
        this.state.variableConfigs = {};
        this.state.fieldName = '';
        this.state.calculationType = 'aggregate';
        this.state.selectedPresetId = '';
        this.state.selectedPresetLabel = '';
        this.state.error = '';
    }

    // ── Variable config setters ──────────────────────────────────────────
    setVarColumn(varName, ev) {
        this.state.variableConfigs[varName].column = ev.target.value;
    }

    /**
     * Switch between Row-level and Aggregated, keeping the variable rows
     * consistent with the card that is selected.
     */
    setCalculationType(type) {
        this.state.calculationType = type;
        if (type === 'aggregate') {
            // Aggregated with every variable on None aggregates nothing, and
            // onApply() rejects a half-filled set anyway — so start them all on
            // the default rather than on an invalid state.
            for (const v of this.state.variables) {
                const cfg = this.state.variableConfigs[v.name];
                if (cfg && !cfg.aggregate) {
                    cfg.aggregate = DEFAULT_AGGREGATE;
                }
            }
        } else {
            // Row-level evaluates per record. The aggregate selectors are
            // hidden in this mode, so anything left behind would be invisible
            // here and still sent to translate_to_sql_advanced.
            for (const v of this.state.variables) {
                const cfg = this.state.variableConfigs[v.name];
                if (cfg) {
                    cfg.aggregate = '';
                }
            }
            this.state.missingAggs = [];
        }
    }

    setVarAggregate(varName, agg) {
        if (!agg) {
            // Picking None says this is not an aggregated calculation, so the
            // method follows the choice instead of leaving "Aggregated"
            // selected with nothing to aggregate by.
            this.setCalculationType('row');
            return;
        }
        this.state.variableConfigs[varName].aggregate = agg;
        if (this.state.missingAggs) {
            this.state.missingAggs = this.state.missingAggs.filter(name => name !== varName);
        }
    }

    getVarLabel(varName) {
        const col = this.state.variableConfigs[varName]?.column;
        if (!col) return '';
        const field = this.measureFields.find(f => f.column === col);
        return field ? field.label : '';
    }

    variableSources(varName) {
        return [
            {
                options: (searchValue) => {
                    const search = (searchValue || "").toLowerCase();
                    return this.measureFields
                        .filter((f) => f.label.toLowerCase().includes(search))
                        .map((f) => ({
                            label: f.label,
                            value: f.column,
                            data: { isSelected: this.state.variableConfigs[varName]?.column === f.column },
                            onSelect: () =>
                                this.onVarSelect(varName, { value: f.column, label: f.label }),
                        }));
                },

                optionSlot: "presetOption",
            },
        ];
    }

    onVarSelect(varName, selected) {
        this.state.variableConfigs[varName].column = selected.value;
    }

    // ── Open the sheet filter dialog for a variable ──────────────────────
    openFilterDialog(varName) {
        const cfg = this.state.variableConfigs[varName];
        const where = {
            name: cfg.filter_name || `Filter for ${varName}`,
            domain: cfg.filter_domain || '',
            domain_py_expression: cfg.filter_domain_py || [],
            active: true,
        };

        this.dialogService.add(SheetFilterDomain, {
            confirm: (data) => {
                this.state.variableConfigs[varName].filter_domain = data.domain || '';
                this.state.variableConfigs[varName].filter_domain_py = data.domain_py_expression || [];
                this.state.variableConfigs[varName].filter_name = data.name || '';
            },
            models: this.props.models || [],
            fields: this.props.fields || [],
            where,
            isEdit: !!cfg.filter_domain,
        });
    }

    clearFilter(varName) {
        this.state.variableConfigs[varName].filter_domain = '';
        this.state.variableConfigs[varName].filter_domain_py = [];
        this.state.variableConfigs[varName].filter_name = '';
    }

    // ── Apply preset ────────────────────────────────────────────────────
    async onApply() {
        this.state.missingAggs = [];
        const { rawFormula, fieldName, calculationType, variables, variableConfigs } = this.state;

        const invalid = validatePresetInputs({ fieldName, rawFormula, calculationType, variables, variableConfigs });
        if (invalid) {
            this.state.error = invalid.error;
            this.state.missingAggs = invalid.missingAggs;
            return;
        }

        try {
            const presetId = this.state.selectedPresetId && this.state.selectedPresetId !== 'custom'
                ? parseInt(this.state.selectedPresetId) : false;
            const measureObj = await buildPresetMeasure({
                orm: this.orm,
                fields: this.props.fields,
                rawFormula, fieldName, calculationType, variables, variableConfigs, presetId,
            });

            if (this.props.editMeasure?.id || this.props.editMeasure?.alias) {
                measureObj.id = this.props.editMeasure.id;
                measureObj.alias = this.props.editMeasure.alias || measureObj.alias;
                measureObj.oldAlias = this.props.editMeasure.alias;
                measureObj.query = `${measureObj.column} AS ${measureObj.alias}`;
            }

            this.props.onApply(measureObj);
            this.props.close();
        } catch (e) {
            this.state.error = e.data?.message || e.message || 'An error occurred.';
        }
    }

    // ── Save new template ───────────────────────────────────────────────
    async onSaveAsTemplate() {
        const { rawFormula, fieldName, calculationType } = this.state;

        if (!fieldName) {
            this.state.error = 'Please provide a template name.';
            return;
        }
        if (/^\d/.test(fieldName)) {
            this.state.error = 'Template name cannot start with or be a numeric value.';
            return;
        }
        if (!rawFormula) {
            this.state.error = 'Formula is required.';
            return;
        }

        if (calculationType === 'aggregate') {
            const aggPattern = /\b(SUM|COUNT|AVG|MIN|MAX)\s*\(/i;
            if (aggPattern.test(rawFormula)) {
                this.state.error = 'For Aggregated type, do not write aggregate functions (SUM, COUNT, etc.) in the formula. Use only placeholders like {variable}. You will select the aggregate function per-variable during application.';
                return;
            }
        }

        try {
            const vars = this.state.variables.map(v => ({ name: v.name, label: v.label || v.name }));
            const savedName = fieldName;
            const savedPresetId = await this.orm.call("calculation.preset", "save_preset", [{
                name: fieldName,
                formula: rawFormula,
                variables: JSON.stringify(vars),
                calculation_type: calculationType,
                sheet_id: false,
            }]);

            this.state.presets = await this.orm.call(
                "calculation.preset", "get_all_presets", [this.props.sheet_id || false]
            );

            // Switch to apply mode with the newly saved preset auto-selected,
            // but clear fieldName so the template name doesn't default as the field name
            this.state.viewMode = 'apply';
            this.state.fieldName = '';
            this.state.error = '';
            const newPreset = this.state.presets.find(p => p.id === savedPresetId);
            if (newPreset) {
                this.state.selectedPresetId = String(newPreset.id);
                this.state.selectedPresetLabel = newPreset.name;
                this._applyPreset(String(newPreset.id));
            } else {
                this.state.selectedPresetId = '';
                this.state.selectedPresetLabel = '';
            }

            this.notification.add(_t("Preset saved successfully!"), { type: "success" });
            this.env.bus.trigger("CY:PRESET_SAVED");
        } catch (e) {
            this.state.error = e.data?.message || e.message || 'Failed to save preset.';
        }
    }

    onCancel() {
        this.props.close();
    }
}
