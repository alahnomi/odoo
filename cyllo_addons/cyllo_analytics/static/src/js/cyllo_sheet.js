/** @odoo-module **/
import { proxy, signal, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService, useBus } from "@web/core/utils/hooks";
import { ModelViewer } from "./model_viewer";
import { useLayoutEffect } from "@web/owl2/utils";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { Many2One } from "@web/views/fields/many2one/many2one";
import { TagsList } from "@web/core/tags_list/tags_list";
import { BadgeTag } from "@web/core/tags_list/badge_tag";
import { DragItem, DropZone } from "./drag_n_drop"
import { GraphTile } from "@cyllo_analytics/js/presentation/components/graph_tile";
import { SQLEditor } from "./editor/SQLEditor";
import { browser } from "@web/core/browser/browser";
import { useSaveContext } from "@cyllo_analytics/js/useSaveContext";
import { SQLQueryParser } from "./query/query_manager"
import { FieldAutoComplete } from "@cyllo_analytics/js/sheet_filter/field_auto_complete"
import { FieldAutoCompleteGlobal } from "@cyllo_analytics/js/sheet_filter/field_auto_complete_global"
import { KpiSheet } from "@cyllo_analytics/js/KpiSheet";
import { Table } from "@cyllo_analytics/js/table/table";
import { Number } from "@cyllo_analytics/js/fields/number";
import { DeleteDialog } from "./delete_dialog_box";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { SheetFilterDomain } from "./sheet_filter/sheetFilterDomain";
import {
    PresetApplyDialog,
    buildPresetMeasure,
    measureFieldsOf,
    presetInputsFromTemplate,
    validatePresetInputs,
} from "@cyllo_analytics/js/presets/preset_apply_dialog";
import { FieldTraversalDialog } from "./FieldTraversalDialog";
import { ExplainAnomalyModal } from "@cyllo_analytics/js/explain_anomaly/explain_anomaly_modal";
import { ExplainAIModal } from "@cyllo_analytics/js/explain_with_ai/explain_with_ai_modal";
import { generateSqlAlias } from "@cyllo_analytics/js/utils";
import { user } from "@web/core/user";
import { NO_COLOR_MAPPING_TYPES, ANOMALY_SUPPORTED_CHART_TYPES } from "@cyllo_analytics/js/chart_maker";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { useDebounced } from "@web/core/utils/timing";
import { loadHtml2canvas } from "@cyllo_analytics/js/lazy_libs";
const {Component, onWillStart, onWillDestroy, onMounted, markRaw, toRaw, computed} = owl

// Mirrors anomaly_utils.MIN_POINTS (models/anomaly_utils.py) — below this
// many rows, the backend refuses to score at all, so the toggle is hidden
// client-side too instead of letting the user turn it on only to be told no.
const MIN_ANOMALY_POINTS = 10;

// The field lists of the sidebar show at most this many fields at a time (the
// search box narrows them) and wait this long after a keystroke to filter.
const FIELD_LIST_LIMIT = 200;
const FIELD_SEARCH_DELAY = 150;


export class SheetDeleteDialog extends DeleteDialog {
    async _confirm() {
        if (typeof this.props.callBackAction === 'function') {
            this.props.callBackAction()
            this.props.close()
        } else {
            await this.orm.unlink(this.props.model, [this.props.id]);
            this.props.removeManually && this.props.removeManually()
            this.props.close()
            this.props.onConfirm()
        }

    }
}

class FieldList extends Component {
    props = useProps();
    setup() {
        // `search` follows the input; `query` is what the list is filtered by,
        // updated once typing pauses.
        this.state = proxy({
            search: '',
            query: '',
        })
        this.applySearch = useDebounced(() => {
            this.state.query = this.state.search
        }, FIELD_SEARCH_DELAY)
        // Template getters run with a derived `this`: keep their cache in an
        // object that is mutated, never in a property that is assigned.
        this._viewCache = { data: null, query: null, view: null }
        useLayoutEffect(() => {
            this.state.search = ""
            this.state.query = ""
        }, () => [this.props.data])
    }

    /**
     * The fields to render, filtered by the search and capped at
     * FIELD_LIST_LIMIT, each with a key that is stable across renders.
     * Recomputed only when the data or the query changes.
     */
    get view() {
        const data = this.props.data
        const query = this.state.query
        const cache = this._viewCache
        if (cache.view && cache.data === data && cache.query === query) {
            return cache.view
        }
        const search = query.toLowerCase()
        const matches = search
            ? data.filter(item => (item.label || '').toLowerCase().includes(search) || (item.name || '').toLowerCase().includes(search))
            : data
        const seen = new Set()
        const items = matches.slice(0, FIELD_LIST_LIMIT).map(field => {
            const base = `${field.column || (field.model?.table + '.' + field.name)}|${field.name}`
            let key = base
            for (let n = 1; seen.has(key); n++) {
                key = `${base}#${n}`
            }
            seen.add(key)
            return { key, field }
        })
        cache.data = data
        cache.query = query
        cache.view = { items, hidden: matches.length - items.length }
        return cache.view
    }
}

FieldList.template = "FieldList"
FieldList.components = { DragItem }

export class ChartNoteDialog extends Component {
    props = useProps();
    setup() {
        this.state = proxy({
            note: this.props.existingNote || ''
        });
    }

    _onSave() {
        this.props.onSave({
            note: this.state.note
        });
        this.props.close();
    }
}
ChartNoteDialog.template = "ChartNoteDialog";
ChartNoteDialog.components = { Dialog };

export class ColorMappingDialog extends Component {
    props = useProps();
    setup() {
        this.state = proxy({
            measure_alias: this.props.mapping.measure_alias || '',
            min_value: this.props.mapping.min_value ?? 0,
            max_value: this.props.mapping.max_value || '',
            color: this.props.mapping.color || '#344BD2',
            indicator: this.props.mapping.indicator || '',
        });
    }

    update(field, value) {
        this.state[field] = value;
        this.props.onUpdate(field, value);
    }
}
ColorMappingDialog.template = "ColorMappingDialog";
ColorMappingDialog.components = { Dialog };

