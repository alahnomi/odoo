/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Component, onMounted, onWillDestroy, onWillStart, onWillUpdateProps, proxy, status, signal, useProps, t } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ChartMaker, ANOMALY_SUPPORTED_CHART_TYPES } from "../../chart_maker"
import { useService, useBus } from "@web/core/utils/hooks";
import { isDarkMode } from "../../utils";
import { useLayoutEffect } from "@web/owl2/utils";

export const RE_RENDER_GRAPHS = ['map', 'heatmap', 'pictorialBar']
export const NO_ZOOM_CHARTS = ["map", "gauge", "doughnut", "radar", "pie", "funnel"]

// The default for the setImage prop. Kept as one shared function so the tile
// can tell that nobody consumes its snapshot and skip building it.
const noopSetImage = () => {}
// Longest the print/export path waits for one chart to report that it has painted.
const READY_TIMEOUT_MS = 4000

/**
 * GraphTile class for displaying a graph in a dashboard view.
 * @class
 */
export class GraphTile extends Component {
    props = useProps({
        annotations: t.any().optional(),
        anomaly_color: t.any().optional(),
        anomaly_points: t.any().optional(),
        color_mappings: t.any().optional(),
        data: t.any().optional(),
        dimension: t.any().optional(),
        dimension_axis: t.any().optional(),
        footer: t.any().optional(false),
        hidePieSliceLabels: t.any().optional(),
        isCreator: t.any().optional(),
        isDarkMode: t.any().optional(),
        item: t.any().optional(),
        itemId: t.any().optional(),
        lazyImage: t.any().optional(),
        measure: t.any().optional(),
        measureNames: t.any().optional(),
        measures: t.any().optional(),
        name: t.any().optional(),
        onAnomalyPointClick: t.any().optional(),
        onChartPointClick: t.any().optional(),
        onClickChart: t.any().optional(() => () => {}),
        pieLegendBottom: t.any().optional(),
        reRender: t.any().optional(true),
        setImage: t.any().optional(() => noopSetImage),
        showNoteHint: t.any().optional(),
        slots: t.any().optional(),
        style: t.any().optional(() => ({ height: `400px;`, width: `440px;` })),
        theme: t.any().optional(""),
        themeColor: t.any().optional(),
        toggleClass: t.any().optional(),
        type: t.any().optional(),
        value: t.any().optional(),
        width: t.any().optional(""),
    });
    /**
     * Dark-mode flag for the chart: an explicit `isDarkMode` prop wins, otherwise the
     * active color scheme decides (so tiles don't each need the flag passed in).
     * @returns {boolean}
     */
    get isDarkMode() {
        return this.props.isDarkMode ?? isDarkMode();
    }

