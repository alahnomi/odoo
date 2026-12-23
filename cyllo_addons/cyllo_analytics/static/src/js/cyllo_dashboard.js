/** @odoo-module **/
import { proxy, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { NoteDialog } from "./note_dialog"
import { useService, useBus } from "@web/core/utils/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { ConfigurationDialog } from "./configuration_dialog";
import { MenuDialog } from "./menu_dialog_box";
import { DeleteDialog } from "./delete_dialog_box";
import { ThemeMaker } from "./theme_maker";
import { ExplainAIModal } from "./explain_with_ai/explain_with_ai_modal"
import { ExplainAnomalyModal } from "./explain_anomaly/explain_anomaly_modal"
import { CyAnalyticMixin } from "@cyllo_analytics/js/mixin/cy_dashboard_mixin"
import { render, useLayoutEffect } from "@web/owl2/utils";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { GraphTile } from "@cyllo_analytics/js/presentation/components/graph_tile";
import { useResize } from "@cyllo_analytics/js/use_resize"
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { KpiSheet } from "@cyllo_analytics/js/KpiSheet";
import { Table } from "@cyllo_analytics/js/table/table";
import { KpiSheetChart } from "@cyllo_analytics/js/kpi_sheet_chart";
import { _t } from "@web/core/l10n/translation";
import { SheetDeleteDialog } from "./cyllo_sheet";
import { AlertConfigurationDialog } from "./alert_configuration_dialog";
import { useDebounced } from "@web/core/utils/timing";
import { loadHtml2canvas, loadJsPdf } from "./lazy_libs";
const {Component, onMounted, onPatched, onWillStart, status, onWillUnmount} = owl;

/**
 * Parse a bracketed literal such as `[1, 2]`, `['a', 'b']` or `['say "hi"']`
 * without eval(). The text may use single or double quotes. Handled: nested
 * lists (one trailing comma allowed), quoted strings with the usual
 * backslash escapes, decimal numbers (sign, fraction, exponent) and the
 * words true / false / null.
 *
 * It returns what eval() returned for every one of those. Anything else is
 * returned as the same string it was given, never executed: that is also
 * what the old `try { eval(text) } catch {}` ended up with whenever eval()
 * threw. Python's True / False / None are not accepted, because eval()
 * threw on them too (they are not JavaScript names).
 *
 * @param {string} text
 * @returns {*} the parsed value, or `text` itself when it is not one of the above
 */
function parseBracketedLiteral(text) {
    const n = text.length;
    let i = 0;
    const fail = () => {
        throw new SyntaxError("unsupported literal");
    };
    const skipSpaces = () => {
        while (i < n && /\s/.test(text[i])) {
            i++;
        }
    };
    const hex = (width) => {
        const digits = text.slice(i, i + width);
        if (digits.length !== width || !/^[0-9a-fA-F]+$/.test(digits)) fail();
        i += width;
        return parseInt(digits, 16);
    };
    const SIMPLE_ESCAPES = { n: "\n", r: "\r", t: "\t", b: "\b", f: "\f", v: "\v" };
    const readString = () => {
        const quote = text[i++];
        let out = "";
        for (;;) {
            if (i >= n) fail();
            const ch = text[i++];
            if (ch === quote) return out;
            if (ch === "\n" || ch === "\r") fail();
            if (ch !== "\\") {
                out += ch;
                continue;
            }
            const esc = text[i++];
            if (esc === undefined || esc === "\n" || esc === "\r") fail();
            if (esc in SIMPLE_ESCAPES) out += SIMPLE_ESCAPES[esc];
            else if (esc === "x") out += String.fromCharCode(hex(2));
            else if (esc === "u" && text[i] === "{") {
                const end = text.indexOf("}", i);
                if (end < 0) fail();
                const digits = text.slice(i + 1, end);
                if (!/^[0-9a-fA-F]+$/.test(digits) || parseInt(digits, 16) > 0x10ffff) fail();
                out += String.fromCodePoint(parseInt(digits, 16));
                i = end + 1;
            } else if (esc === "u") out += String.fromCharCode(hex(4));
            else if (esc >= "1" && esc <= "9") fail(); // octal escapes are errors in strict code
            else if (esc === "0") {
                if (/[0-9]/.test(text[i] ?? "")) fail();
                out += "\0";
            } else out += esc; // \' \" \\ and any other character stand for themselves
        }
    };
    const NUMBER = /[+-]?(?:(?:0|[1-9]\d*)(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/y;
    const WORDS = { true: true, false: false, null: null };
    const readValue = (depth) => {
        if (depth > 64) fail();
        const ch = text[i];
        if (ch === "'" || ch === '"') return readString();
        if (ch === "[") {
            i++;
            const items = [];
            skipSpaces();
            while (text[i] !== "]") {
                items.push(readValue(depth + 1));
                skipSpaces();
                if (text[i] === ",") {
                    i++;
                    skipSpaces();
                } else if (text[i] !== "]") {
                    fail();
                }
            }
            i++;
            return items;
        }
        NUMBER.lastIndex = i;
        const num = NUMBER.exec(text);
        if (num) {
            i += num[0].length;
            return Number(num[0]);
        }
        const word = /[A-Za-z]+/y;
        word.lastIndex = i;
        const found = word.exec(text);
        if (found && Object.hasOwn(WORDS, found[0])) {
            i += found[0].length;
            return WORDS[found[0]];
        }
        return fail();
    };
    try {
        skipSpaces();
        const value = readValue(0);
        skipSpaces();
        return i === n ? value : text;
    } catch {
        return text;
    }
}

/**
 * Value of the right-hand side of one condition of a filter's stored
 * `domain` text (a SQL fragment such as `sale_order.state IN ('sale', 'done')`),
 * for the Odoo domain built in openRecord. Quoted text loses its quotes;
 * a parenthesised list becomes an array; any other text is kept as it is.
 *
 * @param {string} rhs - the text after the operator, already trimmed
 * @returns {*}
 */
export function parseFilterRhs(rhs) {
    if (rhs.startsWith("'") && rhs.endsWith("'")) {
        rhs = rhs.slice(1, -1);
    }
    if (rhs.includes('(') && rhs.includes(')')) {
        rhs = rhs.replace(/\(/g, '[').replace(/\)/g, ']');
        try {
            rhs = JSON.parse(rhs.replace(/'/g, '"'));
        } catch (e) {
            rhs = parseBracketedLiteral(rhs);
        }
    }
    return rhs;
}

export class CylloDashboard extends CyAnalyticMixin(Component) {
    /** Class for creating a dashboard component */
    setup() {
        super.setup();
        this._t = _t;  // expose for template-side translation of dynamic labels
        this.tourService = useService("tour_service");
        // The window "resize" event fires on every frame of a drag. The first
        // event is handled at once (useResize also calls this on mount), the
        // rest are folded into one call when the burst ends, so the whole
        // dashboard re-renders once instead of once per event.
        useResize(() => this.container(), useDebounced((width) => this.resizeContainer(width), 100, { immediate: true, trailing: true }));
        this.filter_dropdown = signal.ref()
        this.graph = signal.ref()
        this.container = signal.ref()
        this.items = []
        this.dialogService = useService("dialog")
        this.notification = useService("notification")
        this.ui = proxy(useService("ui"))
        // Whether Cyllo AI is configured is only needed when an anomaly point
        // is clicked, so it is asked then (see _isAiConfigured), not at load.
        this._aiConfiguredPromise = null
        this.vals = []
        this.chartImages = {}
        this.refreshObject = {
            refresh: false,
            currentLen: 0
        }
        useBus(this.env.bus, "SIDEBAR_MENU_TOGGLE", ({ detail: { isSidebarOn } }) => {
            /*
            * To Resize the charts when the menu is toggled
            */
            if (!this.state.originalWidth) {
                this.state.originalWidth = this.state.width
            }
            const ref = this.__owl__.bdom.parentEl
            const { width } = ref.getBoundingClientRect()
            const adjWidth = (width * 0.95) / 12
            this.state.width = isSidebarOn ? this.state.originalWidth : adjWidth
            setTimeout(() => {
                if (status(this) !== "destroyed") {
                    this.env.bus.trigger("REFRESH_GRAPH") //Force Render
                }
            }, 100)
        })
        useLayoutEffect(() => {
            this.env.bus.trigger("REFRESH_GRAPH")
        }, () => [this.state.width, this.ui.size]);
        useLayoutEffect(() => {
            const bannerEl = this.dashboard().querySelector('.o_pj_dashboard');
            var root = document.querySelector(':root');
            if (this.bannerState.banner.length) {
                const rawImage = this.bannerState.banner[0].image_1920;
                const image_1920 = rawImage && typeof rawImage === 'object' ? rawImage.content : rawImage;
                if (!image_1920) {
                    return root?.style.setProperty('--banner-image-url', `url('')`);
                }
                const imageUri = `data:image/svg+xml;base64,${image_1920}`;
                fetch(imageUri)
                    .then(response => response.text())
                    .then(svgData => {
                        const parser = new DOMParser();
                        const svgDoc = parser.parseFromString(svgData, 'image/svg+xml');
                        var {
                            theme_color_ids: newColors, title
                        } = this.themeState.theme
                        newColors = newColors.slice(1, newColors.length - 1);
                        for (let i = 0; i <= 7; i++) {
                            const circles = svgDoc.querySelectorAll(`.st${i}`);
                            if (circles.length) {
                                circles.forEach((circle) => {
                                    var index = i >= newColors.length ? Math.floor(Math.random() * newColors.length) : i;
                                    var color = newColors[index] == title ? newColors[Math.floor(Math.random() * newColors.length)] : newColors[index]
                                    circle.style.fill = color;
                                });
                            }
                        }
                        const serializedSvg = new XMLSerializer().serializeToString(svgDoc);
                        const modifiedImageUri = `data:image/svg+xml;base64,${btoa(serializedSvg)}`;
                        root?.style.setProperty('--banner-image-url', `url(${modifiedImageUri})`);
                    })
                    .catch(error => {
                        console.error('Error fetching SVG data:', error);
                    });
            } else {
                root?.style.setProperty('--banner-image-url', `url('')`);
            }
        }, () => [this.bannerState.banner, this.themeState.theme?.theme_color_ids]);

        this.is_subAction = this.props.action.context.is_subAction || false;
        onMounted(async () => {
            this.state.globalFilters = await this.orm.searchRead('dashboard.global.filter', [
                ['dashboard_config_id', '=', this.id]
            ])
            if (!this.sortedItems.length && !this.is_subAction) {
                this.state.showInfo = true;
            }
            if (this.container()) {

                const resolveWidth = () => {
                    const els = [this.container(), this.graph(), this.dashboard()];
                    for (const el of els) {
                        const w = el?.clientWidth || el?.offsetWidth;
                        if (w) return w;
                    }
                    // Last resort: viewport minus the app sidebar (~250px).
                    return Math.max(window.innerWidth - 250, 320);
                };
                const setGridVars = (w) => {
                    const col = Math.round(w / 12);
                    this.container().style.setProperty('--cy-grid-col-px', `${col}px`);
                    this.container().style.setProperty('--cy-grid-row-px', `${col}px`);

                    if (this.state.width !== col) this.state.width = col;
                };

                setGridVars(resolveWidth());
                const updateGridVars = () => {
                    if (!this.container()) return;
                    setGridVars(resolveWidth());
                    if (!this.state.gridReady) {
                        clearTimeout(this._gridReadyTimer);
                        this._gridReadyTimer = setTimeout(() => {
                            if (status(this) === 'destroyed') return;
                            setGridVars(resolveWidth());
                            this.state.gridReady = true;
                            // Hold the overlay (gridRevealed) until the charts have
                            // actually finished painting — see _armReveal/_tryReveal.
                            this._armReveal();
                        }, 100);
                    }
                };
                updateGridVars();
                this._containerResizeObs = new ResizeObserver(updateGridVars);
                this._containerResizeObs.observe(this.container());
                this._gridReadyFallback = setTimeout(() => {
                    if (status(this) !== 'destroyed' && !this.state.gridReady) {
                        setGridVars(resolveWidth());
                        this.state.gridReady = true;
                        this._armReveal();
                    }
                }, 2000);
                this._gridSettleTimer = setTimeout(() => {
                    if (status(this) !== 'destroyed') setGridVars(resolveWidth());
                }, 450);
            }
        })
        onWillUnmount(() => {
            if (this._containerResizeObs) {
                this._containerResizeObs.disconnect();
            }
            clearTimeout(this._gridReadyTimer);
            clearTimeout(this._gridReadyFallback);
            clearTimeout(this._gridSettleTimer);
            clearTimeout(this._chartSettleTimer);
            clearTimeout(this._revealCapTimer);
        })
        // A KPI finishing its fetch decrements kpiPending (mixin). Re-evaluate the
        // reveal so the overlay can lift once the last KPI/chart is done.
        useBus(this.env.bus, 'KPI_LOADED', () => this._tryReveal())
        onWillStart(async () => {
            // Only the name is shown (and the id, always returned) in the
            // dashboard switcher; the other fields include image binaries.
            this.state.sources = await this.orm.searchRead('dashboard.config', [], ['name'])
        })
        this.positions = {
            x: 0,
            y: 0,
            w: 0,
            h: 0,
            ft: true,
            maxH: [],
            maxHVal: { 0: [0] },
            colFill: new Array(12).fill(0),
            cache: {}
        }
        this.firstLine = true
        useLayoutEffect(() => {
            this.dashboard().style.backgroundColor = this.themeState.theme.background
        }, () => [this.themeState.theme])

        // Auto-refresh heartbeat every 2 minutes. A hidden tab skips the tick
        // (every chart tile would run its SQL for nobody to see) and catches
        // up when the tab is shown again. "heartbeat" lets tiles that are
        // scrolled out of view skip it too (see GraphTile).
        useLayoutEffect(() => {
            let missedTick = false;
            const refresh = () => {
                if (status(this) !== "destroyed") {
                    this.env.bus.trigger("REFRESH_GRAPH", { type: "refresh_graph", heartbeat: true });
                }
            };
            const interval = setInterval(() => {
                if (document.hidden) {
                    missedTick = true;
                    return;
                }
                missedTick = false;
                refresh();
            }, 120000);
            const onVisibilityChange = () => {
                if (!document.hidden && missedTick) {
                    missedTick = false;
                    refresh();
                }
            };
            document.addEventListener("visibilitychange", onVisibilityChange);
            return () => {
                clearInterval(interval);
                document.removeEventListener("visibilitychange", onVisibilityChange);
            };
        }, () => []);

        // The container's min-height is derived from the cards' geometry, and
        // t-att-style (cardContainerStyle) wipes it whenever that string
        // changes. So it only needs recomputing when the string's inputs, the
        // set of cards or the layout breakpoint change - not on every render,
        // which forced a layout read of every card each time.
        useLayoutEffect(() => {
            if (!this.container()) return;
            if (!this.state.gridRevealed || this.state.kpiPending > 0) return;
            const cards = this.container().querySelectorAll('.cy_analytics_chart_container_absolute');
            if (!cards.length) return;
            let maxBottom = 0;
            cards.forEach(card => {
                maxBottom = Math.max(maxBottom, card.offsetTop + card.offsetHeight);
            });
            this.container().style.minHeight = `${maxBottom + 16}px`;
        }, () => [
            this.state.gridRevealed,
            this.state.kpiPending,
            this.state.width,
            this.state.showInfo,
            this.state.sortedItems,
            this.state.sortedItems?.length,
            this.ui.size,
        ]);

        // Positions given to tiles that had none are saved once the render
        // that produced them is on screen (see computeStyle), not from inside
        // the render itself.
        this._pendingPositions = [];
        const flushPositions = () => {
            const pending = this._pendingPositions.splice(0);
            for (const [sheetId, vals] of pending) {
                this.orm.call("dashboard.sheet", "set_sheet_position", [sheetId, this.id], vals);
            }
        };
        onMounted(flushPositions);
        onPatched(flushPositions);
    }

    closeFilterSidebar() {
        this.state.optionClass = 'collapse-filter'
        this.state.options = []
        this.state.currentItem = false
    }

    get opacityClass() {
        return this.state.showInfo ? "cy_analytics_opacity_d" : "cy_analytics_opacity_u";
    }

    /**
     * Inline style for the grid container. The --cy-grid-*-px vars MUST live in this
     * binding (not only via setProperty): t-att-style rewrites the element's whole
     * style attribute on every re-render, which would wipe any vars set imperatively
     * and drop every card to the 60px fallback (the congested layout). state.width
     * holds the resolved column px (see setGridVars / resizeContainer).
     */
    get cardContainerStyle() {
        const w = this.state.width || 60;
        const vars = `--cy-grid-col-px:${w}px;--cy-grid-row-px:${w}px;`;
        // The empty state (showInfo) has no loading overlay -- the overlay only shows
        // when there are items -- so it must not take the loading min-height either.
        const loading = !this.state.showInfo
            && (!this.state.gridRevealed || this.state.kpiPending > 0);
        // 100% = the content box of the scroll parent (.cy_analytics_dashboard_graph),
        // which fills whatever the action area gives the dashboard. A fixed
        // `100dvh - N` here is wrong as soon as anything else takes room above it
        // (the test-database banner): the container ends up taller than its parent and
        // flashes a vertical scrollbar until the grid is revealed. 100% can't overshoot.
        return loading
            ? `position:relative;min-height:100%;${vars}`
            : `position:relative;${vars}`;
    }

    resizeContainer(width) {
        if (!this.container()) return;
        const w = this.container().clientWidth || this.container().offsetWidth || width;
        if (!w) return;
        const col = Math.round(w / 12);
        this.state.width = col;
        this.container().style.setProperty('--cy-grid-col-px', `${col}px`);
        this.container().style.setProperty('--cy-grid-row-px', `${col}px`);
    }

    getDate(key) {
        return this.timFrameState[`date_${key}`]
    }

    setCustomDate(id, value) {
        const date = moment(value).format(this.dateFormats.actual)
        var id_o = id === "date_0" ? "date_1" : "date_0"
        if ((id == "date_0" && date > this.timFrameState[id_o]) || (id == "date_1" && date < this.timFrameState[id_o])) {
            this.notification.add(_t("The start date cannot be greater than the end date"), {
                type: "warning",
            });
            return;
        }
        this.timFrameState[id] = date
        var key = id === "date_0" ? "start-date" : "end-date"
        this.filters[key] = date
    }

    get timFrameDisplayName() {
        for (const [key, value] of Object.entries(this.TimeFrame)) {
            if (value === this.timFrameState.selected) return key
        }
    }

    get filterDateLabel() {
        const d0 = this.filterData?.date_0;
        const d1 = this.filterData?.date_1;
        if (!d0 || !d1) return 'Filters';
        const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        const fmt = (s) => {
            const [y, m, d] = s.split('/');
            return `${d} ${months[+m - 1]} ${y.slice(2)}`;
        };
        return `${fmt(d0)} - ${fmt(d1)}`;
    }

    timeFrameChange(ev) {
        var value = ev.target.value
        this.timFrameState.selected = value
        if (value !== "custom") {
            var flag = !['quarter_l', 'month_l', 'year_l'].includes(value)
            value = value.split("_")[0]
            this.dateOrder(flag, value)
        }
    }

    sourceDashboard(dashboard) {
        this.actionService.doAction({
            target: "current",
            tag: "cy_analytic_dashboard",
            type: "ir.actions.client",
            context: {
                rec_id: dashboard.id
            }
        })
    }

    /**
     * Fetch data for the dashboard.
     */
    fetchData() {
    }

    /**
     * Explain the dashboard with AI.
     * @returns {Promise} - A promise for performing the action.
     */
    explainWithAI(options) {
        this.dialogService.add(ExplainAIModal, {
            options,
            theme: this.themeState.theme,
            currentTheme: this.themeState.currentTheme,
        })
    }

    /**
     * Whether a real Cyllo AI configuration exists. The server is asked on the
     * first call, and the answer is kept as a promise, so every later call (and
     * every call made while the first is still in flight) shares that one
     * request. A failed request is not kept, so the next click asks again; for
     * that click the answer is "not configured", which is what the flag
     * stayed at when the load-time request failed.
     * @returns {Promise<boolean>}
     */
    _isAiConfigured() {
        if (!this._aiConfiguredPromise) {
            this._aiConfiguredPromise = this.orm
                .call("dashboard.sheet", "is_cyllo_ai_configured", [])
                .catch((error) => {
                    this._aiConfiguredPromise = null;
                    console.error("dashboard: could not check the Cyllo AI configuration", error);
                    return false;
                });
        }
        return this._aiConfiguredPromise;
    }

    /**
     * Opens the AI explanation for a point GraphTile flagged as a
     * statistical anomaly — a fresh, on-demand call, independent of any
     * rule engine or fixed cause list.
     */
    async onAnomalyPointClick(point) {
        const aiConfigured = await this._isAiConfigured();
        if (status(this) === "destroyed") {
            return;
        }
        const item = aiConfigured
            && (this.state.sortedItems || []).find((i) => i.id === point.sheet_id);
        if (item) {
            let measuresList = item.measure;
            if (typeof measuresList === 'string') {
                try {
                    measuresList = JSON.parse(measuresList);
                } catch (e) {
                    measuresList = JSON.parse(measuresList.replaceAll("'", '"'));
                }
            }
            const measureAliases = (measuresList || []).map(m => typeof m === 'object' ? m.alias : m);
            const measureNames = (Array.isArray(measuresList) ? measuresList : []).reduce((acc, m) => {
                if (typeof m === 'object' && m.isPreset) acc[m.alias] = m.value;
                return acc;
            }, {});
            this.dialogService.add(ExplainAIModal, {
                anomalyPoint: point,
                chartData: {
                    data: item.data || [],
                    name: item.name,
                    measures: measureAliases,
                    measureNames,
                    dimension: item.dimension,
                    dimension_axis: item.dimension_axis,
                    type: item.type,
                    color_mappings: item.color_mappings || [],
                    annotations: item.annotations || [],
                    anomaly_points: item.anomaly_points || [],
                    anomaly_color: item.anomaly_color,
                },
                theme: this.themeState.theme,
                currentTheme: this.themeState.currentTheme,
            });
            return;
        }
        this.dialogService.add(ExplainAnomalyModal, { point })
    }

    computeStyle(item) {
        const unit = this.state.width
        const toggleClass = 'cy_analytics_chart_container_absolute'
        const sheetPosition = item.dashboard_sheet_option_ids
        let graph_height, graph_width, x, y
        const { height, width } = this.getChartSizes(item.type)
        if (item.id in this.positions.cache) {
            ({
                graph_height,
                graph_width,
                x,
                y
            } = this.positions.cache[item.id])
        } else {
            if (sheetPosition?.length) {
                ({
                    graph_height,
                    graph_width,
                    x,
                    y
                } = sheetPosition[0].attributes)
                // Enforce per-type minimums immediately so stale 1×1 DB values
                // don't corrupt the layout accumulator or the cache.
                if (item.type === 'kpi') {
                    const _minH = item.kpi_target ? 2 : 1;
                    graph_width = Math.max(graph_width || 3, 3);
                    graph_height = Math.max(graph_height || _minH, _minH);
                } else {
                    graph_width = Math.max(graph_width || 3, 3);
                    graph_height = Math.max(graph_height || 3, 3);
                }
                if (this.positions.w && !x) {
                    this.positions.w = 0
                }
            } else {
                graph_height = height
                graph_width = width
                if (item.type === 'kpi') {
                    const _kpiMinH = item.kpi_target ? 2 : 1
                    graph_width = Math.max(graph_width, 3)
                    graph_height = Math.max(graph_height, _kpiMinH)
                }
                x = this.positions.w + graph_width > 12 ? 0 : this.positions.w
                if (this.positions.w && !x) {
                    this.positions.w = 0
                    const newY = this.positions.maxHVal[this.positions.y]
                    y = Math.max(...newY) + this.positions.y
                } else {
                    y = this.positions.y
    const bottomOf = ([key, items]) =>
        items.map(item => item + parseInt(key, 10));
    const rows = Object.entries(this.positions.maxHVal);
    // Whether to drop to a new row is decided by the *other*
    // rows: a tile in this one is what we would sit beside, and
    // counting it here would push every tile onto a row of its
    // own and undo the packing entirely.
    const others = rows
        .filter(([key]) => parseInt(key, 10) !== y)
        .flatMap(bottomOf);
    if (others.some(value => value > y)) {
        // Where to drop to is a different question, and must
        // count every row including this one. Measuring only the
        // others put a new tile at the bottom of its neighbours
        // while the row it was leaving reached further down - so
        // a chart added to a dashboard whose last row is taller
        // than the rest lands on top of it. Which is the whole
        // bug: the trigger and the destination were reading two
        // different sets of tiles.
        y = Math.max(...rows.flatMap(bottomOf))
        x = 0
        this.positions.w = 0
    }
}
            }
            this.positions.x = x
            this.positions.y = y
            this.positions.w += graph_width
            this.positions.h = graph_height
            if (this.positions.maxHVal[y]) {
                this.positions.maxHVal[y].push(graph_height)
            } else this.positions.maxHVal[y] = [graph_height]
            if (!sheetPosition?.length && !(item.id in this.positions.cache)) {
                // Saved after the render, see flushPositions in setup().
                this._pendingPositions.push([item.id, {
                    x,
                    y,
                    graph_width,
                    graph_height
                }])
            }
        }

        const attributes = {
            graph_height,
            graph_width,
            x,
            y
        }
        if (item.type === 'kpi') {
            graph_width = Math.max(graph_width || 3, 3);
            const kpiMinH = item.kpi_target ? 2 : 1;
            graph_height = Math.max(graph_height || kpiMinH, kpiMinH);
        } else if (item.type !== 'table') {
            graph_width = Math.max(graph_width || 3, 3);
            graph_height = Math.max(graph_height || 3, 3);
        } else if (item.type === 'table') {
            graph_width = Math.max(graph_width || 3, 3);
            graph_height = Math.max(graph_height || 3, 3);
        }

        this.positions.cache[item.id] = attributes
        const GAP = 4;
        let style;
        style = {
            height: `calc(${graph_height} * var(--cy-grid-row-px, 60px) - ${GAP * 2}px);`,
            width: `calc(${graph_width} * var(--cy-grid-col-px, 60px) - ${GAP * 2}px);`,
            top: `calc(${y} * var(--cy-grid-row-px, 60px) + ${GAP}px);`,
            left: `calc(${x} * var(--cy-grid-col-px, 60px) + ${GAP}px);`,
        }
        this.refreshObject.currentLen++
        return {
            style,
            toggleClass,
            attributes
        }
    }

    /**
     * Edit the dashboard.
     * @returns {Promise} - A promise for performing the action.
     */
    onEdit() {
        if (this.state.showInfo) return;
        return this.actionService.doAction({
            target: "current",
            tag: "edit_dashboard",
            type: "ir.actions.client",
            context: {
                rec_id: this.id
            }
        })
    }

    getRecordModel(item, kpi = false) {
        if (kpi?.model) {
            return kpi.model;
        }
        const tables = item?.table_ids || [];
        const primaryTable = tables.find((table) => !table.linked && table.model) || tables.find((table) => table.model);
        return primaryTable?.model || false;
    }

    openRecord(kpi, item) {
        const resModel = this.getRecordModel(item, kpi);
        if (!resModel) {
            return;
        }
        var {
            filter_ids,
            sheet_filter_ids
        } = item
        const tables = item.table_ids || [];
        const tableJoinMap = {};
        tables.forEach(t => tableJoinMap[t.name] = t);

        const buildRelationPath = (tableName) => {
            const table = tableJoinMap[tableName];
            if (!table || !table.linked) return "";
            const match = table.join.match(/ON\s+[\w_]+\.id\s*=\s*([\w_]+)\.([\w_]+)/i);
            if (match) {
                const parentTable = match[1];
                const fieldName = match[2];
                const parentPath = buildRelationPath(parentTable);
                return parentPath ? `${parentPath}.${fieldName}` : fieldName;
            }
            return "";
        };

        const primaryTable = tables.find(t => !t.linked) || tables[0];
        const primaryTableName = resModel.replace(/\./g, '_');

        var domain = [];
        // 1. Implicit Relational Filters (INNER JOIN Simulation)
        const addedRelationalPaths = new Set();
        tables.forEach(table => {
            if (table.linked) {
                const path = buildRelationPath(table.name);
                if (path && !addedRelationalPaths.has(path)) {
                    domain.push([path, '!=', false]);
                    addedRelationalPaths.add(path);
                }
            }
        });

        // 2. Global Filters (ANDed)
        for (const filter of sheet_filter_ids) {
            const code = filter.global_filter_id.code;
            const operator = filter.global_filter_id.operator;
            const val = this.filters[code];
            if (val !== undefined && val !== null && (Array.isArray(val) ? val.length : true)) {
                let field = filter.field;
                if (field.includes('.')) {
                    const [table, col] = field.split('.');
                    if (table === primaryTableName || tableJoinMap[table]) {
                        const path = buildRelationPath(table);
                        field = path ? `${path}.${col}` : col;
                    } else {
                        field = col; // Fallback
                    }
                }
                domain.push([field, operator, val]);
            }
        }

        // 3. Item Filters (Internal ORs, External ANDs)
        filter_ids = filter_ids.filter(item => item.is_active);
        for (const { domain: filterD } of filter_ids) {
            const parts = filterD.split(" OR ");
            if (parts.length > 1) {
                for (let i = 0; i < parts.length - 1; i++) {
                    domain.push('|');
                }
            }
            for (const part of parts) {
                const match = part.match(/^(.*?)\s*(=|!=|>|<|>=|<=|IN|NOT\s+IN)\s*(.*)$/i);
                if (match) {
                    let lhs = match[1].trim();
                    if (lhs.includes('.')) {
                        const [table, col] = lhs.split('.');
                        if (table === primaryTableName || tableJoinMap[table]) {
                            const path = buildRelationPath(table);
                            lhs = path ? `${path}.${col}` : col;
                        } else {
                            lhs = col; // Fallback
                        }
                    }
                    const opr = match[2].trim().toLowerCase();
                    const rhs = parseFilterRhs(match[3].trim());
                    domain.push([lhs, opr, rhs]);
                }
            }
        }

        // 4. MAX Aggregation Support
        const chartItem = this.ChartData.data.find(d => d.id === item.id);
        const maxMeasure = (item.axis_ids || []).find(a => a.type === 'measure' && a.aggregate_func === 'MAX');
        const dimension = (item.axis_ids || []).find(a => a.type === 'dimension');

        if (maxMeasure && dimension && chartItem && chartItem.data && chartItem.data.length) {
            const getOdooField = (colPath) => {
                if (colPath.includes('.')) {
                    const [table, col] = colPath.split('.');
                    if (table === primaryTableName || tableJoinMap[table]) {
                        const path = buildRelationPath(table);
                        return path ? `${path}.${col}` : col;
                    }
                    return col;
                }
                return colPath;
            }

            const dimField = getOdooField(dimension.column);
            const msrField = getOdooField(maxMeasure.column);
            const maxDomain = [];

            // Add OR prefixes
            if (chartItem.data.length > 1) {
                for (let i = 0; i < chartItem.data.length - 1; i++) {
                    maxDomain.push('|');
                }
            }

            chartItem.data.forEach(row => {
                const dimVal = row[dimension.alias];
                const msrVal = row[maxMeasure.alias];
                if (dimVal !== undefined && dimVal !== null) {
                    maxDomain.push('&', [dimField, '=', dimVal], [msrField, '=', msrVal]);
                } else {
                    maxDomain.push('&', [dimField, '=', false], [msrField, '=', msrVal]);
                }
            });

            if (maxDomain.length) {
                domain.push(...maxDomain);
            }
        }
        return this.actionService.doAction({
            name: _t("My Dashboard"),
            type: 'ir.actions.act_window',
            res_model: resModel,
            view_mode: 'list,form,calendar',
            views: [
                [false, 'list'],
                [false, 'form']
            ],
            domain,
            target: 'current',
        });
    }

    hideDropdown() {
        var sheet_conf = this.graph().querySelector('.cy_analytics_stack_item').querySelectorAll('.dropdown')
        for (const elem of sheet_conf) {
            if (!elem.style.display) {
                elem.style.display = 'none';
            } else {
                elem.style.display = 'block';
            }
        }
    }

    async exportPDF(type) {
        this.state.isPrinting = true;
        // The export libraries are not part of the backend bundle; start
        // fetching them now so the download overlaps with the charts painting.
        const exportLibs = Promise.all([loadHtml2canvas(), loadJsPdf()]);
        exportLibs.catch(() => {}); // reported below, once the charts are ready

        // Force-render all charts that haven't scrolled into view yet,
        // then wait for every chart's ECharts 'finished' event before capturing.
        const chartReadyPromises = [];
        const onChartReady = (ev) => chartReadyPromises.push(ev.detail.ready);
        this.env.bus.addEventListener('CHART_PRINT_READY', onChartReady);
        this.env.bus.trigger('FORCE_RENDER_ALL_CHARTS');
        this.env.bus.removeEventListener('CHART_PRINT_READY', onChartReady);
        await Promise.all(chartReadyPromises);

        let html2canvas, JsPDF;
        try {
            [html2canvas] = await exportLibs;
            // jsPDF 1.5.x publishes window.jsPDF; newer builds window.jspdf.jsPDF.
            JsPDF = window.jspdf?.jsPDF || window.jsPDF;
            if (!html2canvas || !JsPDF) {
                throw new Error("export libraries are not available");
            }
        } catch (error) {
            console.error("dashboard: export libraries could not be loaded", error);
            this.state.isPrinting = false;
            this.notification.add(_t("The export tools could not be loaded. Check your connection and try again."), {
                type: "danger",
            });
            return;
        }

        const cutoffImage = (image, top, height) => {
            const canvas = document.createElement('canvas');
            canvas.width = image.width;
            canvas.height = height;
            canvas.getContext('2d').drawImage(image, 0, top, image.width, height, 0, 0, image.width, height);
            return canvas.toDataURL('image/png');
        };
        var element = this.graph().querySelector('.cy_analytics_stack_item');
        element.querySelectorAll('.cy_analytics_chart_container_absolute').forEach((item) => {
            item.classList.add('cy_analytics_print_card')
        })
        this.hideDropdown();
        let pdf = new JsPDF(type, 'mm', 'a4');
        const scale = 1.2;
        const elementTop = element.getBoundingClientRect().top;
        const cardsBottom = Math.max(0, ...[...element.querySelectorAll('.cy_analytics_chart_container_absolute')]
            .map((card) => card.getBoundingClientRect().bottom - elementTop));
        html2canvas(element, {
            scale,
            allowTaint: true,
            useCORS: true,
            logging: false,
            scrollY: -window.scrollY, // Capture the entire scrollable area
            windowHeight: element.scrollHeight + 1000,
            // <dotlottie-player> (the AI icon of each card) is a web component: html2canvas
            // clones it into its own iframe, where it throws "Sharing constructed stylesheets
            // in multiple documents is not allowed".
            ignoreElements: (node) => node.classList?.contains('cy_analytics_ai_btn_class')
                || node.tagName === 'DOTLOTTIE-PLAYER'
        }).then((canvas) => {
            const pageWidth = pdf.internal.pageSize.getWidth();
            const pageHeight = pdf.internal.pageSize.getHeight();
            const imageWidth = type === 'l' ? pageWidth - 100 : pageWidth - 25;
            const offsetX = type === 'l' ? 50 : 12;
            const mmPerPx = imageWidth / canvas.width;
            const contentHeight = cardsBottom
                ? Math.min(canvas.height, Math.ceil((cardsBottom + 16) * scale))
                : canvas.height;
            let sliceTop = 0;
            let page = 0;
            while (sliceTop < contentHeight) {
                const offsetY = page === 0 ? 15 : 5;
                const sliceHeight = Math.min(
                    Math.floor((pageHeight - offsetY - 5) / mmPerPx), contentHeight - sliceTop);
                if (page === 0) {
                    // setFontType() was removed in jsPDF 2.x (the newer build
                    // picked up via window.jspdf above); passing the style to
                    // setFont() works on both 1.5.x and 2.x+.
                    pdf.setFont("helvetica", "bold");
                    pdf.setFontSize(9);
                    pdf.text(`${this.name} - This Dashboard Shows Information From ${this.filterData.date_0} To ${this.filterData.date_1}.`, offsetX, 10);
                } else {
                    pdf.addPage();
                }
                pdf.addImage(cutoffImage(canvas, sliceTop, sliceHeight), 'PNG',
                    offsetX, offsetY, imageWidth, sliceHeight * mmPerPx);
                sliceTop += sliceHeight;
                page++;
            }
            this.hideDropdown();
            pdf.save(this.name);
            element.querySelectorAll('.cy_analytics_chart_container_absolute').forEach((item) => {
                item.classList.remove('cy_analytics_print_card')
            })
            this.state.isPrinting = false;
        });
    }

    /**
     * Export the dashboard data to JSON.
     */
    async onJsonExport() {
        try {
            const data = await this.orm.call("dashboard.config", "get_dashboard_data", [this.id]);
            const json = JSON.stringify(data);
            const blob = new Blob([json], {
                type: "application/json"
            });
            const url = URL.createObjectURL(blob);
            const file = document.createElement("a"); // Correct the element type to "a"
            file.download = this.name + " dashboard.json";
            file.href = url;
            file.click();
        } catch (error) {
            console.error("An error occurred:", error);
        }
    }

    /**
     * Add the dashboard to the menu. */
    onAddToMenu() {
        this.dialogService.add(MenuDialog, {
            rec_id: this.id,
            name: this.name
        })
    }

    /**
     * Delete the dashboard.
     */
    onDelete() {
        this.dialogService.add(DeleteDialog, {
            body: _t("Are you sure you want to delete the dashboard %s?", this.state.name),
            id: this.id,
            removeManually: this.removeManually.bind(),
            model: 'dashboard.config'
        })
    }

    /**
     * Configure the dashboard.
     */
    onConfig() {
        this.dialogService.add(ConfigurationDialog, {
            id: this.id,
            name: this.props.name,
            applyTheme: this.switchTheme.bind(this),
            onClickSave: this.onConfigSave.bind(this),
        })
    }

    /**
     * Share the dashboard.
     */
    onShareDashboard() {
        if (this.state.showInfo) return;
        const sheetQueries = {};
        if (this.state.sortedItems) {
            this.state.sortedItems.forEach(item => {
                sheetQueries[item.id] = item.query;
            });
        }
        return this.actionService.doAction({
            name: "Share Dashboard",
            type: "ir.actions.act_window",
            res_model: "dashboard.config",
            res_id: this.id,
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: {
                hide_access_rights: true,
                default_sheet_queries: JSON.stringify(sheetQueries),
                default_date_from: this.filterData?.date_0 || false,
                default_date_to: this.filterData?.date_1 || false,
            },
        });
    }

    /**
     * Present the dashboard.
     * @returns {Promise} - A promise for performing the action.
     */
    async onPresent() {
        if (this.state.showInfo) {
            this.notification.add(
                _t("Add some charts to this dashboard before presenting it."),
                { title: _t("Nothing to present"), type: "warning" }
            );
            return;
        }
        if (!(await this._dashboardHasData())) {
            this.notification.add(
                _t("There is no data to show in this dashboard. Change the filter, or add data to the sheets, so they show some data before presenting."),
                { title: _t("No data to present"), type: "warning" }
            );
            return;
        }
        return this.actionService.doAction({
            target: "current",
            tag: "present_selection",
            type: "ir.actions.client",
            context: {
                rec_id: this.id
            }
        })
    }

    /**
     * Whether at least one sheet on the dashboard returns rows with the current
     * filters, running the same queries the tiles run. Dashboards whose items
     * have no query (e.g. text blocks only) are treated as having content.
     * @returns {Promise<boolean>}
     */
    async _dashboardHasData() {
        const items = (this.state.sortedItems || []).filter((item) => item.query);
        if (!items.length) {
            return true;
        }
        // A chart tile keeps its last result on the item (GraphTile.fetchData),
        // together with the query it answers. Those need no second query; only
        // sheets without a current result are asked.
        const isCurrent = (item) => Array.isArray(item.data) && item.data_query === item.query;
        if (items.some((item) => isCurrent(item) && item.data.length > 0)) {
            return true;
        }
        const missing = items.filter((item) => !isCurrent(item));
        if (!missing.length) {
            return false;
        }
        const results = await Promise.all(missing.map((item) =>
            this.orm.call("dashboard.config", "sql_execute", [item.query.replace(/\n/g, " ")])
                .catch(() => null)
        ));
        return results.some((res) => Array.isArray(res) && res.length > 0);
    }

    /**
     * Select a theme.
     * @param {number} themeId - The ID of the selected theme.
     */
    async OnSelectTheme(themeId) {
        this.themeState.theme_id = themeId
        if (this.id) {
            await this.orm.write("dashboard.config", [this.id], {
                theme_id: themeId
            })
        }
        this.applyTheme()
    }

    /**
     * Apply the selected theme.
     */
    async applyTheme() {
        this.themeState.theme = await this.orm.call("dashboard.theme", "read_theme",
            [this.themeState.theme_id]
        )
        var theme_maker = new ThemeMaker(this.themeState.theme)
        this.themeState.currentTheme = theme_maker.getTheme()
    }

    /**
     * Switch the theme.
     * @param {number} themeId - The ID of the theme to switch to.
     */
    switchTheme(themeId) {
        this.themeState.theme_id = themeId
        this.applyTheme()
    }

    /**
     * Add a graph to the dashboard.
     * @returns {Promise} - A promise for performing the action.
     */
    addGraph() {
        return this.actionService.doAction("cyllo_analytics.cyllo_dashboard_sheet", {
            target: "fullscreen",
            additionalContext: {
                dashboard_id: this.id,
                display_name: this.name,
                is_new_sheet: true
            }
        })
    }

    onEditSheet(sheet) {
        return this.actionService.doAction("cyllo_analytics.cyllo_dashboard_sheet", {
            target: "fullscreen",
            additionalContext: {
                rec_id: sheet.id,
                dashboard_id: this.id,
                display_name: this.name
            }
        })
    }

    /**
     * Write or edit the note attached to a sheet.
     *
     * The saved value is written back onto the in-memory sheet as well as
     * the database, so the menu label flips to "Edit Note" and the
     * presentation picks the note up without re-fetching the dashboard.
     */
    onEditNote(sheet) {
        const filters = sheet.active_filters || this.filters || {};
        this.dialogService.add(NoteDialog, {
            sheetId: sheet.id,
            configId: this.id,
            filters: {...filters},
            sheetName: sheet.name,
            onSaved: (note) => {
                sheet.note_html = note;
                render(this, true);
            },
        })
    }

    async presentationsUsing(sheet) {
        let decks = [];
        try {
            decks = await this.orm.call(
                "dashboard.presentation.deck", "decks_using_sheet", [sheet.id]);
        } catch (err) {
            return "";
        }
        if (!decks || !decks.length) {
            return "";
        }
        const where = decks.join(', ');
        return decks.length > 1
            ? " " + _t("This sheet is used in the presentations %s and will be missing from them.", where)
            : " " + _t("This sheet is used in the presentation %s and will be missing from it.", where);
    }

    async onDeleteSheet(sheet) {
        const usedIn = await this.presentationsUsing(sheet);
        this.dialogService.add(SheetDeleteDialog, {
            id: sheet.id,
            model: "dashboard.sheet",
            body: _t("Are you sure you want to delete %s?", sheet.name) + usedIn,
            removeManually: () => {
                var index = this.state.sortedItems.indexOf(sheet)
                this.state.sortedItems.splice(index, 1)
                if (!this.state.sortedItems.length) {
                    this.state.showInfo = true;
                }
            }
        })
    }

    async onSetAlert(item) {
        // Use string comparison for IDs to be safe against type mismatches
        const allData = this.ChartData.data || [];
        let chartData = [...allData].reverse().find(d => String(d.id) === String(item.id));

        // If data is missing from the store, fetch it manually (GraphTile handles its own fetching)
        if (!chartData && item.query) {
            try {
                const sql = item.query.replace(/\n/g, ' ');
                const res = await this.orm.call("dashboard.config", "sql_execute", [sql]);
                if (res && Array.isArray(res)) {
                    let measuresList = item.measure || '[]';
                    if (typeof measuresList === 'string') {
                        try {
                            measuresList = JSON.parse(measuresList.replaceAll("'", '"'));
                        } catch (e) {
                            measuresList = [];
                        }
                    }
                    const measureAliases = Array.isArray(measuresList) ? measuresList.map(m => typeof m === 'object' ? m.alias : m) : [];

                    chartData = {
                        data: res,
                        id: item.id,
                        name: item.name,
                        dimension: item.dimension,
                        measures: measureAliases,
                    };
                    // Sync back to store for future use
                    this.ChartData.data.push(chartData);
                }
            } catch (err) {
                console.error("Failed to fetch alert data:", err);
            }
        }

        const dimensionAxis = (item.axis_ids || []).find(a => a.type === 'dimension');
        let dimKey = dimensionAxis ? (dimensionAxis.alias || dimensionAxis.name) : (chartData ? chartData.dimension : null);
        let dimensionValues = [];

        if (chartData && chartData.data && Array.isArray(chartData.data) && chartData.data.length > 0) {
            const firstRow = chartData.data[0];
            const dataKeys = Object.keys(firstRow);

            // Resilient dimKey detection
            if (!dimKey || !dataKeys.includes(dimKey)) {
                const ciKey = dimKey ? dataKeys.find(k => k.toLowerCase() === dimKey.toLowerCase()) : null;
                if (ciKey) {
                    dimKey = ciKey;
                } else {
                    // Try to find a key that is likely the dimension (string-like, not a measure)
                    const measureKeys = (chartData.measures || []).concat(['__count']);
                    dimKey = dataKeys.find(k => !measureKeys.includes(k) && typeof firstRow[k] === 'string')
                        || dataKeys.find(k => !measureKeys.includes(k))
                        || dataKeys[0];
                }
            }

            if (dimKey && dataKeys.includes(dimKey)) {
                dimensionValues = [...new Set(chartData.data.map(row => row[dimKey]))]
                    .filter(v => v !== undefined && v !== null && v !== "")
                    .map(v => String(v));
            }
        }

        this.dialogService.add(AlertConfigurationDialog, {
            item,
            dimensionValues
        })
    }

    async onHideSheet(sheet) {
        const usedIn = await this.presentationsUsing(sheet);
        this.dialogService.add(SheetDeleteDialog, {
            title: _t("Hide"),
            body: _t("Are you sure you want to hide %(sheet)s from the dashboard %(dashboard)s?", { sheet: sheet.name, dashboard: this.name }) + usedIn,
            callBackAction: () => {
                var index = this.state.sortedItems.indexOf(sheet)
                this.state.sortedItems.splice(index, 1)
                if (!this.state.sortedItems.length) {
                    this.state.showInfo = true;
                }
                this.orm.call("dashboard.config", "remove_sheet", [this.id, sheet.id])
            }
        })

    }

    async onConfigSave(changes) {
        if (changes.name) {
            this.state.name = changes.name
        }
        if (Object.keys(changes).includes("banner_id")) {
            if (changes.banner_id) {
                this.bannerState.banner = await this.orm.read('dashboard.banner', [changes.banner_id])
            } else this.bannerState.banner = [];
        }

    }

    exportAsPNG(sheet) {
        // The tile hands over a function; the PNG is only built now, on export.
        const image = this.chartImages[sheet.id]
        const imgSrc = typeof image === "function" ? image() : image
        const downloadLink = document.createElement('a');
        downloadLink.href = imgSrc;
        downloadLink.download = sheet.name;
        downloadLink.click();
    }

    filterClose() {
        this.filter_dropdown().classList.remove('show');
    }

    setImage(img, name, id) {
        this.chartImages[id] = img;
        // Each call means a chart (GraphTile) just finished an ECharts render pass.
        // Debounce: once charts stop painting for 150ms they're considered settled,
        // then try to lift the loading overlay. Keeps the overlay up through the
        // chart's deferred ~500ms init + 'finished' event so no half-drawn/empty
        // chart frame is ever shown (the "flash").
        if (!this.state.gridRevealed) {
            clearTimeout(this._chartSettleTimer);
            this._chartSettleTimer = setTimeout(() => {
                if (status(this) === 'destroyed') return;
                this._chartsSettled = true;
                this._tryReveal();
            }, 150);
        }
    }

    /**
     * Arm the overlay-reveal gating once the grid is ready (vars set, cards mounted).
     * The overlay stays visible until charts have actually painted; see _tryReveal.
     */
    _armReveal() {
        if (this._revealArmed) return;
        this._revealArmed = true;
        this._hasCharts = (this.state.sortedItems || []).some(
            i => i.type !== 'kpi' && i.type !== 'table'
        );
        this._chartsSettled = !this._hasCharts;
        clearTimeout(this._revealCapTimer);
        this._revealCapTimer = setTimeout(() => {
            if (status(this) === 'destroyed') return;
            this._chartsSettled = true;
            this.state.gridRevealed = true;
        }, 4000);
        requestAnimationFrame(() => requestAnimationFrame(() => this._tryReveal()));
    }

    /**
     * Lift the loading overlay only when everything is genuinely painted:
     * grid ready, all KPIs loaded, and all (visible) charts finished rendering.
     */
    _tryReveal() {
        if (status(this) === 'destroyed') return;
        if (this.state.gridRevealed) return;
        if (!this.state.gridReady) return;
        if (this.state.kpiPending > 0) return;
        if (this._hasCharts && !this._chartsSettled) return;
        this.state.gridRevealed = true;
        clearTimeout(this._revealCapTimer);
    }

    getDomain(filter) {
        let ids = this.filters[filter.code] || []
        return [
            ['id', 'not in', ids]
        ]
    }

    onRemoveFilter(rec, filter) {
        let indexTimFrameState = this.timFrameState[filter.code].indexOf(rec)
        let indexFilters = this.filters[filter.code].indexOf(rec)
        this.timFrameState[filter.code].splice(indexTimFrameState, 1)
        this.filters[filter.code].splice(indexFilters, 1)
    }

    async onSelect(ev, filter) {
        if (filter.type == 'datetime') {
            this.timFrameState.selected = 'custom'
            var {
                value
            } = ev.target
            var id = ev.target.getAttribute('id')
            this.setCustomDate(id, value)
        }
        if (filter.type == 'many2one') {
            if (!this.timFrameState[filter.code]) {
                this.timFrameState[filter.code] = [];
            }
            var res = await this.orm.read(filter.relation, [ev[0].id], ["display_name"]);
            if (!this.timFrameState[filter.code].includes(res[0])) {
                this.timFrameState[filter.code].push(res[0]);
            }
            if (!this.filters[filter.code]) {
                this.filters[filter.code] = [];
            }
            if (!this.filters[filter.code].includes(ev[0].id)) {
                this.filters[filter.code].push(ev[0].id);
            }
        }
    }

    closeFilter() {
        this.filter_dropdown().classList.add("cy_analytics_filter_toggler")
        this.dashboard().querySelector(".cy-churn-filter-btn").classList.remove("show")
    }

    onClickFilter() {
        this.filter_dropdown().classList.toggle("cy_analytics_filter_toggler")
        this.dashboard().querySelector(".cy-churn-filter-btn").classList.toggle("show")
    }

    applyFilter() {
        Object.assign(this.filterData, {
            ...JSON.parse(JSON.stringify(this.timFrameState)),
            date_0: this.timFrameState.date_0.replace(/-/g, '/'),
            date_1: this.timFrameState.date_1.replace(/-/g, '/'),
        });
        this.storeDefaultFilter();
        this.applyAllFilters();
        this.closeFilter()
    }

    onClickChart(item, index) {
        if (index === this.state.currentItem) {
            this.state.optionClass = 'collapse-filter'
            this.state.options = []
            this.state.currentItem = false
        } else {
            this.state.options = item.filter_ids
            this.state.currentItem = index
            this.state.optionClass = ''
        }
    }

    filterChange(option, index) {
        option.is_active = !option.is_active
        const item = this.state.sortedItems[index]
        const before = item.query
        this.applyItemFilter(item)
        // Only this sheet's filter was toggled. When its query changed the tile
        // refetches on its own (its effect watches item.query); when it did not,
        // ask just that tile to refresh instead of every tile on the dashboard.
        if (item.query === before) {
            this.env.bus.trigger("REFRESH_GRAPH", { type: "refresh_graph", sheetIds: [item.id] });
        }
    }

    get filterInfo() {
        return owl.markup(
            "The Global Filter applies based on the fields defined in the sheet editor's global filter section." +
            `To change default filter fields, Click "Edit" in dropdown menu of the charts, then go to Global Filter and modify the corresponding fields.`
        );
    }
}

// Define the components used in the CylloDashboard
CylloDashboard.components = {
    Dropdown,
    DropdownItem,
    GraphTile,
    ControlPanel,
    Many2XAutocomplete,
    KpiSheet,
    KpiSheetChart,
    Table
}
// Define the template for the CylloDashboard
CylloDashboard.template = "cyllo_analytics.CylloDashboard";
// Register the cyllo_analytics component in the actions category
registry.category("actions").add("cy_analytic_dashboard", CylloDashboard);