export class CylloSheet extends Component {
    props = useProps();
    /** Class for creating a CylloSheet component. */
    setup() {
        const { id, saveManually, removeManually } = useSaveContext()
        this.id = id
        this.hasMonetary = false //multi
        this.isNewSheet = false;
        onWillDestroy(removeManually)
        this.sheet = signal.ref()
        this.saveManually = saveManually
        this.removeManually = removeManually
        this.model = 'dashboard.sheet'
        this.orm = useService("orm")
        this.dialog = useService("dialog")
        this.notification = useService("notification")
        this.avoid_fields = []
        this.action = useService("action")
        this.ChartData = proxy({ data: { data: [], type: 'bar', measures: [], dimension: [] }, generate: true })
        this.measures_field_types = ["float", "monetary", "integer"]
        this.avoid_field_types = ["many2many", "one2many"]
        this.unlinkList = {
            axis: [],
            tables: [],
            where: [],
            configs: [],
        }
        this.previewLimit = {
            is_enable: false,
            limit: 0
        }
        this.state = proxy({
            name: '',
            models: [],
            fields: [],
            limit: 0,
            query: '',
            need_save: false,
            false_linking: false,
            sheetTypes: [],
            chart: [],
            selectedType: [1, 'line'],
            configs: [],
            globalFilters: [],
            filterOptions: {},
            activeFilterGroup: null,
            filterModalPos: { top: 100, left: 300 },
            image: "",
            option: {},
            kpiValue: {},
            saveClicked: false,
            loading: true,
            savingMode: false,
            id: id,
            currency: false,
            isCustomSQL: false,
            allDbPresets: [],
            presetTemplates: [],
            themeColors: [],
            toggleQuery: false,
            anomalyLoading: false,
            anomalyMessage: false,
            // Live count of flagged points at the current sensitivity, shown
            // under the slider so dragging it visibly changes something.
            anomalyCount: 0,
            // Whether the current data has enough rows to score at all —
            // below MIN_ANOMALY_POINTS, the toggle itself is hidden in favor
            // of just the orange "not enough data" warning.
            anomalyDataSufficient: true,
            // Whether a real Cyllo AI config exists (vs only the IAP
            // fallback) — decides which dialog an anomaly click opens.
            aiConfigured: false,
            // Signature of the last saved/loaded config; compared against the live
            // configSignature to decide whether Save/Discard should be shown.
            savedSignature: null,
            // Bumped when a field is added to / replaced in state.fields in place
            // (the derived field lists are memoised on it, see _memo).
            fieldsVersion: 0,
            // Bumped when an input of configSignature changes, so that a render
            // which read the memoised signature runs again (see configSignature).
            signatureTick: 0,
        })

        this.query_data = proxy({
            dimension: [],
            measure: [],
            join: [],
            joinData: [],
            where: [],
            groupBy: [],
            orderBy: [],
            color_mappings: [],
            annotations: [],
            anomaly_detection_enabled: false,
            anomaly_sensitivity: 3.5,
            anomaly_color: '#DC2626',
            dimension_axis: 'x',
        })
        this.navState = proxy({
            allRecords: [],
            recordValue: 1
        })
        this._configLoaded = false
        this.hiddenFields = this._emptyHiddenFields()
        // Memoised derived values (see _memo) and the configSignature memo.
        // (Getters used by the template run with a derived `this`, so what they
        // keep is stored in objects that are mutated, not in assigned properties.)
        this._memos = {}
        this._style = { height: `100%`, width: `100%` }
        this._globalFilterFields = { fields: null, version: null, byKey: new Map() }
        this._signatureState = this.state
        this._signatureQuery = this.query_data
        this._signatureComputed = computed(() => {
            try {
                return this._computeConfigSignature();
            } catch (e) {
                return null;
            }
        })
        // generateChart bookkeeping: a request counter to drop stale responses,
        // plus the last rows / anomaly scores so that a change which does not
        // alter the query (annotation, anomaly toggle, sensitivity, chart type)
        // re-renders from what is already there instead of calling the server.
        this._chartRequestId = 0
        this._rowsCache = null
        this._anomalyCache = null
        this._globalFilterCache = null
        // `.bind` in a template creates a new function on every render, which
        // makes Owl re-render the child each time. Bind once instead.
        for (const name of [
            "setImage", "onChartPointClick", "onAnomalyPointClick", "onUpdate",
            "onEditPresetTemplate", "onDeletePresetTemplate", "setModel",
            "checkHasLink", "onQueryChange", "onOptionClick",
        ]) {
            this[name] = this[name].bind(this)
        }
        // Only needed when an anomaly point is clicked (onAnomalyPointClick), so it is
        // asked for then, once, instead of on every sheet-editor load.
        this._aiConfigured = null
        useBus(this.env.bus, "CY:UPDATE_UNLINKS", (ev) => {
            var { type, id } = ev.detail
            this.unlinkList[type].push(id)
        })
        useBus(this.env.bus, "CY:UPDATE_QUERY", (ev) => {
            this.state.false_linking = false
            var { type, data } = ev.detail

            if (['measure', 'dimension', 'axis', 'dimension_axis', 'where', 'groupBy', 'orderBy'].includes(type)) {
                this.state.isCustomSQL = false;
            }

            if (type === 'groupBy') {
                // Detect which date groupBy items were just removed
                const oldGroupBy = this.query_data.groupBy || []
                const removedDateItems = oldGroupBy.filter(
                    g => g.source_column && !data.some(n => n.source_column === g.source_column)
                )
                this.query_data[type] = data
                // Revert removed date dimensions back to their plain column query
                if (removedDateItems.length > 0) {
                    this.query_data.dimension = this.query_data.dimension.map(dim => {
                        const removed = removedDateItems.find(r => r.source_column === dim.column)
                        if (removed) {
                            const baseAlias = dim.column.replace('.', '_')
                            const cleanLabel = (dim.original_value || dim.value)
                                .replace(/^(Day|Month|Year)\s+of\s+/i, '').trim()
                            return {
                                ...dim,
                                alias: baseAlias,
                                query: `${dim.column} AS ${baseAlias}`,
                                value: cleanLabel,
                                original_value: cleanLabel,
                                DATE_GROUP: null,
                            }
                        }
                        return dim
                    })
                    // onWillUpdateProps always-sync will pick this up; CY:SYNC_CHILDREN as backup
                    this.env.bus.trigger("CY:SYNC_CHILDREN", {
                        targetType: 'dimension',
                        children: this.query_data.dimension,
                    })
                }

                // Update measure chip labels to reflect the effective aggregate
                // Presets are skipped — their aggregation is embedded in the formula already.
                const isNowGrouping = data.length > 0;
                const defaultAgg = 'SUM';
                this.query_data.measure = this.query_data.measure.map(m => {
                    // Skip presets and measures with explicit aggregate set by user
                    if (m.isPreset || m.rawFormula) return m;
                    if (m.aggregate_func && m.aggregate_func !== 'NONE') return m;
                    const baseLabel = m.original_label || m.value || m.alias || '';
                    if (isNowGrouping) {
                        return {
                            ...m,
                            original_label: m.original_label || baseLabel,
                            value: `${defaultAgg}(${m.original_label || baseLabel})`,
                        };
                    } else {
                        return {
                            ...m,
                            value: m.original_label || baseLabel,
                        };
                    }
                });
                // Sync updated measure labels back to the drop zone
                this.env.bus.trigger("CY:SYNC_CHILDREN", {
                    targetType: 'measure',
                    children: this.query_data.measure,
                });
            } else {
                this.query_data[type] = data
                if (["measure", "dimension"].includes(type)) {
                    this.query_data.measure = this.query_data.measure.filter(item => item.type == "measure")
                    this.query_data.dimension = this.query_data.dimension.filter(item => item.type == "dimension")

                    if (type === 'measure') {
                        const activeMeasures = new Set(this.query_data.measure.map(m => m.alias));
                        this.query_data.color_mappings.forEach(mapping => {
                            if (!activeMeasures.has(mapping.measure_alias)) {
                                mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                            }
                        });
                        if (this.ChartData.data && this.ChartData.data.color_mappings) {
                            this.ChartData.data.color_mappings = this.query_data.color_mappings;
                        }
                        if (this.query_data.annotations) {
                            this.query_data.annotations.forEach(mapping => {
                                if (!activeMeasures.has(mapping.measure_alias)) {
                                    mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                                }
                            });
                            if (this.ChartData.data && this.ChartData.data.annotations) {
                                this.ChartData.data.annotations = this.query_data.annotations;
                            }
                        }

                        // If any measure now has an explicit aggregate (triggering grouping),
                        // update the UI labels of all other measures without an explicit aggregate
                        // to show the default SUM() — matching what _applyMeasureAggregates does in SQL.
                        // Presets are skipped — their aggregation is embedded in the formula already.
                        const hasExplicitAgg = this.query_data.measure.some(
                            m => m.aggregate_func && m.aggregate_func !== 'NONE'
                        );
                        const isGroupingActive = hasExplicitAgg || this.query_data.groupBy.length > 0;
                        if (isGroupingActive) {
                            const defaultAgg = 'SUM';
                            let labelsChanged = false;
                            this.query_data.measure = this.query_data.measure.map(m => {
                                if (m.isPreset || m.rawFormula) return m;
                                if (m.aggregate_func && m.aggregate_func !== 'NONE') return m;
                                const baseLabel = m.original_label || m.value || m.alias || '';
                                const expectedLabel = `${defaultAgg}(${m.original_label || baseLabel})`;
                                if (m.value !== expectedLabel) {
                                    labelsChanged = true;
                                    return {
                                        ...m,
                                        original_label: m.original_label || baseLabel,
                                        value: expectedLabel,
                                    };
                                }
                                return m;
                            });
                            if (labelsChanged) {
                                this.env.bus.trigger("CY:SYNC_CHILDREN", {
                                    targetType: 'measure',
                                    children: this.query_data.measure,
                                });
                            }
                        } else {
                            // No grouping — revert any auto-labelled measures back to plain labels
                            let labelsChanged = false;
                            this.query_data.measure = this.query_data.measure.map(m => {
                                if (m.isPreset || m.rawFormula) return m;
                                if (m.aggregate_func && m.aggregate_func !== 'NONE') return m;
                                const base = m.original_label;
                                if (base && m.value !== base) {
                                    labelsChanged = true;
                                    return { ...m, value: base };
                                }
                                return m;
                            });
                            if (labelsChanged) {
                                this.env.bus.trigger("CY:SYNC_CHILDREN", {
                                    targetType: 'measure',
                                    children: this.query_data.measure,
                                });
                            }
                        }
                    }

                    // When dimension is removed, clean up any date groupBy tags for it
                    if (type === 'dimension') {
                        const activeColumns = new Set(this.query_data.dimension.map(d => d.column))
                        this.query_data.groupBy = this.query_data.groupBy.filter(
                            item => {
                                if (item.source_column && !activeColumns.has(item.source_column)) {
                                    if (item.id) {
                                        this.unlinkList.axis.push(item.id)
                                    }
                                    return false
                                }
                                return true
                            }
                        )
                    }
                }
            }
            this.genQuery()
        })
        // Add / replace a date group-by tag in the Group By zone
        useBus(this.env.bus, "CY:ADD_DATE_GROUPBY", (ev) => {
            const { groupByItem } = ev.detail
            let existingId = null
            // Remove any existing date_group entry for the same source column
            this.query_data.groupBy = this.query_data.groupBy.filter(
                item => {
                    const hasSameSource = item.source_column === groupByItem.source_column;
                    // Fallback for duplicates or older records missing source_column
                    const hasSameColumnSubstring = !item.source_column && item.column && typeof item.column === 'string' && item.column.includes(groupByItem.source_column) && /^TO_CHAR/i.test(item.column);

                    if (hasSameSource || hasSameColumnSubstring) {
                        if (item.id) {
                            if (!existingId) {
                                existingId = item.id; // Reuse the first matched ID to avoid creating a new DB record
                            } else {
                                this.unlinkList.axis.push(item.id); // If there are multiple, unlink the rest to clean up the DB
                            }
                        }
                        return false;
                    }
                    return true;
                }
            )
            if (existingId) {
                groupByItem.id = existingId;
            }
            this.query_data.groupBy.push(groupByItem)
            this.genQuery()
        })
        useBus(this.env.bus, "CY:REBUILD_PRESET", this._onRebuildPreset.bind(this));
        useBus(this.env.bus, "CY:RELATIONAL_FIELD_DROPPED", this.onRelationalFieldDropped.bind(this));

        useLayoutEffect(() => {
            (async () => {
                this.state.savingMode = false
                this.state.loading = true
                try {
                    let sheetRequest = null
                    if (!this._configLoaded) {
                        // The sheet record does not depend on the config: ask for both at once.
                        if (this.id) {
                            sheetRequest = this._fetchSheetData()
                            sheetRequest.catch(() => {})
                        }
                        await this._loadConfig()
                        this._configLoaded = true
                    }
                    await this._refreshSheet(sheetRequest)
                } finally {
                    requestAnimationFrame(() => {
                        if (this.state) {
                            this.state.loading = false
                        }
                    })
                }
            })()
        }, () => [this.id])

        this.onAddPreset = () => {
            this.dialog.add(PresetApplyDialog, {
                fields: this.state.fields || [],
                models: this.state.models || [],
                sheet_id: this.id,
                initialMode: 'create',
                onApply: (measureObj) => {
                    this.env.bus.trigger("CY:APPLY_PRESET", { measureObj });
                },
            });
        };

        useLayoutEffect(() => {
            this.calculateLimit()
            this.genQuery()
        },
            () => [...Object.keys(this.query_data), this.state.limit])
        useLayoutEffect(() => {
            this.calculateLimit()
            this.state.need_save = true
        },
            () => [this.state.selectedType[0]])
        useLayoutEffect(() => {
            this.generateChart()
        }, () => [this.state.previewQuery])
        // The presets and the preset templates are loaded once, with the config
        // (see _loadConfig); they do not depend on the tables of the sheet.
        useLayoutEffect((event) => {
            this.setTableSave()
        }, () => [this.state.models])
        useLayoutEffect(() => {
            this.state.need_save = (this.state.models.length > 0)
        }, () => [this.state.limit])

        useBus(this.env.bus, "CY:PRESET_TEMPLATES_CHANGED", () => this.loadPresetTemplates());

        useBus(this.env.bus, "CY:PRESET_SAVED", () => {
            this.orm.call("calculation.preset", "get_all_presets", [this.id || false]).then(presets => {
                this.state.allDbPresets = presets || [];
            });
        });
        // ── Preset apply handler ────────────────────────────────────────────
        useBus(this.env.bus, "CY:APPLY_PRESET", (ev) => {
            const { measureObj, type = 'measure' } = ev.detail;
            const alias = measureObj.alias;
            const oldAlias = measureObj.oldAlias;

            // Remove existing preset item if editing or if alias conflicts
            this.query_data[type] = this.query_data[type].filter(
                m => m.alias !== alias && (oldAlias ? m.alias !== oldAlias : true)
            );
            this.query_data[type].push(measureObj);

            if (type === 'measure') {
                let mappingUpdated = false;
                const activeMeasures = new Set(this.query_data.measure.map(m => m.alias));

                // 1. Explicit rename (if alias changed)
                if (oldAlias && oldAlias !== alias) {
                    this.query_data.color_mappings.forEach(mapping => {
                        if (mapping.measure_alias === oldAlias) {
                            mapping.measure_alias = alias;
                            mappingUpdated = true;
                        }
                    });
                }
                
                // 2. Fallback for orphaned mappings (e.g. creating new preset after deleting old measure)
                this.query_data.color_mappings.forEach(mapping => {
                    if (!activeMeasures.has(mapping.measure_alias)) {
                        mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                        mappingUpdated = true;
                    }
                });

                if (mappingUpdated && this.ChartData.data && this.ChartData.data.color_mappings) {
                    this.ChartData.data.color_mappings = this.query_data.color_mappings;
                }

                // Do the same for annotations
                if (this.query_data.annotations) {
                    let annotationUpdated = false;
                    
                    if (oldAlias && oldAlias !== alias) {
                        this.query_data.annotations.forEach(mapping => {
                            if (mapping.measure_alias === oldAlias) {
                                mapping.measure_alias = alias;
                                annotationUpdated = true;
                            }
                        });
                    }
                    
                    this.query_data.annotations.forEach(mapping => {
                        if (!activeMeasures.has(mapping.measure_alias)) {
                            mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                            annotationUpdated = true;
                        }
                    });

                    if (annotationUpdated && this.ChartData.data && this.ChartData.data.annotations) {
                        this.ChartData.data.annotations = this.query_data.annotations;
                    }
                }
            }

            // Update the available fields list so it stays in sync
            const fieldIndex = this.state.fields.findIndex(
                f => f.name === alias || (oldAlias && f.name === oldAlias)
            );
            const fieldData = {
                label: measureObj.value,
                name: measureObj.alias,
                column: measureObj.column,
                type: type,
                isPreset: true,
                rawFormula: measureObj.rawFormula,
                variables: measureObj.variables,
                variable_configs: measureObj.variable_configs,
                calculation_type: measureObj.calculation_type,
                aggregate_func: measureObj.aggregate_func,
                monetaryInBase: measureObj.monetaryInBase,
                preset_id: measureObj.preset_id,
                model: { name: 'Calculated' }
            };

            if (fieldIndex !== -1) {
                this.state.fields[fieldIndex] = fieldData;
            } else {
                this.state.fields.push(fieldData);
            }
            this._touchFields();

            this.env.bus.trigger("CY:SYNC_CHILDREN", { targetType: type, children: this.query_data[type] });
            this.genQuery();
            this.showMessage(_t('Formula for "%s" updated', measureObj.value), "success");
            this.orm.call("calculation.preset", "get_all_presets", [this.id || false]).then(presets => {
                this.state.allDbPresets = presets || [];
            });
        });

        useBus(this.env.bus, "CY:EDIT_PRESET_FORMULA", (ev) => {
            const { index, type } = ev.detail;
            const measureObj = this.query_data[type][index];
            this.dialog.add(PresetApplyDialog, {
                fields: this.state.fields || [],
                models: this.state.models || [],
                sheet_id: this.id,
                editMeasure: measureObj,
                onApply: (updatedMeasureObj) => {
                    this.env.bus.trigger("CY:APPLY_PRESET", {
                        measureObj: updatedMeasureObj,
                        type
                    });
                },
            });
        });

        onMounted(() => {
            const accordion = document.getElementById('fieldListAccordion');
            if (!accordion) return;
            const isExpandable = (item) => item && !item.classList.contains('cy_analytics_sheet_config_section');
            accordion.querySelectorAll('.accordion-collapse.show').forEach(el => {
                const item = el.closest('.accordion-item');
                if (isExpandable(item)) item.classList.add('cy-accordion-open');
            });
            accordion.addEventListener('show.bs.collapse', (e) => {
                const item = e.target.closest('.accordion-item');
                if (isExpandable(item)) item.classList.add('cy-accordion-open');
            });
            accordion.addEventListener('hide.bs.collapse', (e) => {
                e.target.closest('.accordion-item')?.classList.remove('cy-accordion-open');
            });

            const optAccordion = document.getElementById('optionsAccordion');
            if (optAccordion) {
                optAccordion.querySelectorAll('.accordion-collapse.show').forEach(el => {
                    el.closest('.accordion-item')?.classList.add('cy-accordion-open');
                });
                optAccordion.addEventListener('show.bs.collapse', (e) => {
                    e.target.closest('.accordion-item')?.classList.add('cy-accordion-open');
                });
                optAccordion.addEventListener('hide.bs.collapse', (e) => {
                    e.target.closest('.accordion-item')?.classList.remove('cy-accordion-open');
                });
            }
        });
    }