    /**
     * Initializes the GraphTile class.
     * @function
     */
    setup() {
        const {
            theme,
        } = this.props
        this.state = proxy({
            style: "",
            cardStyle: "",
            theme,
            rec_id: false,
            hasData: true,
            anomalyScoring: false,
            zoom: 0,
            showZoom: false,
            showColorGuide: false,
            // Annotation inline overlay
            showAnnotation: false,
            annotationX: 0,
            annotationY: 0,
            annotationNote: '',
            annotationLabel: '',
            annotationSeries: '',
            annotationSeriesIndex: 0,
            annotationDataIndex: 0,
            annotationValue: null,
        })
        this.orm = useService('orm')
        this.action = useService("action")
        this.is_init = true
        this.rootRef = signal.ref()
        this._clickTimer = null
        this._isVisible = false
        this._pendingRender = false
        this._hasRenderedOnce = false
        this._resolveReady = null
        this.ready = Promise.resolve()

        useBus(this.env.bus, "REFRESH_GRAPH", async (ev) => {
            const detail = ev && ev.detail
            if (detail && detail.type === "refresh_graph") {
                // A targeted refresh (see applyAllFilters) names the sheets
                // that need it; the others query on their own or not at all.
                if (Array.isArray(detail.sheetIds)
                    && !detail.sheetIds.includes((this.props.item || this.props.value)?.id)) {
                    return
                }
                // The 2-minute heartbeat leaves tiles that are scrolled out of
                // view alone; they catch up when they come back (see the
                // IntersectionObserver below).
                if (detail.heartbeat && !this._isVisible) {
                    this._staleHeartbeat = true
                    return
                }
                await this.setupGraphData()
            } else {
                // CSS vars drive sizing — just fit canvas to new container size
                this._resizeChart();
            }
        })

        useBus(this.env.bus, "FORCE_RENDER_ALL_CHARTS", () => {
            if (!this._hasRenderedOnce) {
                this._isVisible = true;
                this._pendingRender = false;
                this.addElement();
            }
            this.env.bus.trigger('CHART_PRINT_READY', { ready: this.ready });
        })

        useBus(this.env.bus, "RERENDER_ALL_GRAPHS", async () => {
            const item = this.props.value || this.props.item
            if (item) {
                this.setOptions(item)
                this.options = await this.maker.makeGraphOptions()
                this.addElement()
            }
        })

        useBus(this.env.bus, "CHART_SHOW_ANNOTATION", (ev) => {
            const d = ev.detail;
            if (d.itemId !== this.props.itemId) return;
            this.state.showAnnotation = true;
            this.state.annotationNote = d.existingNote || '';
            this.state.annotationLabel = `${d.measureName} — ${d.dimensionName} : ${d.numericValue}`;
            this.state.annotationSeries = d.alias;
            this.state.annotationValue = d.numericValue;
            this._annotationSaveCallback = d.onSave;
        })
        let reRender = true
        useLayoutEffect(() => {
            if (reRender) {
                this.setupGraphData()
            }
            reRender = this.props.reRender
        }, () => [this.props.item?.query, this.props.value])

        useLayoutEffect(() => {
            this.setStyle()
        }, () => [this.props.style])

        useLayoutEffect(() => {
            if (this.props.theme != this.state.theme) {
                this.state.theme = this.props.theme
                this.reRender()
            }
        }, () => [this.props.theme])


        // NOTE: No useEffect on this.options — every setter calls addElement() directly.
        // A useEffect here causes a second addElement() call (via OWL re-render triggered
        // by state.hasData change in fetchData), which runs setOption mid-legend-click
        // animation and makes ZRender restart hit-area calculation → legend clicks lost.

        onMounted(() => {
            // Sync initial visibility before any addElement() call
            if (this.rootRef()) {
                const rect = this.rootRef().getBoundingClientRect();
                this._isVisible = (
                    rect.bottom > 0 && rect.top < window.innerHeight &&
                    rect.right > 0 && rect.left < window.innerWidth
                );
            }

            if (this.options) {
                this.addElement()
            }

            this.resizeObserver = new ResizeObserver(() => this._resizeChart());
            if (this.rootRef()) {
                this.resizeObserver.observe(this.rootRef());
            }

            this._intersectionObserver = new IntersectionObserver((entries) => {
                for (const entry of entries) {
                    if (entry.isIntersecting && !this._isVisible) {
                        this._isVisible = true;
                        if (this._pendingRender) {
                            this.addElement();
                        }
                        if (this._staleHeartbeat) {
                            this._staleHeartbeat = false;
                            this.setupGraphData();
                        }
                    } else if (!entry.isIntersecting) {
                        this._isVisible = false;
                    }
                }
            }, { threshold: 0.1 });
            if (this.rootRef()) {
                this._intersectionObserver.observe(this.rootRef());
            }

            // ECharts calls preventDefault() on wheel events even when moveOnMouseWheel=false,
            // so the browser never scrolls the page. Capture the event first (capture:true)
            // and manually forward the delta to the nearest scrollable ancestor.
            if (this.rootRef()) {
                this._wheelHandler = (ev) => {
                    let node = this.rootRef().parentElement;
                    while (node && node !== document.documentElement) {
                        const { overflowY } = window.getComputedStyle(node);
                        if (overflowY === 'auto' || overflowY === 'scroll') {
                            node.scrollTop += ev.deltaY;
                            return;
                        }
                        node = node.parentElement;
                    }
                    window.scrollBy(0, ev.deltaY);
                };
                this.rootRef().addEventListener('wheel', this._wheelHandler, { capture: true, passive: true });
            }
        })

        onWillDestroy(() => {
            if (this._radarZr) {
                this._radarZr.off('mousemove', this._radarMove);
                this._radarZr.off('mouseout', this._radarOut);
                this._radarZr = null;
            }
            if (this._radarTip) { this._radarTip.remove(); this._radarTip = null; }
            if (this.resizeObserver) {
                this.resizeObserver.disconnect();
            }
            if (this._intersectionObserver) {
                this._intersectionObserver.disconnect();
            }
            if (this._clickTimer) {
                clearTimeout(this._clickTimer);
            }
            if (this._wheelHandler && this.rootRef()) {
                this.rootRef().removeEventListener('wheel', this._wheelHandler, { capture: true });
            }
            // ECharts keeps every instance (canvas, ZRender, option data) in a
            // global registry until it is disposed.
            if (this.eChart) {
                if (!this.eChart.isDisposed()) {
                    this.eChart.dispose();
                }
                this.eChart = null;
            }
        })
    }

    /**
     * Fit the canvas to its container. Called by the ResizeObserver and by the
     * dashboard's untyped REFRESH_GRAPH for the same size change, so the chart
     * is only laid out again when its size really differs from the box.
     */
    _resizeChart() {
        const chart = this.eChart;
        if (!chart || this._animating || chart.isDisposed()) return;
        const dom = chart.getDom();
        if (dom && chart.getWidth() === dom.clientWidth && chart.getHeight() === dom.clientHeight) {
            return;
        }
        chart.resize();
    }

    /**
     * Radar tooltip: show ONLY the hovered vertex (e.g. "Lounge Sofa\nSales Price: 350")
     * instead of ECharts' default which dumps the whole value array. ECharts gives the
     * tooltip no hovered-axis index for radar, so we find the nearest vertex ourselves
     * via radar.coordinateSystem.dataToPoint(value, i) and render a small custom tooltip.
     */
    _setupRadarTooltip() {
        if (!this.eChart) return;
        // Tear down any previous wiring (re-render / theme switch).
        if (this._radarZr) {
            this._radarZr.off('mousemove', this._radarMove);
            this._radarZr.off('mouseout', this._radarOut);
            this._radarZr = null;
        }
        if (this._radarTip) { this._radarTip.remove(); this._radarTip = null; }

        const isRadar = this.options?.series?.[0]?.type === 'radar';
        if (!isRadar) return;

        // Suppress the built-in (all-values) tooltip for this chart.
        this.eChart.setOption({ tooltip: { show: false } });

        const tip = document.createElement('div');
        tip.className = 'cy_analytics_radar_point_tip';
        tip.style.display = 'none';
        (this.rootRef() || this.eChart.getDom()).appendChild(tip);

        this._radarMove = (e) => {
            const coordSys = this.eChart.getModel().getComponent('radar')?.coordinateSystem;
            const data = this.options?.series?.[0]?.data?.[0]?.value || [];
            const indicators = this.options?.radar?.indicator || [];
            if (!coordSys || !data.length) { tip.style.display = 'none'; return; }
            let best = -1, bestD = Infinity;
            for (let i = 0; i < data.length; i++) {
                const p = coordSys.dataToPoint(Number(data[i]) || 0, i);
                const d = (p[0] - e.offsetX) ** 2 + (p[1] - e.offsetY) ** 2;
                if (d < bestD) { bestD = d; best = i; }
            }
            // Only show when the cursor is actually near a vertex (~24px).
            if (best < 0 || bestD > 24 * 24) { tip.style.display = 'none'; return; }
            const axisName = indicators[best]?.name ?? '';
            const seriesName = this.options.series[0].name || '';
            tip.innerHTML =
                `<div class="cy_analytics_radar_point_tip_name">${axisName}</div>` +
                `<div>${seriesName} : <b>${data[best]}</b></div>`;
            tip.style.display = 'block';
            tip.style.left = (e.offsetX + 14) + 'px';
            tip.style.top = (e.offsetY + 14) + 'px';
        };
        this._radarOut = () => { tip.style.display = 'none'; };

        this._radarZr = this.eChart.getZr();
        this._radarZr.on('mousemove', this._radarMove);
        this._radarZr.on('mouseout', this._radarOut);
        this._radarTip = tip;
    }