    // ── Preset reconstruction handler ──────────────────────────────────
    async _onRebuildPreset(ev) {
        const { targetType, presetData } = ev.detail;
        const {
            value, rawFormula, calculation_type, variables,
            variable_configs, preset_id, monetaryInBase, alias
        } = presetData;

        try {
            const varConfigList = typeof variable_configs === 'string'
                ? JSON.parse(variable_configs || '[]') : (variable_configs || []);

            // Preset template drag: column is __template__<id>. Applied straight
            // from its saved values, no dialog.
            if (presetData.column && String(presetData.column).startsWith('__template__')) {
                const templateId = parseInt(String(presetData.column).slice('__template__'.length));
                const template = (this.state.presetTemplates || []).find(t => t.id === templateId);
                if (!template) {
                    this.showMessage(_t("This preset template no longer exists."), "warning");
                    this.loadPresetTemplates();
                    return;
                }
                await this._applyPresetTemplate(template, targetType);
                return;
            }

            // Fresh DB template drag: column is __preset__<id>, no configured variable_configs yet
            if (presetData.column && String(presetData.column).startsWith('__preset__')) {
                this.dialog.add(PresetApplyDialog, {
                    fields: this.state.fields || [],
                    models: this.state.models || [],
                    sheet_id: this.id,
                    editMeasure: {
                        preset_id: preset_id ? String(preset_id) : undefined,
                        rawFormula: rawFormula || '',
                        value: value || '',
                        calculation_type: calculation_type || 'aggregate',
                    },
                    onApply: (measureObj) => {
                        this.env.bus.trigger("CY:APPLY_PRESET", { measureObj, type: targetType });
                    },
                });
                return;
            }

            // 1. Ensure all required models are present in the sheet
            // Use original_column if available to get the clean 'table.field' string
            const requiredTables = [...new Set(varConfigList.map(vc => (vc.original_column || vc.column).split('.')[0]))];
            let modelsAdded = false;
            try {
                for (const table of requiredTables) {
                    if (!this.state.models.some(m => m.table === table)) {
                        // Rebuild the field list once, after the loop, not for each model.
                        modelsAdded = (await this.setModelFromTable({ model: table }, false)) || modelsAdded;
                    }
                }
            } finally {
                if (modelsAdded) {
                    this.setFields();
                }
            }

            // 2. Re-translate formula via RPC to get fresh SQL
            const tablesStr = requiredTables.join(', ');
            const freshColumnExpr = await this.orm.call(
                "calculation.preset",
                "translate_to_sql_advanced",
                [rawFormula, varConfigList, tablesStr, calculation_type]
            );

            // 3. Reconstruct measure object
            const measureObj = {
                type: 'measure',
                isPreset: true,
                rawFormula,
                calculation_type,
                aggregate_func: presetData.aggregate_func || false,
                variables: typeof variables === 'string' ? variables : JSON.stringify(variables),
                variable_configs: typeof variable_configs === 'string' ? variable_configs : JSON.stringify(varConfigList),
                value,
                original_label: value,
                alias: alias || generateSqlAlias(value, true),
                column: freshColumnExpr,
                query: `${freshColumnExpr} AS ${alias || generateSqlAlias(value, true)}`,
                preset_id: preset_id ? parseInt(preset_id) : false,
                monetaryInBase: monetaryInBase && monetaryInBase !== 'false' ? freshColumnExpr : false,
            };

            // 4. Update query_data
            this.query_data[targetType] = this.query_data[targetType].filter(m => m.alias !== measureObj.alias);
            this.query_data[targetType].push(measureObj);

            if (targetType === 'measure') {
                const activeMeasures = new Set(this.query_data.measure.map(m => m.alias));
                this.query_data.color_mappings.forEach(mapping => {
                    if (!activeMeasures.has(mapping.measure_alias)) {
                        mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                    }
                });
                if (this.ChartData.data && this.ChartData.data.color_mappings) {
                    this.ChartData.data.color_mappings = this.query_data.color_mappings;
                }
                if (this.query_data.annotations) {
                    this.query_data.annotations.forEach(mapping => {
                        if (!activeMeasures.has(mapping.measure_alias)) {
                            mapping.measure_alias = this.query_data.measure.length ? this.query_data.measure[0].alias : '';
                        }
                    });
                    if (this.ChartData.data && this.ChartData.data.annotations) {
                        this.ChartData.data.annotations = this.query_data.annotations;
                    }
                }
            }

            // Update fields list in sidebar to keep it in sync with latest metadata
            const fieldIndex = this.state.fields.findIndex(f => f.name === measureObj.alias || f.column === measureObj.column);
            if (fieldIndex !== -1) {
                this.state.fields[fieldIndex] = {
                    ...this.state.fields[fieldIndex],
                    ...measureObj,
                    name: measureObj.alias,
                    label: measureObj.value,
                    type: targetType,
                };
            } else {
                this.state.fields.push({
                    ...measureObj,
                    name: measureObj.alias,
                    label: measureObj.value,
                    type: targetType,
                    model: { name: 'Calculated' }
                });
            }
            this._touchFields();

            this.genQuery();
            this.env.bus.trigger("CY:SYNC_CHILDREN", { targetType, children: this.query_data[targetType] });
            this.showMessage(_t('Preset "%s" re-initialized', value), "success");
        } catch (e) {
            this.showMessage(_t("Failed to re-initialize preset: %s", e.message || _t("Check logs")), "danger");
            console.error(e);
        }
    }

    /**
     * Whether the selected chart type draws Color Mapping rules.
     */
    get supportsColorMapping() {
        return !NO_COLOR_MAPPING_TYPES.includes(this.state.selectedType[1]);
    }

    /**
     * Anomaly detection only makes sense on a chart with individually
     * clickable/colorable points — a pie slice, a KPI tile, a map region,
     * etc. have nothing to turn red the same way.
     */
    get supportsAnomalyDetection() {
        return ANOMALY_SUPPORTED_CHART_TYPES.includes(this.state.selectedType[1]);
    }

    /** Exposes the module-level constant to the template. */
    get minAnomalyPoints() {
        return MIN_ANOMALY_POINTS;
    }

    /**
     * Warn once, as a notification, when a Pictorial Bar has fewer than the
     * two measures it needs, naming the axis that holds the measures.
     */
    _warnPictorialBarMeasures() {
        if (this.state.selectedType[1] !== "pictorialBar" || this.query_data.measure.length >= 2) {
            this.pictorialBarWarned = false;
            return;
        }
        if (!this.pictorialBarWarned) {
            const axis = this.query_data.dimension_axis === "x" ? "Y" : "X";
            this.showMessage(_t("Pictorial Bar needs two measures. Add another measure to the %s axis.", axis), "warning");
            this.pictorialBarWarned = true;
        }
    }

    setTableSave() {
        this.state.need_save = (this.state.models.length > 0)
        if (this.state.models.length > 0) {
            this.globalFilters()
        }
    }


    async _loadConfig() {
        // Independent calls, made together.
        const [allRecords, res, dbPresets] = await Promise.all([
            this.orm.search('dashboard.sheet', []),
            this.orm.call(this.model, 'get_config_data', []),
            this.orm.call("calculation.preset", "get_all_presets", [this.id || false]),
        ])
        this.navState.allRecords = allRecords
        if (this.id) {
            const value = this.navState.allRecords.findIndex(item => item == this.id)
            this.navState.recordValue = value + 1
        }
        if (this.props.action.context?.dashboard_id) {
            const context = this.props.action.context
            this.state.configs.push({ id: context.dashboard_id, display_name: context.display_name })
        }
        this.state.sheetTypes = res.sheet_types
        this.previewLimit = {
            is_enable: res.is_enable,
            limit: res.limit
        }
        this.state.currency = res.currency
        this.state.themeColors = res.theme_color_ids || []
        this.state.allDbPresets = dbPresets || [];
        // The templates are an add-on: do not hold the sheet back for them.
        this.loadPresetTemplates();
    }

    /**
     * Raw sheet (re)load steps — no loading management (callers own that).
     * @param {Promise} [sheetRequest] get_sheet_data, when the caller already started it.
     */
    async _refreshSheet(sheetRequest = null) {
        // A fresh load: what was cached for the previous one is not trusted.
        this._rowsCache = null
        this._anomalyCache = null
        this._globalFilterCache = null
        await this.updateData(false, sheetRequest);
        this.genQuery()
        // The effect on previewQuery calls generateChart again for the same
        // query; the second call replaces this one and shares its rows.
        this.generateChart()
        await this.globalFilters()
    }

    async updateSheet() {
        // Cover the async data-load + chart render with the loading overlay so
        // the view never flashes a half-built ("dirty") state. Used by Discard.
        this.state.savingMode = false
        this.state.loading = true
        try {
            await this._refreshSheet()
        } finally {
            requestAnimationFrame(() => {
                if (this.state) {
                    this.state.loading = false
                }
            })
        }
    }