    toggleColorGuide() {
        this.state.showColorGuide = !this.state.showColorGuide;
    }

    saveAnnotation() {
        if (this._annotationSaveCallback) {
            this._annotationSaveCallback(this.state.annotationNote);
        }
        this.state.showAnnotation = false;
        this.state.annotationNote = '';
        this._annotationSaveCallback = null;
    }

    closeAnnotation() {
        this.state.showAnnotation = false;
        this.state.annotationNote = '';
        this._annotationSaveCallback = null;
    }

    onDblClickChart(ev) {
        if (!this.eChart) return;
        const rect = this.rootRef().getBoundingClientRect();
        const mx = ev.clientX - rect.left;
        const my = ev.clientY - rect.top;
        const opt = this.eChart.getOption();
        if (!opt) return;
        const series = opt.series || [];
        const xAxisData = (opt.xAxis && opt.xAxis[0] && opt.xAxis[0].data) || [];
        const yAxisData = (opt.yAxis && opt.yAxis[0] && opt.yAxis[0].data) || [];
        const categoryData = xAxisData.length ? xAxisData : yAxisData;
        const categoryDim = xAxisData.length ? 0 : 1;

        for (let si = 0; si < series.length; si++) {
            const ser = series[si];
            const rawData = ser.data || [];
            if (categoryData.length) {
                try {
                    const res = this.eChart.convertFromPixel({ seriesIndex: si }, [mx, my]);
                    const di = Array.isArray(res) ? Math.round(res[categoryDim]) : null;
                    if (di !== null && di >= 0 && di < categoryData.length) {
                        const val = rawData[di];
                        this._fireAnnotation({
                            seriesIndex: si,
                            seriesName: ser.name,
                            dataIndex: di,
                            name: categoryData[di],
                            value: typeof val === 'object' ? (val && val.value !== undefined ? val.value : val) : val
                        });
                        return;
                    }
                } catch (e) { }
            } else {
                try {
                    const res = this.eChart.convertFromPixel({ seriesIndex: si }, [mx, my]);
                    const di = Array.isArray(res) ? res[0] : (typeof res === 'number' ? res : null);
                    if (di !== null && di >= 0) {
                        const entry = rawData[di];
                        if (entry) {
                            this._fireAnnotation({
                                seriesIndex: si,
                                seriesName: ser.name,
                                dataIndex: di,
                                name: typeof entry === 'object' ? entry.name : String(entry),
                                value: typeof entry === 'object' ? (entry.value !== undefined ? entry.value : 0) : entry
                            });
                            return;
                        }
                    }
                } catch (e) { }
            }
        }
        // Fallback
        this._fireAnnotation({ seriesIndex: 0, seriesName: '', dataIndex: 0, name: '(chart)', value: '' });
    }

    _fireAnnotation(params) {
        if (this.props.onChartPointClick) {
            this.props.onChartPointClick(params, this.props.itemId);
        }
    }

    /**
     * Re-renders the graph when there are changes in the theme.
     * @function
     */
    async reRender() {
        if (this.props.item?.type && RE_RENDER_GRAPHS.includes(this.props.item?.type)) {
            var params = this.props.themeColor ? { themeColor: this.props.themeColor } : {};
            this.options = await this.maker.regenGraphOptions(params)
        } else {
            this.setOptions(this.props.value || this.props.item)
            this.options = await this.maker.makeGraphOptions()
        }
        this.addElement()
    }

    /**
     * Sets up the initial data for the graph.
     * @async
     * @function
     */
    async setupGraphData() {
        if (this.props.value) {
            this.state.rec_id = this.props.value.id
            if (this.is_init) {
                await this.setStyle()
                this.is_init = false
            }
            this.reRender()
        } else if (this.props.item) {
            this.state.rec_id = this.props.item.id
            if (this.is_init) {
                await this.setStyle()
                this.is_init = false
            }
            await this.fetchData(this.props.item)
        }
    }

    /**
     * Sets the style for the graph tile.
     * @function
     */
    setStyle() {
        let cardStyle = "";
        if (this.props.style) {
            Object.keys(this.props.style).forEach(key => {
                let val = this.props.style[key];
                if (!val.endsWith(';')) val += ';';
                let k = key === 'card_width' ? 'width' : key;
                cardStyle += `${k}:${val} `;
            });
        }
        this.state.cardStyle = cardStyle;
        // The chart root must fill the card BELOW the header, not take the card's
        // full height — giving it the full height pushed it past the card by the
        // header height, so the chart overflowed into the card below. flex:1 in the
        // flex-column card sizes it to the remaining space; ECharts fits via its RO.
        this.state.style = "width:100%;flex:1;min-height:0;"
    }

    /**
     * Sets the options for the graph based on the provided props.
     * @param {Object} props - The props for configuring the graph.
     * @function
     */
    setOptions(props) {
        var params = {
            toolFeatures: {},
            measureNames: props.measureNames || {},
            color_mappings: props.color_mappings || [],
            annotations: props.annotations || [],
            anomaly_points: props.anomaly_points || [],
            anomaly_color: props.anomaly_color,
            isDarkMode: this.isDarkMode,
            hidePieSliceLabels: props.hidePieSliceLabels || false,
            pieLegendBottom: props.pieLegendBottom,
        }
        if (this.props.themeColor) {
            params.themeColor = this.props.themeColor
        }
        let measures = props.measures
        if (!measures && props.measure) {
            try {
                measures = JSON.parse(props.measure.replaceAll("'", '"'))
            } catch (e) {
                measures = []
            }
        }
        this.maker = new ChartMaker(props.data, props.dimension, measures || [],
            props.name, props.type, props.dimension_axis, params)
    }

    /**
     * Handles the click event on the chart.
     * @param {Event} ev - The click event.
     * @function
     */
    onClickChart(ev) {
        var hasData = true
        if (this.props.value) {
            hasData = Boolean(this.props.value.data?.length)
        }
        this.props.onClickChart(ev, hasData);
    }