    _nextPaint() {
        return new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 60)));
    }

    addColorMapping() {
        this.query_data.color_mappings.push({
            measure_alias: this.query_data.measure.length ? this.query_data.measure[0].alias : '',
            min_value: 0,
            max_value: '',
            color: '#344BD2',
            indicator: '',
        });
        if (this.ChartData.data) {
            this.ChartData.data = { ...this.ChartData.data, color_mappings: this.query_data.color_mappings };
        }
        this.openMappingEdit(this.query_data.color_mappings.length - 1);
    }

    openMappingEdit(index) {
        this.dialog.add(ColorMappingDialog, {
            mapping: { ...this.query_data.color_mappings[index] },
            measures: this.query_data.measure,
            onUpdate: (field, value) => this.updateColorMapping(index, field, value),
        });
    }

    getMeasureLabel(alias) {
        const m = this.query_data.measure.find(m => m.alias === alias);
        return m ? m.value : alias;
    }

    removeColorMapping(index) {
        this.query_data.color_mappings.splice(index, 1);
        if (this.ChartData.data) {
            this.ChartData.data = { ...this.ChartData.data, color_mappings: this.query_data.color_mappings };
        }
    }

    updateColorMapping(index, field, value) {
        this.query_data.color_mappings[index][field] = value;
        if (this.ChartData.data) {
            this.ChartData.data = { ...this.ChartData.data, color_mappings: this.query_data.color_mappings };
        }
    }

    getColorMappingErrors() {
        const errors = [];
        // Only evaluate rule-based mappings for overlaps, ignore point annotations
        const ruleBasedMappings = this.query_data.color_mappings.filter(m => !m._point_label);
        const measures = [...new Set(ruleBasedMappings.map(m => m.measure_alias))];

        measures.forEach(alias => {
            const mappings = ruleBasedMappings.filter(m => m.measure_alias === alias);
            // Sort by min value
            mappings.sort((a, b) => parseFloat(a.min_value) || 0 - parseFloat(b.min_value) || 0);

            for (let i = 0; i < mappings.length - 1; i++) {
                const current = mappings[i];
                const next = mappings[i + 1];
                const currentMin = parseFloat(current.min_value || 0);
                const currentMax = (current.max_value === 'all above' || current.max_value === '') ? Infinity : parseFloat(current.max_value);
                const nextMin = parseFloat(next.min_value || 0);

                if (currentMax > nextMin) {
                    const measureName = this.query_data.measure.find(m => m.alias === alias)?.value || alias;
                    errors.push(`Overlap in ${measureName}: [${currentMin} - ${currentMax === Infinity ? 'all above' : currentMax}] overlaps with [Min: ${nextMin}]`);
                }
            }
        });
        return errors;
    }

    onChartPointClick(params, itemId) {
        if (!this.ChartData.generate) return;
        if (params === null || params === undefined) return;
        const measureIndex = params.seriesIndex !== undefined ? params.seriesIndex : 0;
        const measure = this.query_data.measure[measureIndex];
        if (!measure) return;

        const alias = measure.alias;
        const dimensionName = params.name !== undefined ? String(params.name) : String(params.dataIndex);

        let numericValue = params.value;
        if (Array.isArray(numericValue)) {
            numericValue = numericValue[1] !== undefined ? numericValue[1] : numericValue[0];
        } else if (typeof numericValue === 'object' && numericValue !== null) {
            numericValue = numericValue.value !== undefined ? numericValue.value : 0;
        }

        if (!this.query_data.annotations) {
            this.query_data.annotations = [];
        }
        const existing = this.query_data.annotations.find(m =>
            m.measure_alias === alias &&
            m.dimension_label === dimensionName
        );

        if (this.env && this.env.bus) {
            this.env.bus.trigger('CHART_SHOW_ANNOTATION', {
                itemId: itemId,
                measureName: params.seriesName || measure.value || alias,
                alias,
                dimensionName,
                numericValue,
                existingNote: existing ? existing.notes : '',
                onSave: (note) => {
                    if (existing) {
                        existing.notes = note;
                    } else {
                        this.query_data.annotations.push({
                            measure_alias: alias,
                            dimension_label: dimensionName,
                            notes: note
                        });
                    }
                    // The annotations are the only thing that changed: patching the
                    // chart data is the whole update (no query, no rebuild).
                    if (this.ChartData.data) {
                        this.ChartData.data = { ...this.ChartData.data, annotations: [...this.query_data.annotations] };
                    }
                    this.state.need_save = true;
                }
            });
        }
    }

    /**
     * Opens the AI explanation for a point GraphTile flagged as a statistical
     * anomaly. Called instead of onChartPointClick for those points — a
     * fresh AI call every time, independent of annotations/color rules.
     */
    async onAnomalyPointClick(point) {
        if (this._aiConfigured === null) {
            this._aiConfigured = this.orm.call("dashboard.sheet", "is_cyllo_ai_configured", [])
                .then((configured) => {
                    this.state.aiConfigured = configured
                    return configured
                })
                .catch((error) => {
                    // Not cached: the next click asks again. Falls back to the light dialog.
                    console.error("sheet editor: AI configuration could not be read", error)
                    this._aiConfigured = null
                    return false
                })
        }
        if (await this._aiConfigured) {
            this.dialog.add(ExplainAIModal, {
                anomalyPoint: point,
                chartData: this.ChartData.data,
                theme: { theme_color_ids: this.state.themeColors },
            });
        } else {
            this.dialog.add(ExplainAnomalyModal, { point });
        }
    }

    /**
     * Toggles per-sheet anomaly detection and re-runs the chart so the
     * change (on or off) is reflected immediately in the live preview.
     */
    toggleAnomalyDetection(ev) {
        this.query_data.anomaly_detection_enabled = ev.target.checked;
        this.state.need_save = true;
        this.state.anomalyMessage = false;
        this.state.anomalyLoading = ev.target.checked;
        this.generateChart();
    }

    /** Live-updates the sensitivity value as the slider is dragged. */
    onAnomalySensitivityInput(ev) {
        this.query_data.anomaly_sensitivity = parseFloat(ev.target.value);
    }

    /** Re-runs the chart once the slider is released on a new value. */
    onAnomalySensitivityChange(ev) {
        this.query_data.anomaly_sensitivity = parseFloat(ev.target.value);
        this.state.need_save = true;
        this.state.anomalyMessage = false;
        this.state.anomalyLoading = true;
        this.generateChart();
    }

    /** Which points are flagged doesn't change with the marker color, so
     * this patches the already-built chart data directly instead of
     * rerunning scoring via generateChart(). */
    onAnomalyColorChange(ev) {
        this.query_data.anomaly_color = ev.target.value;
        this.state.need_save = true;
        if (this.ChartData.data) {
            this.ChartData.data = { ...this.ChartData.data, anomaly_color: ev.target.value };
        }
    }

    /**
     * Generate the SQL query based on query data.
     */
    calculateLimit() {
        if (['pie', 'doughnut', 'radar', 'funnel'].includes(this.state.selectedType[1])) {
            if (this.state.limit > 30 || !this.state.limit) {
                if (this.state.limit !== 30) {
                    this.state.previousLimit = this.state.limit;
                }
                this.state.limit = 30;
                let message = _t("A %s chart can show at most 30 records.", this.state.selectedType[1]);
                this.showMessage(message, "warning");
            }
        } else {
            if (this.state.previousLimit !== undefined && this.state.limit === 30) {
                this.state.limit = this.state.previousLimit;
            }
            this.state.previousLimit = undefined;
        }
    }

    genQuery() {
        if (this.state.isCustomSQL || this.isParsing) {
            return;
        }
        this.calculateLimit();
        this._warnPictorialBarMeasures();
        const query_data = this.query_data;
        this.hasMonetary = false;



        if (!query_data.measure.length) {
            if (!this.isParsing) {
                this.state.query = '';
                this.state.previewQuery = '';
                this.ChartData.data = { data: [], type: this.state.selectedType ? this.state.selectedType[1] : 'bar', measures: [], dimension: [] };
                this.ChartData.generate = true;
                return;
            }
        }

        let columns = this._prepareQueryColumns();
        const { totalGroupBy, aggregate, isGrouping } = this._getGroupByTerms(columns);

        if (isGrouping) {
            const hasNoneMeasure = columns.some(item => item.type === 'measure' && (item.aggregate_func === 'NONE' || item.AGG === 'NONE'));
            if (hasNoneMeasure) {
                if (!this.noneAggregateWarned) {
                    this.notification.add(_t("Please apply an aggregate function to all measures when using dimensions."), { type: "warning" });
                    this.noneAggregateWarned = true;
                }
                this.state.query = '';
                this.state.previewQuery = '';
                this.ChartData.data = { data: [], type: this.state.selectedType ? this.state.selectedType[1] : 'bar', measures: [], dimension: [] };
                this.ChartData.generate = true;
                return;
            } else {
                this.noneAggregateWarned = false;
            }
        } else {
            this.noneAggregateWarned = false;
        }


        // Always call _applyMeasureAggregates if we have measures, even without grouping (e.g. KPIs)
        columns = this._applyMeasureAggregates(columns, totalGroupBy, aggregate, isGrouping);

        const join = query_data.join.join(' \n');
        const columnStr = columns.length ? columns.map(item => item.query).join(', ') : '';
        const groupBy = totalGroupBy.length ? '\n GROUP BY ' + totalGroupBy.join(', ') : '';
        const orderBy = query_data.orderBy.length ? '\n ORDER BY ' + query_data.orderBy.map(item => {
            const matchedCol = columns.find(c => c.alias === item.alias || c.raw_column === item.column || c.column === item.column);
            const orderExpr = matchedCol ? matchedCol.alias : item.column;
            return `${orderExpr} ${item.sort_desc ? 'DESC' : 'ASC'}`;
        }).join(', ') : '';
        const whereData = query_data.where.filter(item => item.active).map(item => `(${item.domain})`);
        const where = whereData.length ? '\n WHERE ' + whereData.join(' AND ') : '';

        let limit = this.state.limit ? ` LIMIT ${this.state.limit}` : '';

        // Base query MUST NOT include dynamic sheet filters so the dashboard can toggle them properly
        this.state.query = `SELECT ${columnStr} FROM ${join} ${groupBy} ${orderBy}${limit}`;

        if (this.previewLimit.is_enable) {
            this._applyPreviewLimit(limit, columnStr, join, where, groupBy, orderBy);
        } else {
            this.state.previewQuery = `SELECT ${columnStr} FROM ${join} ${where} ${groupBy} ${orderBy}${limit}`;
        }
    }

    _prepareQueryColumns() {
        const query_data = this.query_data;
        let columns = [...query_data.dimension, ...query_data.measure].map(item => {
            let col = { ...item };
            col.raw_column = col.raw_column || col.column;
            if (col.monetaryInBase) {
                this.hasMonetary = true;
                const replaceString = col.monetaryInBase.replaceAll('{selectedCurrency}', `${this.state.currency?.id}`);
                col.query = `${replaceString} AS ${col.alias}`;
            }
            if (col.field_type === 'image' || col.field_type === 'binary') {
                const tableName = col.model ? col.model.table : col.raw_column.split('.')[0];
                const modelName = col.model ? col.model.name : tableName.replace('_', '.');
                const fieldName = col.name || col.raw_column.split('.')[1];
                const cyImageExpr = `CONCAT('CY_IMAGE:', '${modelName}', ':', '${fieldName}', ':', COALESCE(${tableName}.id::text, ''))`;
                col.column = cyImageExpr;
                col.query = `${cyImageExpr} AS ${col.alias}`;
            }
            return col;
        });

        const activeGroupCols = new Set(
            query_data.groupBy.filter(g => g.source_column).map(g => g.source_column)
        );

        columns = columns.map(col => {
            if (col.type === 'dimension' && /^TO_CHAR\s*\(/i.test(col.query) && !activeGroupCols.has(col.column)) {
                return { ...col, query: `${col.column} AS ${col.alias}` };
            }
            return col;
        });
        return columns;
    }

    _getGroupByTerms(columns) {
        const query_data = this.query_data;
        const dateGroupedCols = new Set(
            query_data.groupBy.filter(g => g.source_column).map(g => g.source_column)
        );

        const groupColumn = columns
            .filter(item => item.type === 'dimension')
            .filter(item => !dateGroupedCols.has(item.column))
            .map(item => {
                // If it's a relational field, group by ID as well to ensure distinct records
                if (item.relational && item.relational.table) {
                    return [`${item.relational.table}.id`, item.column];
                }
                if (item.field_type === 'image' || item.field_type === 'binary') {
                    // Group by the table ID to avoid grouping by binary image data
                    const tableName = item.model ? item.model.table : (item.raw_column ? item.raw_column.split('.')[0] : 'id');
                    return `${tableName}.id`;
                }
                return item.column;
            })
            .flat();

        const groupByQuery = query_data.groupBy.length ? query_data.groupBy
            .filter(item => !/(\bSUM\b|\bAVG\b|\bCOUNT\b|\bMIN\b|\bMAX\b)/i.test(item.column))
            .map(item => {
            if (item.field_type === 'image' || item.field_type === 'binary') {
                const tableName = item.model ? item.model.table : (item.raw_column || item.column).split('.')[0];
                return `${tableName}.id`;
            }
            return item.column;
        }) : [];
        // hasAggregates: true only when at least one measure column already carries an aggregate function
        const hasAggregates = columns.some(
            item => item.type === 'measure' && /(\bSUM\b|\bAVG\b|\bCOUNT\b|\bMIN\b|\bMAX\b)/i.test(item.query)
        );
        // hasExplicitAggFunc: true when a user explicitly chose an AGG from the dropdown on any measure (except NONE)
        const hasExplicitAggFunc = columns.some(
            item => item.type === 'measure' && (item.aggregate_func || item.AGG) && !['NONE'].includes(item.aggregate_func || item.AGG)
        );

        const totalGroupBy = [...new Set([...groupByQuery, ...groupColumn])];
        // Only activate GROUP BY when there is an explicit group-by tag OR real aggregation is present
        const isGrouping = groupByQuery.length > 0 || hasAggregates || hasExplicitAggFunc;

        return {
            totalGroupBy: isGrouping ? totalGroupBy : [],
            aggregate: 'SUM', // Default aggregate (used as fallback when grouping is active)
            isGrouping,
        };
    }

    _applyMeasureAggregates(columns, totalGroupBy, aggregate, isGrouping) {
        return columns.map(item => {
            if (item.type === 'measure' && !/(\bSUM\b|\bAVG\b|\bCOUNT\b|\bMIN\b|\bMAX\b)/i.test(item.query)) {
                const alias = item.alias;
                let rawExpr;
                // Use the user's explicit choice, or fall back to the default
                // aggregate when grouping is active.
                const itemAggregate = item.aggregate_func || item.AGG || null;

                // No aggregation selected AND no grouping active → raw column.
                if (!itemAggregate && !isGrouping) {
                    return item;
                }

                // Effective aggregate: user choice first, then default (SUM)
                const effectiveAgg = itemAggregate || aggregate;

                if (item.monetaryInBase) {
                    rawExpr = item.monetaryInBase.trim().replaceAll('{aggregate}', effectiveAgg);
                } else {
                    const rawCol = item.raw_column || item.column;
                    rawExpr = rawCol.replaceAll('{aggregate}', effectiveAgg);
                }

                // Universally replace {selectedCurrency} in the evaluated raw expression to avoid PostgreSQL errors.
                if (rawExpr.includes('{selectedCurrency}')) {
                    rawExpr = rawExpr.replaceAll('{selectedCurrency}', `${this.state.currency?.id}`);
                }

                if (item.calculation_type === 'aggregate') {
                    // Aggregated presets: the formula expression is already fully built
                    // (contains subqueries or AGG() calls from translate_to_sql_advanced).
                    return { ...item, query: `${rawExpr} AS ${alias}` };
                }

                if (item.calculation_type !== 'row' && /(\bSUM\b|\bAVG\b|\bCOUNT\b|\bMIN\b|\bMAX\b)/i.test(rawExpr)) {
                    return { ...item, query: `${rawExpr} AS ${alias}` };
                }

                if (effectiveAgg === 'NONE') {
                    return { ...item, query: `${rawExpr} AS ${alias}` };
                }

                return { ...item, query: `${effectiveAgg}(${rawExpr}) AS ${alias}` };
            }
            return item;
        });
    }

    _applyPreviewLimit(limit, columnStr, join, where, groupBy, orderBy) {
        let previewLimit = limit && this.state.limit < parseInt(this.previewLimit.limit)
            ? limit
            : ` LIMIT ${this.previewLimit.limit}`;

        if (this.state.limit > parseInt(this.previewLimit.limit) || !this.state.limit) {
            let message = _t("The data shown in the preview graph is not accurate. The data is limited to %s rows or groups. If you want more data to be shown, please change the limit in settings.", this.previewLimit.limit);
            this.showMessage(message, "warning");
        }
        this.state.previewQuery = `SELECT ${columnStr} FROM ${join} ${where} ${groupBy} ${orderBy}${previewLimit}`;
    }
    /**
     * Check whether there is at least one column and one table
     */
    get isGoodQuery() {
        return this.query_data.measure.length && this.query_data.join.length;
    }

    /**
     * Execute the generated query to generate the graph.
     *
     * Every call supersedes the ones still in flight, so a slow response to an
     * older request can never replace the chart of a newer one. The rows of the
     * last query (and the anomaly scores computed on them) are reused when the
     * query is unchanged, which is what happens after an annotation, an anomaly
     * toggle or a chart type switch. Returns a promise; callers need not wait.
     */
    generateChart() {
        const requestId = ++this._chartRequestId
        try {
            if (this.isGoodQuery || this.state.isCustomSQL) {
                return this._buildChart(requestId)
            }
            // Nothing to draw: do not leave the anomaly spinner on.
            this.state.anomalyLoading = false
        } catch (error) {
            this.ChartData.data = { data: [], type: this.state.selectedType ? this.state.selectedType[1] : 'bar', measures: [], dimension: [] };
            this.ChartData.generate = true;
        }
        return Promise.resolve()
    }

    /** The rows of `query`, from the last identical request when there was one. */
    _fetchRows(query) {
        const cached = this._rowsCache
        if (cached && cached.query === query) {
            return cached.promise
        }
        const promise = this.orm.call("dashboard.config", "sql_execute", [query])
        const entry = { query, promise }
        this._rowsCache = entry
        // Only good results are kept; an error or an empty result is asked again.
        promise.then((data) => {
            const bad = !data || (Array.isArray(data) && data.length === 0) || data.__query_error__
            if (bad && this._rowsCache === entry) {
                this._rowsCache = null
            }
        }, () => {
            if (this._rowsCache === entry) {
                this._rowsCache = null
            }
        })
        return promise
    }

    /** Anomaly scores for the rows of `query`, from the last identical scoring when there was one. */
    async _scoreAnomalies(query, data, dimension, measures, sensitivity) {
        const key = JSON.stringify([query, dimension, measures, sensitivity])
        const cached = this._anomalyCache
        if (cached && cached.key === key) {
            return cached.result
        }
        const result = await this.orm.call(
            "dashboard.sheet", "score_anomaly_points",
            [data, dimension, measures, sensitivity]
        )
        this._anomalyCache = { key, result }
        return result
    }

    async _buildChart(requestId) {
        const isStale = () => requestId !== this._chartRequestId
        const query = this.state.previewQuery
        let data
        try {
            data = await this._fetchRows(query)
        } catch (error) {
            // A superseded request has nobody left to report to.
            if (isStale()) return
            throw error
        }
        if (isStale()) return
        if (!data || (Array.isArray(data) && data.length === 0) || (data && data.__query_error__)) {
            const msg = data && data.message
                ? `Query Error: ${data.message}`
                : 'The query returned no data. Please check your configuration.';
            this.showMessage(msg, 'danger');
            this.state.anomalyDataSufficient = false;
            this.state.anomalyLoading = false;
            this.ChartData.data = { data: [], type: this.state.selectedType ? this.state.selectedType[1] : 'bar', measures: [], dimension: [] };
            this.ChartData.generate = true;
            return;
        }
        this.state.anomalyDataSufficient = Array.isArray(data) && data.length >= MIN_ANOMALY_POINTS;
        let finalMeasures;
        let finalDimensions;
        if (this.state.isCustomSQL) {
            // AUTO-DETECT from the actual data returned by Postgres
            finalMeasures = [];
            finalDimensions = [];
            const firstRow = data[0];
            if (firstRow) {
                Object.entries(firstRow).forEach(([key, value]) => {
                    if (typeof value === 'number') {
                        finalMeasures.push(key);
                    } else {
                        finalDimensions.push(key);
                    }
                });
            }
        } else {
            // NORMAL mode: use the drag-and-drop configuration
            finalMeasures = this.query_data.measure.map(item => item.alias);
            finalDimensions = this.query_data.dimension.map(item => item.alias);
        }

        let anomaly_points = [];
        if (this.query_data.anomaly_detection_enabled && finalDimensions[0] && finalMeasures.length
            && ANOMALY_SUPPORTED_CHART_TYPES.includes(this.state.selectedType[1])) {
            this.state.anomalyLoading = true;
            try {
                const anomalyRes = await this._scoreAnomalies(
                    query, data, finalDimensions[0], finalMeasures, this.query_data.anomaly_sensitivity
                );
                if (isStale()) return
                anomaly_points = (anomalyRes && anomalyRes.anomaly_points) || [];
                this.state.anomalyCount = anomaly_points.length;
                if (anomaly_points.length) {
                    this.state.anomalyMessage = false;
                } else if (anomalyRes && anomalyRes.message) {
                    // Not enough data points to score this chart at all —
                    // turn detection back off instead of leaving it on with
                    // nothing to show.
                    this.state.anomalyMessage = anomalyRes.message;
                    this.query_data.anomaly_detection_enabled = false;
                } else {
                    this.state.anomalyMessage = _t("No anomalies detected in the current data.");
                }
            } catch (e) {
                if (isStale()) return
                console.error("Anomaly scoring failed:", e);
                this.state.anomalyMessage = _t("Anomaly detection failed. Please try again.");
                this.state.anomalyCount = 0;
            } finally {
                if (!isStale()) {
                    this.state.anomalyLoading = false;
                }
            }
        } else {
            this.state.anomalyLoading = false;
            this.state.anomalyCount = 0;
        }

        this.ChartData.data = {
            // The rows are only read, never edited in place: keep them out of
            // the reactive proxy (the chart, table and KPI read every row).
            data: typeof data === 'object' ? markRaw(data) : data,
            name: this.state.name || '',
            measures: finalMeasures,
            measureNames: this.query_data.measure.reduce((acc, m) => {
                if (m.isPreset) {
                    acc[m.alias] = m.value;
                }
                return acc;
            }, {}),
            dimension: finalDimensions,
            dimension_axis: this.query_data.dimension_axis,
            type: this.state.selectedType[1],
            color_mappings: this.query_data.color_mappings,
            annotations: this.query_data.annotations,
            anomaly_points,
            anomaly_color: this.query_data.anomaly_color,
        };
        this.ChartData.generate = true;
    }

    /**
     * Set the models and fields for the sheet.
     * @param {Array} models - The list of models.
     */
    setModel(models) {
        this.state.models = models
        this.setFields()
        this.setTableSave()
    }

    /**
     * Set the currency for monetary measures in sheet.
     * @param {Array} currency - id and display_name of currency.
     */
    setCurrency(currency) {
        this.state.currency = currency
        this.genQuery()
    }

    checkHasLink(model) {
        var hasField = []
        var hasModel = []
        var fields = []
        fields = fields.concat(this.query_data.dimension)
        fields = fields.concat(this.query_data.measure)
        fields = fields.concat(this.query_data.groupBy)
        fields = fields.concat(this.query_data.orderBy)
        fields.forEach((field) => {
            if (field.query.includes(model.table))
                hasField.push(field)
        })
        var joinCheck = this.query_data.joinData.filter(join => join.model != model.model)
        joinCheck.forEach(join => {
            if (join.join.includes(model.table))
                hasModel.push(join)
        })
        return {
            fields: hasField,
            models: hasModel,
            link: !!(hasField.length || hasModel.length)
        }
    }

    /**
     * Set the available fields for the sheet.
     */
    setFields() {
        var fields = []
        for (var model of this.state.models) {
            Object.values(model.fields).forEach(field => {
                if (!this.avoid_fields.includes(field.name) && !this.avoid_field_types.includes(field.type)) {
                    const baseField = {
                        model: {
                            id: field.model.id,
                            name: field.model.name,
                            table: field.model.table,
                            relation: field.relation
                        },
                        name: field.name,
                        label: `${field.model.name} > ${field.string}`,
                        column: `${field.model.table}.${field.name}`,
                        field_type: field.type,
                        selection: field.selection || false,
                        is_json: field.type == 'char' && field.translate ? true : false
                    };

                    if (field.name === 'id') {
                        // Push as dimension
                        fields.push({ ...baseField, type: 'dimension' });
                        // Push as measure (ID is numeric so it naturally works with aggregations)
                        fields.push({ ...baseField, type: 'measure' });
                    } else {
                        fields.push({
                            ...baseField,
                            type: this.measures_field_types.includes(field.type) ? 'measure' : 'dimension'
                        });
                    }
                }
            })
        }
        this.state.fields = fields
    }

    /**
     * Return the value `compute` gives for these inputs, computing it again
     * only when one of them is no longer the same object. The template passes
     * these lists as props, and a new array on every render would make Owl
     * re-render every field of the sidebar each time.
     */
    _memo(name, deps, compute) {
        const memo = this._memos[name]
        if (memo && memo.deps.every((dep, index) => dep === deps[index])) {
            return memo.value
        }
        const value = compute()
        this._memos[name] = { deps, value }
        return value
    }

    /**
     * state.fields is updated in place when a preset is added to it: tell the
     * memoised lists (and re-render) that it changed.
     */
    _touchFields() {
        this.state.fieldsVersion++
    }

    /**
     * The fields of state.fields that pass `predicate`, as one array per
     * state.fields content (see _memo).
     */
    _fieldsWhere(name, predicate) {
        const fields = this.state.fields
        return this._memo(name, [toRaw(fields), this.state.fieldsVersion], () => fields.filter(predicate))
    }

    /**
     * Get the list of measures.
     * @returns {Array} - The list of measures.
     */
    get measures() {
        return this._fieldsWhere('measures', field => field.type == 'measure' && !field.isPreset)
    }

    /**
     * Get the list of presets.
     * @returns {Array} - The list of presets.
     */
    get presets() {
        const source = this.state.allDbPresets
        return this._memo('presets', [toRaw(source)], () => this._buildPresets(source))
    }

    _buildPresets(source) {
        return (source || []).map(p => ({
            label: p.name,
            name: (p.name || '').toLowerCase().replace(/\s+/g, '_').replace(/[^a-z0-9_]/g, '') || `preset_${p.id}`,
            column: `__preset__${p.id}`,
            field_type: 'float',
            model: { table: '__preset__', name: 'Preset', relation: '' },
            isPreset: true,
            rawFormula: p.formula || '',
            variables: p.variables || '[]',
            variable_configs: '[]',
            calculation_type: p.calculation_type || 'aggregate',
            aggregate_func: false,
            preset_id: p.id,
            monetaryInBase: false,
            is_json: false,
        }));
    }

    /**
     * Saved preset templates, shaped like the sidebar's preset items so the
     * same DragItem / drop path handles them (column __template__<id>).
     */
    get presetTemplates() {
        const source = this.state.presetTemplates
        return this._memo('presetTemplates', [toRaw(source)], () => this._buildPresetTemplates(source))
    }

    _buildPresetTemplates(source) {
        return (source || []).map(t => ({
            label: t.name,
            name: (t.name || '').toLowerCase().replace(/\s+/g, '_').replace(/[^a-z0-9_]/g, '') || `template_${t.id}`,
            column: `__template__${t.id}`,
            field_type: 'float',
            model: { table: '__template__', name: 'Preset Template', relation: '' },
            isPreset: true,
            rawFormula: t.formula || '',
            variables: t.variables || '[]',
            variable_configs: t.variable_configs || '[]',
            calculation_type: t.calculation_type || 'aggregate',
            aggregate_func: false,
            preset_id: t.preset_id || false,
            monetaryInBase: false,
            is_json: false,
            template_id: t.id,
            can_edit: t.can_edit,
            badge: _t("Template"),
        }));
    }

    async loadPresetTemplates() {
        try {
            const templates = await this.orm.call("calculation.preset.template", "get_templates", []);
            if (this.state) {
                this.state.presetTemplates = templates || [];
            }
        } catch (e) {
            // Templates are an add-on to the editor; never block the sheet.
            console.warn("Could not load preset templates", e);
        }
    }

    /**
     * Apply a preset template without the dialog. The Apply Preset dialog is
     * opened (pre-filled) only when the template cannot be applied as saved:
     * a field whose table is not on this sheet, or an incomplete mapping.
     */
    async _applyPresetTemplate(template, targetType) {
        const inputs = presetInputsFromTemplate(template);
        const available = new Set(measureFieldsOf(this.state.fields).map(f => f.column));
        const allAvailable = inputs.variables.every(
            v => available.has(inputs.variableConfigs[v.name].column));
        if (allAvailable && !validatePresetInputs(inputs)) {
            try {
                const measureObj = await buildPresetMeasure({
                    orm: this.orm, fields: this.state.fields, ...inputs,
                });
                this.env.bus.trigger("CY:APPLY_PRESET", { measureObj, type: targetType });
                return;
            } catch (e) {
                console.warn("Preset template could not be applied directly", e);
            }
        }
        this.dialog.add(PresetApplyDialog, {
            fields: this.state.fields || [],
            models: this.state.models || [],
            sheet_id: this.id,
            template,
            templateMode: 'apply',
            onApply: (measureObj) => {
                this.env.bus.trigger("CY:APPLY_PRESET", { measureObj, type: targetType });
            },
        });
    }

    /** Presets and templates in one sidebar list (templates labelled). */
    get presetItems() {
        const presets = this.presets
        const templates = this.presetTemplates
        return this._memo('presetItems', [presets, templates], () => [...presets, ...templates]);
    }

    _findPresetTemplate(item) {
        return (this.state.presetTemplates || []).find(t => t.id === item.template_id);
    }

    /** Sidebar pencil: edit the template's field mappings in the preset dialog. */
    onEditPresetTemplate(item) {
        const template = this._findPresetTemplate(item);
        if (!template) {
            return;
        }
        this.dialog.add(PresetApplyDialog, {
            fields: this.state.fields || [],
            models: this.state.models || [],
            sheet_id: this.id,
            template,
            templateMode: 'edit',
            onApply: () => {},
        });
    }

    /** Sidebar ×: delete the template after confirmation. */
    onDeletePresetTemplate(item) {
        const template = this._findPresetTemplate(item);
        if (!template) {
            return;
        }
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete Preset Template"),
            body: _t('Delete the template "%s"? Measures already added to sheets are not affected.', template.name),
            confirmLabel: _t("Delete"),
            confirm: async () => {
                await this.orm.call("calculation.preset.template", "delete_template", [template.id]);
                this.showMessage(_t('Template "%s" deleted', template.name), "success");
                await this.loadPresetTemplates();
            },
            cancel: () => {},
        });
    }

    /**
     * Get a object with
     */
    get getAxisData() {
        const getLimit = (yAxisType) => {
            const { dimension: xLimit, measure: yLimit } = this._fieldLimits(this.state.selectedType[1]);
            if (yAxisType === "measure") {
                return { xLimit, yLimit };
            } else {
                return { xLimit: yLimit, yLimit: xLimit };
            }
        };

        if (this.state.selectedType[1].toLowerCase() === "kpi") {
            return {
                x: [],
                xType: "dimension",
                y: this.query_data.measure,
                yType: "measure",
                xLimit: 0,
                yLimit: 1,
            };
        }
        if (this.state.selectedType[1].toLowerCase() === "gauge") {
            return {
                x: [],
                xType: "dimension",
                y: this.query_data.measure,
                yType: "measure",
                xLimit: 0,
                yLimit: 1,
            };
        }

        // Normal flow for other chart types
        let type = "both";
        let yType = "both";

        if (this.query_data.dimension_axis === "x") {
            if (this.query_data.dimension.length || this.query_data.measure.length) {
                type = "dimension";
                yType = "measure";
            }
            const { xLimit, yLimit } = getLimit(yType);
            return {
                x: this.query_data.dimension,
                xType: type,
                y: this.query_data.measure,
                yType,
                xLimit,
                yLimit,
            };
        }

        if (this.query_data.dimension.length || this.query_data.measure.length) {
            type = "measure";
            yType = "dimension";
        }
        const { xLimit, yLimit } = getLimit(yType);
        return {
            x: this.query_data.measure,
            xType: type,
            y: this.query_data.dimension,
            yType,
            xLimit,
            yLimit,
        };
    }

    /**
     * Get the list of dimensions.
     * @returns {Array} - The list of dimensions.
     */
    get dimensions() {
        return this._fieldsWhere('dimensions', field => field.type == 'dimension')
    }

    /**
     * Save the sheet configuration.
     */
    async onSave() {
        const mappingErrors = this.getColorMappingErrors();
        if (mappingErrors.length > 0) {
            this.notification.add(_t("Cannot save chart: Color mapping range overlaps detected. Please fix errors in the Color Mapping tab."), {
                type: "danger",
                title: _t("Validation Error")
            });
            return;
        }
        if (this.state.saveClicked) return
        if (!this.state.name) {
            this.showMessage(_t("Please provide a name first"), 'danger')
            return
        }
        this.state.saveClicked = true
        this.state.savingMode = true
        this.state.loading = true
        this.sheet?.()?.querySelector('.cy_analytics_sheet_loading_overlay')?.classList.remove('cy-overlay-hidden')
        try {

            await this._nextPaint()
            var joinData = [...this.query_data.joinData]
            joinData.forEach((item) => {
                delete item.model?.fields
            })
            if (this.state.selectedType[1] == 'kpi') {
                var kpiEl = this.sheet().querySelector(".kpi-sheet-parent")
                const html2canvas = await loadHtml2canvas()
                const canvas = kpiEl ? await html2canvas(kpiEl, { scale: 1, logging: false }) : false
                if (canvas) {
                    this.state.image = canvas.toDataURL('image/png');
                }
            } else if (this.state.selectedType[1] == 'table') {
                var el = this.sheet().querySelector(".cy_analytics_sheet_table_sheet")
                const html2canvas = await loadHtml2canvas()
                const canvas = el ? await html2canvas(el, { scale: 1, logging: false }) : false
                if (canvas) {
                    this.state.image = canvas.toDataURL('image/png');
                }
            }
            const isInteger = value => typeof value === 'number' && isFinite(value, "") && Math.floor(value) === value;

            let vals = {
                image: this.Image,
                id: this.id || false,
                limit: this.state.limit,
                joinData: joinData,
                group_by: this.query_data.groupBy,
                order_by: this.query_data.orderBy,
                dimension: this.query_data.dimension[0],
                measure: this.query_data.measure,
                where: this.query_data.where.map(filter => {
                    return {
                        ...filter,
                        id: isInteger(filter.id) ? filter.id : false
                    }
                }),
                type: this.state.selectedType,
                dimension_axis: this.query_data.dimension_axis,
                query: this.state.query,
                configs: this.state.configs,
                unlink_list: this.unlinkList,
                options: this.filterOptions,
                kpi: this.state.kpiValue,
                currency: this.state.currency?.id || false,
            }
            vals['name'] = this.state.name.substring(0, 32)
            vals['color_mappings'] = this.query_data.color_mappings
            vals['annotations'] = this.query_data.annotations
            vals['anomaly_detection_enabled'] = this.query_data.anomaly_detection_enabled
            vals['anomaly_sensitivity'] = this.query_data.anomaly_sensitivity
            vals['anomaly_color'] = this.query_data.anomaly_color
            const data = await this.orm.call(this.model, 'update_data', [vals])
            this.id = data.rec_id
            this.state.id = data.rec_id
            this.saveManually(this.id)
            this.showMessage(_t("Saved"), "success")
            this.state.need_save = false
            // Just-saved config becomes the clean baseline → hide Save/Discard.
            this._markSaved()
            const { show_position_warning } = data
            if (show_position_warning) {
                this.showMessage(_t("As the chart shifted from being a KPI to %s, it required removing the previous positions.", this.state.selectedType[1]), "warning")
            }
            this.isNewSheet = data.is_new_sheet;
            data.sheet_filter.forEach(item => {
                this.query_data.where.find(where => where.name === item.name).id = item.id
            })
            // The record list and the reloaded sheet do not depend on each other.
            const [allRecords] = await Promise.all([
                this.orm.search('dashboard.sheet', []),
                (async () => {
                    // Refresh axis state from DB so every item has the correct DB id.
                    // Without this, groupBy/dimension/measure items stay id-less and
                    // the backend creates duplicate records on the next save.
                    await this.updateData(true)
                    // Re-populate globalFilters after reload so filterOptions stays
                    // accurate (important for the next Save click).
                    await this.globalFilters()
                })(),
            ])
            this.navState.allRecords = allRecords
            // Reset unlinkList after a successful save so already-unlinked
            // ids are not sent again on the next save.
            this.unlinkList = { axis: [], tables: [], where: [], configs: [] }
        }
        catch (error) {

            console.error("Sheet save failed:", error)
            this.showMessage(_t("There was an error while saving the record"), "warning")
        }
        finally {
            this.state.saveClicked = false
            // Give the reloaded chart a frame to paint before fading the overlay
            // out. Guarded against a component destroyed mid-save.
            requestAnimationFrame(() => {
                if (this.state) {
                    this.state.loading = false
                }
            })
        }
    }

    /**
     * The global filters of the dashboards `ids`, grouped by dashboard name.
     * One request per sheet load: the load, the effects on the tables and the
     * save all ask for the same thing (the cache is dropped by _refreshSheet,
     * and a different set of dashboards is a different request).
     */
    _globalFilterGroups(ids) {
        const key = ids.join(',')
        const cached = this._globalFilterCache
        if (cached && cached.key === key) {
            return cached.promise
        }
        const promise = this.orm.searchRead(
            'dashboard.global.filter',
            [['dashboard_config_id', 'in', ids]],
            ['dashboard_config_id', 'name', 'code', 'type', 'relation', 'operator']
        ).then((globalFilters) => {
            const filteredDict = {};
            globalFilters.forEach((filter) => {
                const { dashboard_config_id, id, name, code, type, relation, operator } = filter;

                if (dashboard_config_id) {
                    if (!filteredDict[dashboard_config_id[1]]) {
                        filteredDict[dashboard_config_id[1]] = [];
                    }
                    filteredDict[dashboard_config_id[1]].push({ name, id, code, type, relation, operator });
                }
            });
            return filteredDict
        })
        const entry = { key, promise }
        this._globalFilterCache = entry
        promise.catch(() => {
            if (this._globalFilterCache === entry) {
                this._globalFilterCache = null
            }
        })
        return promise
    }

    async globalFilters() {
        const ids = this.state.configs.map((config) => config.id);
        const filteredDict = await this._globalFilterGroups(ids)
        this.state.globalFilters = filteredDict
        if (Array.isArray(this.filterOptions) || !this.filterOptions) {
            this.filterOptions = {};
        }
        const wasDirty = this.isDirty;
        for (const group of Object.values(this.state.globalFilters)) {
            for (const filter of group) {
                if (!this.filterOptions[filter.id]) {
                    const options = this.getGlobalFilters(filter.type, filter.relation);
                    this.getDefaultOption(options, filter);
                }
            }
        }
        if (!wasDirty) {
            this._markSaved();
        }
    }

    /**
     * The PNG to save with the sheet, as a data URL.
     *
     * `state.image` is either a getter handed over by GraphTile (`lazyImage`,
     * so the PNG is built here, when saving, and not on every paint) or a data
     * URL string (the KPI / table screenshot taken in onSave). Both shapes are
     * accepted. A getter whose chart is gone or not painted yet answers
     * undefined, which update_data treats as "keep the stored image".
     */
    get Image() {
        const image = this.state.image
        return typeof image === "function" ? image() : image
    }

    setImage(image) {
        this.state.image = image
    }

    /** The saved record of the sheet, as the builder needs it. */
    _fetchSheetData() {
        return this.orm.call(this.model, 'get_sheet_data', [this.state.id])
    }

    /**
     * Load the saved sheet into the builder.
     * @param {boolean} keepHiddenFields - Keep the fields the chart type hides (after a save).
     * @param {Promise} [sheetRequest] get_sheet_data, when the caller already started it.
     */
    async updateData(keepHiddenFields = false, sheetRequest = null) {
        if (!this.id) return
        const data = await (sheetRequest || this._fetchSheetData())
        this.hiddenFields = keepHiddenFields ? this._unsavedHiddenFields() : this._emptyHiddenFields()
        if (data.has_error.error) {
            const model = data.has_error.value.length > 1 ? "models" : "model"
            this.notification.add(_t(`The sheet cannot display the graph because it is missing some information. It cannot access the ${model}: ${data.has_error.value.join(", ")}.`), { type: "warning" });
        }
        this.state.name = data.name

        this.state.currency = data.currency[0] || this.state.currency
        this.state.limit = data.limit
        this.state.selectedType = data.type
        this.state.configs = data.configs
        data.models.forEach(model => {
            for (var i in model.fields) {
                model.fields[i].model = model
            }
        })
        this.setModel(data.models)
        // Sheets authored as raw SQL have no table_ids to rebuild a FROM
        // clause from - restore the live-preview mode the builder can't
        // reconstruct on its own, instead of showing "No Data Found".
        if (data.query_gen && !data.models.length) {
            this.state.isCustomSQL = true
            this.state.query = data.query_gen
            this.state.previewQuery = data.query_gen
        }
        this.query_data.join = data.join
        this.query_data.joinData = data.joinData
        // Restore field_type and date grouping state so options and tags persist
        const restoreFieldType = (item) => {
            if (!item.field_type && item.column) {
                item.field_type = this._fieldTypeOf(item.column, data.models)
            }
            return item
        }
        this.query_data.dimension = data.dimension.map(dim => {
            restoreFieldType(dim)
            // If there's a matching date groupBy, restore the markers
            const dateGroup = data.groupBy.find(g => g.source_column === dim.column && g.date_group)
            if (dateGroup) {
                dim.DATE_GROUP = dateGroup.date_group
                dim.original_value = dim.value
            }
            // Map backend snake_case to frontend camelCase for presets
            dim.isPreset = dim.is_preset;
            dim.rawFormula = dim.raw_formula;
            return dim
        })
        const isGrouping = data.groupBy.length > 0 || data.measure.some(
            msr => msr.aggregate_func && msr.aggregate_func !== 'NONE'
        );
        this.query_data.measure = data.measure.map(msr => {
            // Map backend snake_case to frontend camelCase for presets
            msr.isPreset = msr.is_preset;
            msr.rawFormula = msr.raw_formula;
            if (!msr.isPreset && !msr.rawFormula && (!msr.aggregate_func || msr.aggregate_func === 'NONE')) {
                msr.original_label = this._plainMeasureLabel(msr.value);
                msr.value = isGrouping ? `SUM(${msr.original_label})` : msr.original_label;
            }
            return msr;
        });
        this.query_data.groupBy = data.groupBy.map(restoreFieldType)
        this.query_data.orderBy = data.orderBy.map(restoreFieldType)
        this.query_data.dimension_axis = data.dimension_axis
        this.query_data.where = data.where
        this.filterOptions = Array.isArray(data.options) ? {} : (data.options || {})
        this.state.kpiValue = data.kpi
        this.query_data.color_mappings = (data.color_mappings || []).map(m => ({
            ...m,
            notes: m.notes || ''
        }));
        this.query_data.annotations = data.annotations || []
        this.query_data.anomaly_detection_enabled = Boolean(data.anomaly_detection_enabled)
        this.query_data.anomaly_sensitivity = data.anomaly_sensitivity || 3.5
        this.query_data.anomaly_color = data.anomaly_color || '#DC2626'
        this.query_data.dimension_axis = data.dimension_axis
        // The presets are not reloaded here: get_all_presets does not depend on
        // the sheet, and they are loaded with the config (and again when saved).
        this._applyFieldLimits(!keepHiddenFields);
        // Loaded config is the clean baseline — hide Save/Discard until edited.
        this._markSaved();
    }

    /**
     * Return the field type of a "table.field" column from the sheet's models,
     * so saved image fields are grouped by record id again after a reload.
     */
    _fieldTypeOf(column, models) {
        const [tableName, fieldName] = column.split('.')
        const model = models.find(m => m.table === tableName && m.fields && m.fields[fieldName])
        return model ? model.fields[fieldName].type : undefined
    }

    /**
     * Return a saved measure label without the SUM(...) wrappers the builder
     * adds while grouping; each save and reload used to add one more.
     */
    _plainMeasureLabel(label) {
        let plain = label || ''
        while (/^SUM\((.*)\)$/.test(plain)) {
            plain = plain.replace(/^SUM\((.*)\)$/, '$1')
        }
        return plain
    }

    /**
     * Return the hidden builder fields without their record ids: saving a
     * chart removes the fields it does not show, so they are created again
     * when a chart that shows them is saved.
     */
    _unsavedHiddenFields() {
        const hidden = this._emptyHiddenFields();
        for (const zone of Object.keys(hidden)) {
            hidden[zone] = this.hiddenFields[zone].map(field => ({ ...field, id: false }));
        }
        return hidden;
    }

    /**
     * Global-filter field selections, keyed by global filter id. Backed by
     * `state.filterOptions` so mutating an entry re-renders the sheet — that is
     * what makes the Save button appear when a global filter value changes.
     */
    get filterOptions() {
        return this.state.filterOptions;
    }

    set filterOptions(value) {
        this.state.filterOptions = value || {};
    }

    _canonicalKpi(kpi, sheetName = this.state.name) {
        if (!kpi || typeof kpi !== 'object') {
            return kpi;
        }
        return {
            target: kpi.target || false,
            measureView: kpi.measureView || 'View 1',
            description: kpi.description || false,
            redirect: kpi.redirect || false,
            name: kpi.name || sheetName,
            icon: kpi.icon || 'ri-time-line',
        };
    }

    /**
     * Global-filter selections in a stable, comparable shape: sorted by filter
     * id and stripped of the `id` that only loaded (already-saved) records
     * carry, so re-picking the same field does not read as a change.
     */
    _canonicalFilterOptions(opts = this.filterOptions) {
        opts = opts || {};
        return Object.keys(opts).sort().map(key => {
            const option = opts[key] || {};
            return {
                global_filter_id: option.global_filter_id ?? key,
                field: option.field || false,
                name: option.name || false,
            };
        });
    }

    /**
     * Serialized snapshot of every savable config field (mirrors onSave's `vals`,
     * minus the rendered image / transient flags). Used to detect unsaved changes.
     * Wrapped in try/catch: on any serialization failure we return a unique string
     * so isDirty stays true (fail toward showing Save — never hide a real change).
     */
    get configSignature() {
        const value = this._signatureComputed();
        // Not kept: every read of an unserializable config must differ.
        return value === null ? `__err__${this.state.name}_${Date.now()}` : value;
    }

    /**
     * Build the signature (run inside the computed set up in setup(): reading
     * the state and query proxies makes any change to them rebuild it).
     */
    _computeConfigSignature() {
        const s = this._signatureState, qd = this._signatureQuery;
        return JSON.stringify({
            name: s.name,
            limit: s.limit,
            type: s.selectedType,
            configs: s.configs,
            kpi: this._canonicalKpi(s.kpiValue, s.name),
            currency: s.currency?.id,
            options: this._canonicalFilterOptions(s.filterOptions),
            dimension: qd.dimension,
            measure: qd.measure,
            groupBy: qd.groupBy,
            orderBy: qd.orderBy,
            dimension_axis: qd.dimension_axis,
            where: qd.where,
            color_mappings: qd.color_mappings,
            annotations: qd.annotations,
            anomaly_detection_enabled: qd.anomaly_detection_enabled,
            anomaly_sensitivity: qd.anomaly_sensitivity,
            anomaly_color: qd.anomaly_color,
            // joinData items hold a back-reference to their model (circular) —
            // strip it before serializing.
            joinData: (qd.joinData || []).map(j => ({ ...j, model: undefined })),
        });
    }

    /** True when the live config differs from the last saved/loaded snapshot. */
    get isDirty() {
        return this.configSignature !== this.state.savedSignature;
    }

    /** Capture the current config as the "clean" baseline (after load / save). */
    _markSaved() {
        this.state.savedSignature = this.configSignature;
    }

    showMessage(message, type) {
        this.notification.add(message, { type })
    }

    onFilterClick() {
        const where = {
            name: "",
            domain: "",
            domain_py_expression: [],
            active: true,
        }
        this.dialog.add(SheetFilterDomain, {
            confirm: this.addWhere.bind(this),
            models: this.state.models,
            fields: this.state.fields,
            where,
            isEdit: false
        })
    }

    addWhere(domain) {
        if (domain.isEdit) {
            this.query_data.where = [
                ...this.query_data.where.filter(item => item.id !== domain.id),
                domain
            ]
        } else {
            this.query_data.where.push(domain)
        }
        this.genQuery()
    }

    updateWhere(where) {
        where.active = !where.active
        this.genQuery()
    }

    onClickSheetType(type) {
        // set the new type
        this.state.selectedType = type;
        this._applyFieldLimits();
        if (this.query_data.anomaly_detection_enabled && !this.supportsAnomalyDetection) {
            this.query_data.anomaly_detection_enabled = false;
            this.state.anomalyMessage = false;
            this.state.anomalyCount = 0;
        }

        // regenerate chart preview
        this.genQuery();
        this.generateChart();
    }

    /**
     * Return an empty store for the builder fields a chart type cannot show.
     */
    _emptyHiddenFields() {
        return { dimension: [], measure: [], groupBy: [], orderBy: [] };
    }

    /**
     * Return how many dimensions, measures, group by and order by fields
     * a chart type can hold.
     */
    _fieldLimits(type) {
        switch (String(type || '').toLowerCase()) {
            case "gauge":
                return { dimension: 0, measure: 1, groupBy: 5, orderBy: 1 };
            case "kpi":
                return { dimension: 0, measure: 1, groupBy: 0, orderBy: 0 };
            case "pictorialbar":
                return { dimension: 1, measure: 2, groupBy: 5, orderBy: 1 };
            case "map":
            case "funnel":
            case "heatmap":
            case "regressionlinescatter":
                return { dimension: 1, measure: 1, groupBy: 5, orderBy: 1 };
            default:
                return { dimension: 1, measure: 5, groupBy: 5, orderBy: 1 };
        }
    }

    /**
     * Fit the builder fields to the selected chart type. Fields the chart
     * cannot show are kept in hiddenFields and come back when a chart that
     * can show them is selected; a field the user set since then wins over
     * the remembered one. With onlyEmptyZones, only zones the chart has no
     * room for at all are emptied.
     */
    _applyFieldLimits(onlyEmptyZones = false) {
        const limits = this._fieldLimits(this.state.selectedType[1]);
        const fieldKey = (field) => field.query || field.column || field.alias;
        for (const zone of Object.keys(limits)) {
            const visible = this.query_data[zone] || [];
            const visibleKeys = new Set(visible.map(fieldKey));
            const fields = [...visible, ...this.hiddenFields[zone].filter(field => !visibleKeys.has(fieldKey(field)))];
            const limit = onlyEmptyZones && limits[zone] ? fields.length : limits[zone];
            this.query_data[zone] = fields.slice(0, limit);
            this.hiddenFields[zone] = fields.slice(limit);
        }
    }

    async onDashboardSelect(config) {
        const conf = await this._nameGet(config[0].id)
        this.state.configs.push(conf)
        this.setTableSave()
        this.globalFilters()
    }

    async _nameGet(recordId) {
        const result = await this.orm.read("dashboard.config", [recordId], ["display_name"]);
        return { id: result[0].id, display_name: result[0].display_name };
    }

    dashboardDomain() {
        var ids = this.state.configs.map(item => item.id)
        return [["id", "not in", ids]]
    }

    /** Selected dashboards as Odoo tags (TagsList), removable like a many2many field. */
    get dashboardTags() {
        return this.state.configs.map(config => ({
            id: config.id,
            text: config.display_name,
            onDelete: () => this.onRemoveDashboard(config),
        }))
    }

    onRemoveDashboard(config) {
        this.state.configs = this.state.configs.filter(item => item.id !== config.id)
        this.unlinkList.configs.push(config.id)
    }

    get style() {
        // One object: a new one on every render would defeat the props comparison of GraphTile.
        return this._style
    }

    onDelete() {
        this.dialog.add(SheetDeleteDialog, {
            id: this.id,
            removeManually: this.removeManually.bind(),
            model: this.model,
            body: _t("Are you sure you want to delete %s?", this.state.name),
            onConfirm: () => {
                // Cover the sheet while it is torn down and the list reloads.
                this.state.savingMode = false
                this.state.loading = true
                this.action.doAction({
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'message': "Successfully Deleted",
                        'type': 'success',
                        'sticky': false,
                    }
                })
                browser.history.go(-1)
            }
        })
    }

    onFilterGroupCardClick(ev) {
        const key = ev.currentTarget.dataset.gfkey
        const rect = ev.currentTarget.getBoundingClientRect()
        const modalWidth = 280
        const modalHeight = 300
        const left = rect.right + 8
        const top = Math.min(rect.top, window.innerHeight - modalHeight - 16)
        this.state.filterModalPos = { top, left }
        this.state.activeFilterGroup = key
    }

    openFilterGroupModal(key) {
        this.state.activeFilterGroup = key
    }

    closeFilterGroupModal() {
        this.state.activeFilterGroup = null
    }

    onOptionClick(option, filter) {
        if (!option) return;
        this.filterOptions[filter] = {
            'global_filter_id': filter,
            'field': option.model.table + '.' + option.name,
            'name': option.label
        };
    }

    getGlobalFilters(type, relation) {
        // The filter modal asks for this on every render, once per global
        // filter: keep the answers until state.fields changes.
        const fields = this.state.fields
        const raw = toRaw(fields)
        const version = this.state.fieldsVersion
        const cache = this._globalFilterFields
        if (cache.fields !== raw || cache.version !== version) {
            cache.fields = raw
            cache.version = version
            cache.byKey = new Map()
        }
        const key = relation ? `${type}|${relation}` : `${type}|`
        let options = cache.byKey.get(key)
        if (!options) {
            options = relation
                ? fields.filter(item => item.field_type === type && item.model.relation === relation)
                : fields.filter(item => item.field_type === type)
            cache.byKey.set(key, options)
        }
        return options
    }

    getDefaultOption(options, filter) {
        var selectedOption = this.getSelectedOption(filter)
        if (selectedOption !== undefined) {
            return options.find(item => item.label === selectedOption.name)
        }
        ;
        const { code } = filter
        const primaryModel = this.state.models.find(m => m.linked_by && !m.linked_by.string)
            || this.state.models[0];
        const primaryTable = primaryModel ? primaryModel.table : null;
        const findField = (fieldName) => {
            if (primaryTable) {
                const primary = options.find(
                    item => item.name === fieldName && item.model && item.model.table === primaryTable
                );
                if (primary) {
                    return primary;
                }
            }
            const fallback = options.find(item => item.name === fieldName);
            return fallback;
        };
        const getOptions = () => {
            switch (code) {
                case "start-date":
                case "end-date":
                    return options.find(item => item.name === 'create_date');
                case "company":
                    return options.find(item => item.name === 'company_id');
                case "user":
                    return options.find(item => item.name === 'user_id');
                default:
                    return false;
            }
        }
        var option = getOptions()
        this.onOptionClick(option, filter.id)
        return option
    }

    getSelectedOption(filter) {
        if (this.filterOptions.length == undefined) {
            var value = Object.values(this.filterOptions).find(item => item.global_filter_id === filter.id);
            return value
        }
        return false
    }

    onClickDuplicate() {
        this.orm.call(this.model, 'duplicate_sheet', [this.id]).then(async rec_id => {
            if (rec_id) {
                this.saveManually(rec_id);
                this.id = rec_id;
                this.state.id = rec_id;
                this.isNewSheet = false;
                await this.updateData();
            }
        })
    }

    setContentEmpty() {
        var axis = [...this.query_data.groupBy, ...this.query_data.orderBy, ...this.query_data.measure, ...this.query_data.dimension, ...Object.values(this.hiddenFields).flat()]
        this.hiddenFields = this._emptyHiddenFields()
        axis.forEach(item => {
            if (item.id) {
                this.unlinkList.axis.push(item.id)
            }
        })
        this.state.models.forEach(item => {
            if (item.linked_by?.id) {
                this.unlinkList.tables.push(item.linked_by.id)
            }
        })
        this.query_data.where.forEach(item => {
            if (item.id) {
                this.unlinkList.where.push(item.id)
            }
        })
        this.state.models = []
        this.query_data.join = []
        this.query_data.joinData = []
        this.query_data.measure = []
        this.query_data.dimension = []
        this.query_data.where = []
        this.query_data.groupBy = []
        this.query_data.orderBy = []
        this.state.limit = false
    }

    onToggleQuery() {
        this.state.toggleQuery = !this.state.toggleQuery;
    }

    async onQueryChange(query) {
        try {
            this.isParsing = true;
            this.state.query = query;
            this.setContentEmpty()
            const parser = new SQLQueryParser(query);
            const parsedData = parser.parse();
            const tableAlias = {}
            if (!parsedData.joins) {
                this.isParsing = false;
                this.state.isCustomSQL = true;
                this.state.previewQuery = query;
                this.generateChart();
                return;
            }
            // Joins
            let modelsAdded = false
            try {
                for (var join of parsedData.joins) {
                    var alias = join.alias || join.join
                    var n_join = join.join
                    var split = this.splitJoinOnClause(n_join)
                    n_join = n_join.replace(`AS ${alias}`, '')
                    tableAlias[alias] = join.model
                    if (split) {
                        split.forEach(item => {
                            var [table, field] = item
                            var table_name = tableAlias[table] || table
                            n_join = n_join.replace(`${table}.${field}`, `${table_name}.${field}`)
                        })
                    }
                    join.join = n_join
                    // The field list is rebuilt once, after the loop.
                    modelsAdded = (await this.setModelFromTable(join, false)) || modelsAdded
                }
            } finally {
                if (modelsAdded) {
                    this.setFields()
                }
            }

            let parsingIncomplete = false;

            // Measure and Dimension
            parsedData.columns.forEach(column => {
                var [mode, col] = this.splitStringWithParentheses(column.column)
                let splitColMatches = col.match(/([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)/);
                if (!splitColMatches) {
                    parsingIncomplete = true;
                    return;
                }
                var table = splitColMatches[1];
                var field = splitColMatches[2];
                var table_name = tableAlias[table] || table
                if (table_name) {
                    var val_to_change = `${table}.${field}`
                    var val_new = `${table_name}.${field}`
                    column.column = column.column.replace(val_to_change, val_new)
                    column.query = column.query.replace(val_to_change, val_new)
                    col = col.replace(val_to_change, val_new)
                }
                var fieldData = this.state.fields.filter(item => {
                    return item.model.table == table_name && item.name == field
                })
                if (fieldData.length) {
                    const targetType = mode ? 'measure' : fieldData[0].type;
                    this.updateColumns(fieldData, column, targetType, mode, col)
                } else {
                    parsingIncomplete = true;
                }
            })
            // Sheet Filters
            parsedData.where.forEach(where => {
                Object.entries(tableAlias).forEach((alias) => {
                    var val_to_change = ` ${alias[0]}.`
                    var val_new = ` ${alias[1]}.`
                    where.domain = where.domain.replaceAll(val_to_change, val_new)
                })
                this.query_data.where.push(where)
            })
            // Group by
            parsedData.groupBy.forEach(groupBy => {
                let splitColMatches = groupBy.column.match(/([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)/);
                if (splitColMatches) {
                    var table = splitColMatches[1];
                    var field = splitColMatches[2];
                    var table_name = tableAlias[table] || table
                    var val_to_change = `${table}.${field}`
                    var val_new = `${table_name}.${field}`
                    groupBy.column = groupBy.column.replace(val_to_change, val_new)
                    groupBy.query = groupBy.query.replace(val_to_change, val_new)
                    var fieldData = this.state.fields.filter(item => {
                        return item.model.table == table_name && item.name == field
                    })
                    if (fieldData.length) {
                        this.updateColumns(fieldData, groupBy, 'groupBy')
                    } else {
                        parsingIncomplete = true;
                    }
                } else {
                    parsingIncomplete = true;
                }
            })
            // Order by
            parsedData.orderBy.forEach(orderBy => {
                let splitColMatches = orderBy.column.match(/([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)/);
                if (splitColMatches) {
                    var table = splitColMatches[1];
                    var field = splitColMatches[2];
                    var table_name = tableAlias[table] || table
                    var val_to_change = `${table}.${field}`
                    var val_new = `${table_name}.${field}`
                    orderBy.column = orderBy.column.replace(val_to_change, val_new)
                    orderBy.query = orderBy.query.replace(val_to_change, val_new)
                    var fieldData = this.state.fields.filter(item => {
                        return item.model.table == table_name && item.name == field
                    })
                    if (fieldData.length) {
                        this.updateColumns(fieldData, orderBy, 'orderBy')
                    } else {
                        parsingIncomplete = true;
                    }
                } else {
                    parsingIncomplete = true;
                }
            })
            // Limit
            this.state.limit = parsedData.limit || false

            // Sync join data
            var joinsArray = this.state.models.map(model => model.linked_by?.join).filter(item => item);
            var joinDataArray = this.state.models.map(model => {
                if (!model.linked_by) return null;
                var joinObj = { ...model.linked_by };
                joinObj.model_id = model.id;
                return joinObj;
            }).filter(item => item);

            this.query_data.join = joinsArray;
            this.query_data.joinData = joinDataArray;

            this.state.isCustomSQL = parsingIncomplete;
            this.state.previewQuery = query;
            this.isParsing = false;
            this.setTableSave()
            if (this.state.isCustomSQL) {
                this.generateChart();
            } else {
                this.genQuery();
            }
        } catch {
            this.isParsing = false;
            this.state.isCustomSQL = true;
            this.state.query = query;
            this.state.previewQuery = query;
            this.generateChart();
        }
    }

    splitStringWithParentheses(input) {
        input = input.trim();
        const firstParen = input.indexOf('(');
        const lastParen = input.lastIndexOf(')');
        if (firstParen > 0 && lastParen === input.length - 1) {
            const firstPart = input.substring(0, firstParen).trim();
            if (/^[a-zA-Z0-9_]+$/.test(firstPart)) {
                const secondPart = input.substring(firstParen + 1, lastParen).trim();
                return [firstPart, secondPart];
            }
        }
        return [false, input];
    }

    splitJoinOnClause(joinClause) {
        const regex = /JOIN\s+([\w_]+)\s+\bAS\b\s+([\w_]+)?\s+ON\s+([^]+?)(?=(?:JOIN|$))/ig;
        const matches = [...joinClause.matchAll(regex)];
        if (matches.length > 0) {
            const [, table, alias, onCondition] = matches[0];
            const [leftTable, leftField, rightTable, rightField] = onCondition.split(/[.=]/).map((part) => part.trim());
            return [
                [leftTable || table, leftField],
                [rightTable || (alias || table), rightField],
            ];
        }
        return null;
    }

    updateColumns(field, column, type, mode, innerCol) {
        var cur_field = field[0]
        var rawCol = `${cur_field.model.table}.${cur_field.name}`;
        var val = {
            query: column.query,
            alias: column.alias,
            column: column.column,
            raw_column: rawCol,
            monetaryInBase: (innerCol && innerCol !== rawCol) ? innerCol : false,
            value: mode ? `${mode}(${cur_field.label})` : cur_field.label,
            original_value: cur_field.label,
            id: false,
            type,
            field_type: cur_field.field_type
        }
        if (mode) {
            val.AGG = mode
        }
        if (!this.query_data[type].filter(item => item.query == val.query).length) {
            this.query_data[type].push(val)
        }
    }

    async onRelationalFieldDropped(ev) {
        const { type, field, axis } = ev.detail;
        if (type === 'dimension' && axis) {
            this.env.bus.trigger("CY:UPDATE_QUERY", { type: 'dimension_axis', data: axis });
        }
        const model = await this.orm.searchRead('ir.model', [['model', '=', field.relation]], ['id', 'name', 'model']);
        if (!model.length) {
            return;
        }
        this.dialog.add(FieldTraversalDialog, {
            title: _t("Select field from %s", field.label),
            model_id: model[0].id,
            base_label: field.label,
            targetType: type,
            onConfirm: (selection) => this._applyRelationalSelection(field, selection, type, axis),
        });
    }

    /**
     * Apply a relational field selection to an axis: add the join(s), build the
     * column, and push the axis entry. Extracted from the FieldTraversalDialog
     * onConfirm so both the manual wizard and programmatic callers (e.g. AI
     * chart-apply) go through the exact same, tested path.
     *
     * @param {Object} field     the base (many2one) field { column, label }
     * @param {Object} selection { field: selectedSubField, rootModel, path }
     * @param {String} type      axis type ('dimension' | 'measure' | ...)
     * @param {String|false} axis  'x' | 'y' | false
     */
    async _applyRelationalSelection(field, selection, type, axis) {
        const selectedField = selection.field;
        const rootModel = selection.rootModel;
        const path = selection.path || [];

        const mainFieldColumn = field.column;
        const [mainTable, mainFieldName] = mainFieldColumn.split('.');

        const joinSteps = [];
        if (rootModel && rootModel.table) {
            joinSteps.push({
                fromTable: mainTable,
                fieldName: mainFieldName,
                toTable: rootModel.table,
                toModelName: rootModel.name,
                toModelId: rootModel.id,
            });
        }
        path.forEach(step => {
            joinSteps.push({
                fromTable: step.fromTable,
                fieldName: step.fieldName,
                toTable: step.toTable,
                toModelName: step.toModelName,
                toModelId: step.toModelId,
            });
        });

        let modelsAdded = false;
        try {
            for (const step of joinSteps) {
                const joinStr = `JOIN ${step.toTable} ON ${step.toTable}.id = ${step.fromTable}.${step.fieldName}`;
                const existingModel = this.state.models.find(m => m.table === step.toTable);
                if (existingModel) {
                    if (existingModel.linked_by?.join && this._normalizeJoin(existingModel.linked_by.join) !== this._normalizeJoin(joinStr)) {
                        this.showMessage(_t('"%s" is already linked via a different path.', existingModel.name), "warning");
                    }
                    continue;
                }
                // The field list is rebuilt once, after the loop.
                modelsAdded = (await this.setModelFromTable({
                    name: step.toModelName,
                    model: step.toTable,
                    join: joinStr,
                    linked: true,
                    field: step.fieldName,
                    model_id: step.toModelId,
                }, false)) || modelsAdded;
            }
        } finally {
            if (modelsAdded) {
                this.setFields();
            }
        }

        const relModelTable = selectedField.table;
        const column = `${relModelTable}.${selectedField.name}`;
        const alias = column.replace('.', '_');
        const { query, monetaryInBase } = this._buildFieldQuery(column, alias, selectedField);

        const labelParts = [
            field.label,
            ...path.map(p => p.fieldLabel),
            selectedField.label,
        ].filter(Boolean);
        const val = {
            type,
            value: labelParts.join(" > "),
            alias,
            query,
            column,
            field_type: selectedField.type,
            is_json: selectedField.is_json || false,
            monetaryInBase,
            relational: {
                table: relModelTable,
                field: selectedField.name,
            }
        };

        if (!this.query_data[type].filter(item => item.query == val.query).length) {
            this.query_data[type].push(val);
        }
        this.env.bus.trigger("CY:SYNC_CHILDREN", {
            targetType: type,
            children: this.query_data[type],
            axis: axis || false,
        });
        this.genQuery();
    }

    _normalizeJoin(joinStr) {
        return (joinStr || "").replace(/\s+/g, ' ').trim().toLowerCase();
    }

    _buildFieldQuery(column, alias, field) {
        const companyId = user.activeCompany?.id;
        let query = `${column} AS ${alias}`;
        let monetaryInBase = false;
        if (field.is_json) {
            query = `${column} ->> 'en_US' AS ${alias}`;
        } else if (field.type === "monetary") {
            const modelName = column.split(".")[0];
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
            monetaryInBase = `ROUND(${column} / ${currency_rate}, 2)`;
            query = `${monetaryInBase} AS ${alias}`;
        }
        return { query, monetaryInBase };
    }

    /**
     * Add the model of `join.model` (a table name) to the sheet.
     * @param {Object} join - The join description.
     * @param {boolean} [rebuildFields=true] - Rebuild the field list now. A loop that adds
     *      several models passes false and calls setFields() once at the end: the rebuild
     *      covers the fields of every model, so doing it per model is quadratic.
     * @returns {Promise<boolean>} whether the model was added
     */
    async setModelFromTable(join, rebuildFields = true) {
        let added = false
        await this.orm.call('ir.model', 'get_model_from_table', [join.model]).then(model => {
            if (!this.state.models.map(mdl => mdl.id).includes(model.id)) {
                join.model = model.model
                join.name = model.name
                model.linked_by = join
                model.linked_by.string = join.linked ? this.getLinkString(join, model) : false
                Object.values(model.fields).forEach(field => {
                    field.model = model
                })
                this.state.models.push(model)
                added = true
                if (rebuildFields) {
                    this.setFields()
                }
            }
        })
        return added
    }

    onUpdate(data) {
        // The KpiSheet reports its settings whenever one of its effects runs, mostly with
        // the values it already reported: do not re-render the sheet (and, through the
        // `kpi` prop, the KpiSheet again) for those.
        const current = this.state.kpiValue
        const keys = data && Object.keys(data)
        if (current && keys && keys.length === Object.keys(current).length
            && keys.every(key => current[key] === data[key])) {
            return current
        }
        this.state.kpiValue = data
        return this.state.kpiValue
    }

    onClickDashboardPage(dashboard) {
        const selectedDashboard = this.sheet().querySelectorAll(dashboard)[0]
        this.sheet().querySelectorAll('.dashboard-note').forEach(div => {
            if (div !== selectedDashboard) {
                div.classList.remove('show');
            }
        });
        selectedDashboard.classList.add('show');
    }

    getLinkString(join, model) {
        if (!join.join) return false
        var link = join.join.replace(/join/ig, ' Linked by ')
        return link
    }

    onClickDeleteFilter(index, filterId) {
        this.query_data.where = this.query_data.where.filter((item, idx) => idx !== index);
        this.updateWhere(this.query_data.where)
        const isInteger = typeof filterId === 'number' && isFinite(filterId) && Math.floor(filterId) === filterId;
        if (filterId && isInteger) {
            this.orm.unlink("dashboard.sheet.filter", [filterId]);
        }
    }

    onClickEditFilter(where) {
        this.dialog.add(SheetFilterDomain, {
            where,
            isEdit: true,
            confirm: this.addWhere.bind(this),
            models: this.state.models,
            fields: this.state.fields
        })
    }

    goBack() {
        this.state.savingMode = false
        this.state.loading = true
        browser.history.go(-1)
        if (this.isNewSheet) {
            this.env.bus.trigger("PN:RLD")
        }
    }

    async changeRecord(event) {
        if (!this.id) {
            return
        }
        var index = this.navState.allRecords.findIndex(item => item === this.id)
        index = event === "fwd" ? index + 1 : index - 1
        if (index > this.navState.allRecords.length - 1) {
            index = 0
        } else if (index < 0) {
            index = this.navState.allRecords.length - 1
        }
        this.id = this.navState.allRecords[index]
        this.state.id = this.navState.allRecords[index]
        this.saveManually(this.id)
        this.navState.recordValue = index + 1
    }

    /**
     * Returns true when any active preset measure has no aggregate function
     * configured for ANY of its variables (i.e. all vars use scalar expressions).
     * In that case GROUP BY would produce invalid SQL, so we hide the drop zone.
     */
    get presetBlocksGroupBy() {
        const presetMeasures = this.query_data.measure.filter(m => m.isPreset);
        if (!presetMeasures.length) return false;

        return presetMeasures.some(m => {
            // Row-level presets never produce aggregates
            if (m.calculation_type === 'row') return true;

            // Aggregate presets: check if at least one variable has an agg function.
            // If NONE have one, then the formula is still non-aggregated.
            let configs;
            try {
                configs = typeof m.variable_configs === 'string'
                    ? JSON.parse(m.variable_configs)
                    : (m.variable_configs || []);
            } catch (e) {
                configs = [];
            }
            // If there are no variable configs at all, we cannot guarantee aggregation
            if (!configs.length) return true;
            const hasAnyAggregate = configs.some(vc => vc.aggregate && vc.aggregate.trim());
            return !hasAnyAggregate;
        });
    }

    get axis() {
        let x, y, group;
        switch (this.state.selectedType[1].toLowerCase()) {
            case "gauge":
            case "kpi":
                const dimensionAxis = this.query_data.dimension_axis
                x = dimensionAxis === 'y';
                y = !x;
                group = false;
                break;
            case "map":
                x = true;
                y = true;
                group = false;
                break;
            default:
                x = true;
                y = true;
                group = true;
        }
        return {
            x,
            y,
            group
        };
    }

    async onClickDiscard() {
        if (this.id) {
            // Revert to the saved DB state IN PLACE. soft_reload re-dispatches the
            // action, which loses the fullscreen chrome and brings the top navbar
            // back. Re-fetching reverts every config field and resets the dirty
            // baseline (via updateData → _markSaved) without leaving fullscreen.
            this.unlinkList = { axis: [], tables: [], where: [], configs: [] }
            await this.updateSheet()
        } else {
            // New, never-saved sheet: nothing in the DB to revert to.
            this.action.doAction("soft_reload")
        }
    }

    onClickNew() {
        // Cover the transition while the fresh sheet action is dispatched.
        this.state.savingMode = false
        this.state.loading = true
        this.removeManually()
        return this.action.doAction("cyllo_analytics.cyllo_dashboard_sheet", {
            target: "fullscreen",
        })
    }
}

// Define the template for the CylloSheet component
CylloSheet.template = "CylloSheet"
CylloSheet.components = {
    FieldList,
    ModelViewer,
    DropZone,
    SQLEditor,
    GraphTile,
    Many2XAutocomplete,
    Many2One,
    TagsList,
    BadgeTag,
    FieldAutoComplete,
    FieldAutoCompleteGlobal,
    KpiSheet,
    Table,
    Number,
    FieldTraversalDialog,
}
registry.category("actions").add("cy_analytic_sheet", CylloSheet);