    /**
     * Adds the graph element to the DOM.
     * @async
     * @function
     */
    addElement() {
        if (status(this) === "destroyed") return

        // Defer initial render until the element scrolls into view so ECharts
        // animation plays when the user can actually see it.
        if (!this._hasRenderedOnce && !this._isVisible) {
            this._pendingRender = true;
            return;
        }
        this._pendingRender = false;

        let resolveThisRender;
        this.ready = new Promise(resolve => {
            resolveThisRender = resolve;
            this._resolveReady = resolve;
        });
        // The print/export path waits on `ready` (CHART_PRINT_READY), but ECharts only
        // reports 'finished' after a render that actually changed something. An
        // in-place refresh with unchanged options (a map tile re-queried twice), or an
        // addElement() superseded before its timer fired, would otherwise leave the
        // promise pending and the export hanging forever. Resolving an already
        // resolved promise is a no-op, so a normal render is unaffected.
        setTimeout(resolveThisRender, READY_TIMEOUT_MS);

        const themeName = this.isDarkMode ? `${this.state.theme}_dark` : this.state.theme
        const needsFullInit = !this.eChart || this.eChart.isDisposed() || this._lastTheme !== themeName;
        if (!needsFullInit) {
            // ECharts already live and theme unchanged — just update options in place.
            // Avoids dispose+500ms gap that makes legend clicks unresponsive.
            try {
                if (this.options) {
                    this._animating = true;
                    // Preserve user's legend selections across setOption(notMerge:true).
                    // notMerge:true wipes legend.selected, causing visual/state mismatch
                    // where a grayed series can't be un-grayed by clicking again.
                    const savedLegend = {};
                    try {
                        const cur = this.eChart.getOption();
                        if (cur && cur.legend) {
                            cur.legend.forEach(l => { if (l.selected) Object.assign(savedLegend, l.selected); });
                        }
                    } catch (_) { }
                    this.eChart.setOption(this.options, true);
                    if (Object.keys(savedLegend).length) {
                        this.eChart.setOption({ legend: { selected: savedLegend } });
                    }
                    this.eChart.resize();
                }
                this._hasRenderedOnce = true;
                this.eChart.one('finished', () => {
                    this._animating = false;
                    this._setupRadarTooltip();
                    this._publishImage();
                    if (this._resolveReady) { this._resolveReady(); this._resolveReady = null; }
                });
            } catch (e) {
                console.error("ECharts setOption error:", e);
                this._animating = false;
                if (this._resolveReady) { this._resolveReady(); this._resolveReady = null; }
            }
            return;
        }
        // The first init waits for the dashboard grid to settle; a chart that has
        // already been laid out once (zoom, theme switch) has a sized container
        // and is rebuilt on the next tick instead of half a second later.
        setTimeout(() => {
            if (status(this) === "destroyed") {
                if (this._resolveReady) { this._resolveReady(); this._resolveReady = null; }
                return;
            }
            try {
                if (this.eChart) {
                    this.eChart.dispose();
                }
                this.eChart = echarts.init(this.rootRef(), themeName)
                this._lastTheme = themeName;
                if (this.options) {
                    this._animating = true;
                    this.eChart.setOption(this.options, true)
                }
                this._hasRenderedOnce = true;

                // Chart element click handler: an anomaly-flagged point opens its
                // AI explanation instead of the usual drill-down.
                this.eChart.on('click', (params) => {
                    if (params.componentType === 'series') {
                        const anomaly = this._anomalyAt(params);
                        if (anomaly) {
                            this.onAnomalyPointClick(anomaly, params);
                        } else {
                            this.onChartClick(params);
                        }
                    }
                });
                // Use one() not on() to avoid accumulating handlers across theme switches.
                // Do NOT call resize() here — it triggers ResizeObserver mid-click and
                // causes ZRender to restart hit-area calc, making legend clicks get lost.
                this.eChart.one('finished', () => {
                    this._animating = false;
                    this._setupRadarTooltip();
                    this._publishImage();
                    if (this._resolveReady) { this._resolveReady(); this._resolveReady = null; }
                })

            } catch (e) {
                console.error("ECharts init error:", e);
                if (this._resolveReady) { this._resolveReady(); this._resolveReady = null; }
            }
        }, this._hasRenderedOnce ? 0 : 500);
    }

    /**
     * Tell the host the chart has painted, for setImage consumers.
     *
     * The PNG data URL used to be built here on every `finished` event of every
     * tile although it is only ever used for "Export as PNG" and the AI modal.
     * A host that passes `lazyImage` now gets a getter and builds it when it
     * actually needs it; other hosts (the sheet editor stores the string, to
     * save it with the sheet) still get the data URL. Nobody listening, nothing
     * built.
     */
    _publishImage() {
        const { setImage, lazyImage } = this.props;
        if (setImage === noopSetImage) return;
        setImage(
            lazyImage ? () => this.Image : this.Image,
            this.maker?.name || 'Chart',
            this.props.item?.id || this.props.value?.id,
        );
    }

    /**
     * Handles drill-down when a chart element is clicked.
     * Maps the clicked dimension to a domain and opens the related records.
     * @param {Object} params - ECharts click parameters.
     */
    onChartClick(params) {
        const rootData = this.props.value || this.props.item;
        const model = rootData?.model;
        const field = rootData?.dimension_field;

        if (!model || !field) return;

        // Build domain for the clicked point
        let drillDomain = [[field, "=", params.name]];

        // Add existing sheet filters if they are in Odoo domain format
        const sheetFilters = rootData.where || [];
        sheetFilters.forEach(f => {
            if (f.is_active && f.domain_py_expression) {
                // Assuming domain_py_expression is a valid Odoo domain list
                try {
                    const filters = typeof f.domain_py_expression === 'string'
                        ? JSON.parse(f.domain_py_expression)
                        : f.domain_py_expression;
                    if (Array.isArray(filters)) {
                        drillDomain = drillDomain.concat(filters);
                    }
                } catch (e) { }
            }
        });

        // Execute Odoo action to open list view
        this.action.doAction({
            type: 'ir.actions.act_window',
            name: `${rootData.name}: ${params.name}`,
            res_model: model,
            domain: drillDomain,
            views: [[false, 'list'], [false, 'form']],
            target: 'current',
        });
    }

    /**
     * The anomaly record for the clicked series point, or null when it isn't one.
     * @param {Object} params - ECharts click parameters.
     */
    _anomalyAt(params) {
        if (!this.maker || typeof this.maker.isAnomalyPoint !== 'function') return null;
        const alias = this.maker.measures[params.seriesIndex];
        return this.maker.isAnomalyPoint(alias, params.name);
    }

    /**
     * Opens the AI explanation for a point flagged as a statistical anomaly.
     * @param {Object} anomaly - The anomaly record (value, expected range, z-score, ...).
     * @param {Object} params - ECharts click parameters, for surrounding-trend context.
     */
    onAnomalyPointClick(anomaly, params) {
        if (!this.props.onAnomalyPointClick) return;
        const rows = this.maker && this.maker.data || [];
        const dimension = this.maker && this.maker.dimension;
        const i = params.dataIndex;
        const neighbors = rows.slice(Math.max(0, i - 3), i)
            .concat(rows.slice(i + 1, i + 4))
            .map(row => ({ label: dimension ? row[dimension] : null, value: row[anomaly.measure_alias] }));
        // The chart's own full series (label + value per point) — lets the
        // backend check day-of-week seasonality with no DB round-trip.
        const series = rows.map(row => ({ label: dimension ? row[dimension] : null, value: row[anomaly.measure_alias] }));
        const rootData = this.props.value || this.props.item;
        this.props.onAnomalyPointClick({
            ...anomaly,
            measure_name: rootData?.measureNames?.[anomaly.measure_alias]
                || anomaly.measure_alias,
            series_name: params.seriesName,
            neighbors,
            series,
            // The builder's live-preview chart data (ChartData.data) carries
            // no id of its own — itemId (state.id, see cyllo_sheet.xml) is
            // the only place the sheet's real DB id is available there.
            // The dashboard's item/value DOES carry its own id, so prefer that.
            sheet_id: rootData?.id || this.props.itemId,
        }, this.props.itemId);
    }

    /**
     * Fetches data for the graph based on the provided item.
     * @param {Object} item - The item containing information for data retrieval.
     * @function
     */
    fetchData(item) {
        if (status(this) == "destroyed") return
        const requestedQuery = item.query
        var sql = requestedQuery.replace(/\n/g, ' ');
        this.orm.call("dashboard.config", "sql_execute", [sql]).then(async (res) => {
            if (!res || (res && res.__query_error__)) {
                const msg = res && res.message ? res.message : _t('The query returned no data.');
                this.state.hasData = false;
                this.options = {
                    graphic: [{
                        type: 'text',
                        left: 'center',
                        top: 'center',
                        style: { text: msg, fill: '#999', font: '14px sans-serif' }
                    }]
                };
                this.addElement();
                return;
            }

            try {
                let measuresList = item.measure;
                if (typeof measuresList === 'string') {
                    try {
                        measuresList = JSON.parse(measuresList);
                    } catch (e) {
                        measuresList = JSON.parse(measuresList.replaceAll("'", '"'));
                    }
                }
                const measureAliases = measuresList.map(m => typeof m === 'object' ? m.alias : m);
                const measureNames = (Array.isArray(measuresList) ? measuresList : []).reduce((acc, m) => {
                    if (typeof m === 'object' && m.isPreset) {
                        acc[m.alias] = m.value;
                    }
                    return acc;
                }, {});

                const buildAndRender = async (anomaly_points) => {
                    let props = {
                        data: res,
                        name: item.name,
                        measures: measureAliases,
                        measureNames: measureNames,
                        dimension: item.dimension,
                        dimension_axis: item.dimension_axis,
                        type: item.type,
                        id: item.id,
                        color_mappings: item.color_mappings || [],
                        annotations: item.annotations || [],
                        anomaly_points,
                        anomaly_color: item.anomaly_color,
                    }
                    this.setOptions(props)
                    this.options = await this.maker.makeGraphOptions()
                    this.addElement()
                }

                this.state.hasData = Boolean(res?.length)
                item.data = res; // Preserve data for re-renders on resize
                // The query this result answers, so a host can tell whether it
                // is still current (see CylloDashboard._dashboardHasData).
                item.data_query = requestedQuery;

                // Render the chart immediately with whatever anomaly points are
                // already known; scoring (a separate RPC) runs in the background
                // so a slow/large chart isn't left blank while it's in flight —
                // state.anomalyScoring instead drives a small loading cue under
                // the card, and the chart quietly re-renders once it resolves.
                await buildAndRender(item.anomaly_points || []);

                if (item.anomaly_detection_enabled && item.dimension && measureAliases.length
                    && ANOMALY_SUPPORTED_CHART_TYPES.includes(item.type)) {
                    this.state.anomalyScoring = true;
                    this.orm.call(
                        "dashboard.sheet", "score_anomaly_points",
                        [res, item.dimension, measureAliases, item.anomaly_sensitivity]
                    ).then((anomalyRes) => {
                        if (status(this) === "destroyed") return;
                        const anomaly_points = (anomalyRes && anomalyRes.anomaly_points) || [];
                        item.anomaly_points = anomaly_points;
                        return buildAndRender(anomaly_points);
                    }).catch((e) => {
                        console.error("Anomaly scoring failed:", e);
                    }).finally(() => {
                        if (status(this) !== "destroyed") this.state.anomalyScoring = false;
                    });
                }
            } catch (err) {
                console.error("GraphTile render error for:", item.name, err);
            }
        }).catch(err => {
            console.error("GraphTile fetchData RPC error:", err);
        });
    }

    /**
     * Gets the base64-encoded image of the chart.
     * @member {string}
     * @readonly
     */
    get Image() {
        var imgSrc
        try {
            imgSrc = this.eChart.getDataURL({
                type: 'png',
                pixelRatio: 1,
                backgroundColor: '#fff',
            });
        } catch (e) {
            console.warn("Could not get Image from eChart")
        }
        return imgSrc;
    }

    get showZoom() {
        const valueType = this.props.value?.type;
        const itemType = this.props.item?.type;
        return !NO_ZOOM_CHARTS.includes(valueType || itemType);
    }

    async zoom(arg) {
        // Not every chart has a dataZoom: pie/doughnut/radar/gauge/funnel/map
        // drop it, a pictorial bar with a single measure is left without one,
        // the "No Data Found" placeholder never has one, and a click can even
        // arrive before the first makeGraphOptions() resolves. Treat all of
        // those as a no-op instead of throwing on `dataZoom[0]`.
        const dataZoom = this.options && this.options.dataZoom;
        const dz = Array.isArray(dataZoom) ? dataZoom[0] : dataZoom;
        if (!dz) return;
        // Some builders may leave start/end implicit; normalize them so the
        // comparisons below operate on numbers.
        if (typeof dz.start !== 'number') dz.start = 0;
        if (typeof dz.end !== 'number') dz.end = 100;
        if (dz.start === 0) {
            if (arg === 'in') {
                if (dz.end > 10) dz.end -= 1;
            } else {
                if (dz.end < 100) dz.end += 1;
            }
            this.state.zoom = 100 - dz.end;
        } else {
            if (arg === 'in') {
                if (dz.start < 100) dz.start += 1;
            } else {
                if (dz.start > 10) dz.start -= 1;
            }
            this.state.zoom = dz.start;
        }
        this.state.showZoom = true;
        setTimeout(() => {
            this.state.showZoom = false;
        }, 500)
        this.eChart?.dispose()
        this.eChart = null
        this.addElement()
    }
}

GraphTile.template = "GraphTile";