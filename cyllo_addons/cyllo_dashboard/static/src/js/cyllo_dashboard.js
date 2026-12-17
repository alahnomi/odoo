/** @odoo-module **/
import { loadBundle } from "@web/core/assets";
import { browser } from "@web/core/browser/browser";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { useService } from "@web/core/utils/hooks";
import { useSortable } from "@web/core/utils/sortable_owl";
import {
    Component,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    useLayoutEffect,
} from "@odoo/owl";

import { AccountSettingsPanel } from "@cyllo_dashboard/js/account_settings_panel";
import { BannerCropDialog } from "@cyllo_dashboard/js/banner_crop_dialog";
import { DashboardKpi } from "@cyllo_dashboard/js/dashboard_kpi";

const actionRegistry = registry.category("actions");

const WEATHER_CACHE_KEY = "cyllo_dashboard_weather";
const WEATHER_CACHE_TTL = 48 * 60 * 60 * 1000;

const CPU_HISTORY_KEY = "cyllo_dashboard_cpu_history";
const CPU_HISTORY_WINDOW = 1 * 60 * 1000;
const CPU_SAMPLE_INTERVAL = 5000;

export class UserDashboard extends Component {
    static template = "UserDashboard";
    static components = { DashboardKpi, AccountSettingsPanel };
    static path = "home";

    setup() {
        super.setup(...arguments);
        this.user = user;
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.menuService = useService("menu");
        this.dialogService = useService("dialog");
        this.action = useService("action");
        this.origin = browser.location;

        this.root = signal.ref();
        this.rootNonAdmin = signal.ref();
        this.cpuChart = signal.ref();
        this.quickAccessGrid = signal.ref();
        this.bannerFileInput = signal.ref();

        this.cpuHistory = this.loadCpuHistory();
        this._performancePoll = null;
        this._performanceFetching = false;
        this._dashboardDestroyed = false;

        this.qaScrollState = proxy({ canScrollDown: false });
        this.state = proxy({
            shortcuts: [],
            loginUserDetails: [],
            loginUserTotal: 0,
            userProfile: {},
            weatherDetails: {},
            weatherSetup: false,
            activities: [],
            activityTypeCounts: [],
            performanceInsights: {},
            nonAdmin: {},
            userKpi: {},
            bannerUrl: "/cyllo_dashboard/static/src/img/coverImage.png",
            mobileMenuOpen: "",
            shortcutSearch: "",
            chatSearch: "",
            chats: [],
            idleCountdown: "",
        });

        useSortable({
            ref: this.quickAccessGrid,
            elements: ".cy_dashboard_qa_item",
            clone: false,
            cursor: "grabbing",
            placeholderClasses: ["cy_dashboard_qa_placeholder"],
            enable: () =>
                (this.state.shortcuts || []).length > 1 &&
                !(this.state.shortcutSearch || "").trim(),
            onDragStart: () => {
                this._suppressShortcutClick = true;
            },
            onDragEnd: () => {
                setTimeout(() => {
                    this._suppressShortcutClick = false;
                }, 100);
            },
            onDrop: (params) => this.onQuickAccessSortDrop(params),
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");

            this.renderShortcuts();
            this.renderChats();
            this._subscribeChatBus();
            this._syncOverviewMenu();
            this.getIdleTime();
            this.renderWeatherNotification();
            this.renderPerformanceInsight();
            this.renderUserKpi();

            await this.renderUserProfile();
            const [viewId, groups] = await Promise.all([
                this.orm.call("res.users", "get_change_pwd_view_id"),
                this.orm.call("res.users", "get_groups"),
            ]);
            this.view_id = viewId;
            this.groups = groups;

            await this.renderBanner();
            if (this.user.isAdmin) {
                await this.renderLoginUserDetails();
            } else {
                await this.renderNonAdminUserDetails();
            }
            await this.getActivities();
        });

        useLayoutEffect(() => {
            this.renderOverviewCharts();
        }, () => [
            this.state.performanceInsights.total_cpu_usage,
        ]);

        useLayoutEffect(() => {
            const grid = this.quickAccessGrid();
            if (!grid) {
                return;
            }
            const update = () => {
                const overflows = grid.scrollHeight > grid.clientHeight + 2;
                const atBottom =
                    grid.scrollHeight - grid.scrollTop - grid.clientHeight <= 2;
                this.qaScrollState.canScrollDown = overflows && !atBottom;
            };
            update();
            grid.addEventListener("scroll", update, { passive: true });
            const observer = new ResizeObserver(update);
            observer.observe(grid);
            return () => {
                grid.removeEventListener("scroll", update);
                observer.disconnect();
            };
        }, () => [this.state.shortcuts.length]);

        onWillUnmount(() => {
            this._dashboardDestroyed = true;
            this.cleanupIdleTimer();
            this.stopPerformancePolling();
            this.destroyOverviewCharts();
            this._unsubscribeChatBus();
        });
    }

    cleanupIdleTimer() {
        if (this._idleInterval) {
            clearInterval(this._idleInterval);
            this._idleInterval = null;
        }
        for (const eventName of this._idleHandlers || []) {
            document.removeEventListener(eventName, this._idleResetHandler);
        }
        this._idleHandlers = [];
        this.state.idleCountdown = "";
    }

    imageLoader(userid) {
        return `${this.origin.origin}/web/image?model=res.users&field=avatar_128&id=${userid}`;
    }

    renderOverviewCharts() {
        const insights = this.state.performanceInsights || {};

        const cpuUsage = Math.min(
            Math.max(Number(insights.total_cpu_usage) || 0, 0),
            100
        );

        const rootStyle = window.getComputedStyle(document.documentElement);
        const token = (name, fallback) =>
            rootStyle.getPropertyValue(name).trim() || fallback;
        const accent = token("--cy-dash-accent", "#9EA700");
        const warning = token("--cy-dash-warning-icon", "#f9aa4f");
        const danger = token("--cy-dash-danger-icon", "#ff8982");
        const severityColor = (percent) => {
            if (percent >= 85) {
                return danger;
            }
            if (percent >= 70) {
                return warning;
            }
            return accent;
        };
        const withAlpha = (color, alpha) => {
            const value = String(color || "").trim();
            const hex = value.replace("#", "");
            if (value.startsWith("#") && (hex.length === 3 || hex.length === 6)) {
                const full =
                    hex.length === 3
                        ? hex
                              .split("")
                              .map((char) => char + char)
                              .join("")
                        : hex;
                const number = Number.parseInt(full, 16);
                return `rgba(${(number >> 16) & 255}, ${
                    (number >> 8) & 255
                }, ${number & 255}, ${alpha})`;
            }
            const rgb = value.match(/\d+(?:\.\d+)?/g);
            if (rgb && rgb.length >= 3) {
                return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
            }
            return value;
        };

        this.renderCpuSparkline({
            canvas: this.cpuChart && this.cpuChart(),
            lineColor: severityColor(cpuUsage),
            fillColor: withAlpha(severityColor(cpuUsage), 0.16),
        });
    }

    renderCpuSparkline({ canvas, lineColor, fillColor }) {
        if (!canvas || !this.cpuHistory.length) {
            return;
        }
        const labels = this.cpuHistory.map((sample) => sample.label);
        const points = this.cpuHistory.map((sample) => sample.value);
        if (this.cpuChartInstance) {
            const chart = this.cpuChartInstance;
            chart.data.labels = labels;
            chart.data.datasets[0].data = points;
            chart.data.datasets[0].borderColor = lineColor;
            chart.data.datasets[0].pointBackgroundColor = lineColor;
            chart.data.datasets[0].backgroundColor = fillColor;
            chart.update("none");
            return;
        }
        this.cpuChartInstance = new window.Chart(canvas, {
            type: "line",
            data: {
                labels,
                datasets: [
                    {
                        data: points,
                        borderColor: lineColor,
                        backgroundColor: fillColor,
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2,
                        pointRadius: (context) =>
                            context.dataIndex ===
                            context.dataset.data.length - 1
                                ? 3
                                : 0,
                        pointHoverRadius: 4,
                        pointBackgroundColor: lineColor,
                        pointBorderWidth: 0,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: false,
                interaction: { intersect: false, mode: "index" },
                layout: {
                    padding: { top: 10, right: 8, left: 4, bottom: 2 },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        displayColors: false,
                        callbacks: {
                            title: (items) =>
                                items.length ? items[0].label : "",
                            label: (context) => `${context.parsed.y}%`,
                        },
                    },
                },
                scales: {
                    x: { display: false },
                    y: { display: false, min: 0, max: 100 },
                },
            },
        });
    }

    destroyOverviewCharts() {
        if (this.cpuChartInstance) {
            this.cpuChartInstance.destroy();
            this.cpuChartInstance = null;
        }
    }

    getIdleTime() {
        rpc("/get_idle_time/timer").then((minutes) => {
            if (minutes) {
                this.minutes = minutes;
                this.idleTimer();
            }
        });
    }

    idleTimer() {
        this.cleanupIdleTimer();
        let updatedTimestamp = Date.now() + this.minutes * 60 * 1000;

        this._idleInterval = setInterval(() => {
            const distance = updatedTimestamp - Date.now();
            if (distance < 0) {
                this.cleanupIdleTimer();
                this.state.idleCountdown = "EXPIRED";
                window.location.replace("/web/session/logout");
                return;
            }
            const days = Math.floor(distance / (1000 * 60 * 60 * 24));
            const hours = Math.floor(
                (distance % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60)
            );
            const minutes = Math.floor(
                (distance % (1000 * 60 * 60)) / (1000 * 60)
            );
            const seconds = Math.floor((distance % (1000 * 60)) / 1000);
            this.state.idleCountdown = days
                ? `${days}d ${hours}h ${minutes}m ${seconds}s`
                : hours
                  ? `${hours}h ${minutes}m ${seconds}s`
                  : `${minutes}m ${seconds}s`;
        }, 1000);

        this._idleResetHandler = () => {
            updatedTimestamp = Date.now() + this.minutes * 60 * 1000;
        };
        this._idleHandlers = [
            "mousemove",
            "keypress",
            "click",
            "touchstart",
            "mousedown",
        ];
        for (const eventName of this._idleHandlers) {
            document.addEventListener(eventName, this._idleResetHandler);
        }
    }

    renderWeatherNotification() {
        try {
            const cached = JSON.parse(
                localStorage.getItem(
                    WEATHER_CACHE_KEY + ":" + this.user.userId
                ) || "null"
            );
            if (
                cached &&
                typeof cached.fetchedAt === "number" &&
                Date.now() - cached.fetchedAt < WEATHER_CACHE_TTL
            ) {
                this.state.weatherDetails = cached;
            }
        } catch {
        }

        rpc("/weather/notification/check")
            .then((data) => {
                if (data && data.cod == 200) {
                    const details = {
                        city: data.name,
                        temp: Math.floor(data.main.temp - 273),
                        description: data.weather[0].description,
                        weather: data.weather[0].main,
                        icon: data.weather[0].icon,
                        feelsLike: Math.round(data.main.feels_like - 273),
                        humidity: data.main.humidity,
                        windSpeed: Math.round(data.wind.speed * 10) / 10,
                        windDeg: data.wind.deg,
                        forecast: Array.isArray(data.forecast)
                            ? data.forecast
                            : [],
                        fetchedAt: Date.now(),
                    };
                    this.state.weatherDetails = details;
                    this.state.weatherSetup = false;
                    try {
                        localStorage.setItem(
                            WEATHER_CACHE_KEY + ":" + this.user.userId,
                            JSON.stringify(details)
                        );
                    } catch {
                    }
                } else {
                    this.clearWeatherDetails();
                }
            })
            .catch(() => this.clearWeatherDetails());
    }

    clearWeatherDetails() {
        this.state.weatherDetails = {};
        try {
            localStorage.removeItem(
                WEATHER_CACHE_KEY + ":" + this.user.userId
            );
        } catch {
        }
        this.state.weatherSetup = true;
    }

    async onWeatherSetupClick() {
        const viewId = await this.orm.call(
            "weather.setup.wizard",
            "get_wizard_form_view_id"
        );
        await this.action.doAction(
            {
                name: "Weather Settings",
                type: "ir.actions.act_window",
                res_model: "weather.setup.wizard",
                views: [[viewId, "form"]],
                target: "new",
            },
            { onClose: () => this.renderWeatherNotification() }
        );
    }

    onWeatherSetupKeydown(ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.onWeatherSetupClick();
        }
    }

    get weatherKpiIcon() {
        const group = String(
            this.state.weatherDetails.weather || ""
        ).toLowerCase();
        if (group === "clear") return "ri-sun-line";
        if (group === "clouds") return "ri-cloud-line";
        if (group === "rain") return "ri-rainy-line";
        if (group === "drizzle") return "ri-drizzle-line";
        if (group === "thunderstorm") return "ri-thunderstorms-line";
        if (group === "snow") return "ri-snowy-line";
        if (
            ["mist", "haze", "fog", "smoke", "dust", "ash", "sand"].includes(
                group
            )
        ) {
            return "ri-haze-2-line";
        }
        return "ri-cloudy-2-line";
    }

    get weatherKpiSegments() {
        const details = this.state.weatherDetails;
        if (details.temp === undefined) {
            return [];
        }
        const pos = Math.min(
            Math.max(((details.temp + 5) / 50) * 100, 0),
            100
        );
        return [
            { width: pos, cls: "bg-warning" },
            { width: 100 - pos, cls: "bg-primary" },
        ];
    }

    get weatherKpiTitle() {
        const details = this.state.weatherDetails;
        const condition = String(details.description || "");
        const capitalized =
            condition.charAt(0).toUpperCase() + condition.slice(1);
        if (capitalized && details.city) {
            return capitalized + " in " + details.city;
        }
        if (capitalized) {
            return capitalized;
        }
        return details.city || "Weather";
    }

    get weatherKpiDetails() {
        const details = this.state.weatherDetails;
        if (details.temp === undefined) {
            return [];
        }
        const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
        let windDir = "";
        if (typeof details.windDeg === "number") {
            windDir = " " + dirs[Math.round(details.windDeg / 45) % 8];
        }
        const wind =
            typeof details.windSpeed === "number"
                ? details.windSpeed + " m/s" + windDir
                : "—";
        const humidity =
            typeof details.humidity === "number"
                ? details.humidity + "%"
                : "—";
        return [
            { icon: "ri-windy-line", label: "Wind", value: wind },
            { icon: "ri-drop-line", label: "Humidity", value: humidity },
        ];
    }

    get weatherKpiLegend() {
        const details = this.state.weatherDetails;
        const palette = ["bg-warning", "bg-primary", "bg-danger"];
        const forecast = Array.isArray(details.forecast)
            ? details.forecast
            : [];
        if (forecast.length) {
            return forecast.map((step, index) => ({
                count: step.temp,
                unit: "°C",
                label: step.time,
                cls: palette[index % palette.length],
                tip: "Forecast at " + step.time,
            }));
        }
        if (details.temp === undefined) {
            return [];
        }
        return [
            {
                count: details.feelsLike ?? details.temp,
                label: "Feels Like (°C)",
                cls: "bg-warning",
                tip: "Feels like temperature",
            },
            {
                count: details.humidity ?? 0,
                label: "Humidity (%)",
                cls: "bg-primary",
                tip: "Relative humidity",
            },
            {
                count: details.windSpeed ?? 0,
                label: "Wind (m/s)",
                cls: "bg-danger",
                tip: "Wind speed",
            },
        ];
    }

    get profileCompaniesRow() {
        const activeCompanies = this.user.activeCompanies || [];
        const listed = activeCompanies.slice(0, 2);
        if (!listed.length) {
            return null;
        }
        const extra = Math.max(0, activeCompanies.length - listed.length);
        return {
            id: listed[0].id,
            names: listed.map((company) => company.name).join(", "),
            countText: extra
                ? " + " +
                  extra +
                  (extra === 1 ? " company" : " companies")
                : "",
            logos: listed.map((company) => ({
                id: company.id,
                src: `/web/image?model=res.company&field=logo&id=${company.id}`,
            })),
        };
    }

    async onClickCompany() {
        const row = this.profileCompaniesRow;
        const companyId =
            (row && row.id) ||
            (this.state.userProfile && this.state.userProfile.company_id);
        if (!companyId) {
            return;
        }
        this.action.doAction({
            name: "Company",
            type: "ir.actions.act_window",
            res_model: "res.company",
            res_id: companyId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async onClickPermissions() {
        this.action.doAction({
            name: "Permissions",
            type: "ir.actions.act_window",
            res_model: "res.groups",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["id", "in", this.groups]],
            target: "current",
        });
    }

    editBanner() {
        this.bannerFileInput()?.click();
    }

    async uploadBanner(ev) {
        const file = ev.target.files[0];
        const bannerEl = ev.target.closest(".cy_dashboard_profile_banner");
        ev.target.value = "";
        if (!file) {
            return;
        }
        const objectUrl = URL.createObjectURL(file);
        const aspectRatio =
            bannerEl && bannerEl.clientHeight
                ? bannerEl.clientWidth / bannerEl.clientHeight
                : 4;
        this.dialogService.add(BannerCropDialog, {
            imageUrl: objectUrl,
            aspectRatio,
            onConfirm: async (base64Data) => {
                URL.revokeObjectURL(objectUrl);
                try {
                    const result = await rpc("/user/upload_banner", {
                        banner_data: base64Data,
                    });
                    if (result.success) {
                        this.state.bannerUrl = `data:image/png;base64,${base64Data}`;
                    } else {
                        this.notification.add(
                            `Upload failed: ${result.error || "Unknown error"}`,
                            { type: "danger" }
                        );
                    }
                } catch {
                    this.notification.add("Upload failed", { type: "danger" });
                }
            },
        });
    }

    async renderBanner() {
        const userBanner = await this.orm.searchRead(
            "res.users",
            [["id", "=", this.userId]],
            ["banner_image"]
        );
        if (
            userBanner &&
            userBanner.length > 0 &&
            userBanner[0].banner_image
        ) {
            this.state.bannerUrl = `data:image/png;base64,${userBanner[0].banner_image}`;
        } else {
            this.state.bannerUrl = false;
        }
    }

    async renderNonAdminUserDetails() {
        if (!this.user.isAdmin) {
            const user = await this.orm.call(
                "res.users",
                "get_non_admin_user_details",
                [this.user.userId]
            );
            this.state.nonAdmin = user;
        }
    }

    onClickChangePassword() {
        this.action.doAction({
            name: "Change Password",
            type: "ir.actions.act_window",
            res_model: "change.password.own",
            views: [[this.view_id, "form"]],
            target: "new",
        });
    }

    onClickMobileAction(action, ev) {
        this.state.mobileMenuOpen = "";
        const dropdownEl = ev.currentTarget.closest(".dropdown");
        const menu = dropdownEl?.querySelector(".dropdown-menu");
        menu?.classList.remove("show", "showing");
        const toggle = dropdownEl?.querySelector("[data-bs-toggle='dropdown']");
        if (toggle) {
            toggle.setAttribute("aria-expanded", "false");
            const winDropdown = window.bootstrap?.Dropdown;
            if (
                winDropdown &&
                typeof winDropdown.getOrCreateInstance === "function"
            ) {
                winDropdown.getOrCreateInstance(toggle).hide();
            }
        }
        if (action === "permissions") {
            this.onClickPermissions();
        } else if (action === "password") {
            this.onClickChangePassword();
        }
    }

    toggleMobileMenuSection(section) {
        this.state.mobileMenuOpen =
            this.state.mobileMenuOpen === section ? "" : section;
    }

    async renderUserProfile() {
        const result = await this.orm.call(
            "res.users",
            "get_current_user_details"
        );
        const activeCompany = this.user.activeCompany;
        if (activeCompany && activeCompany.id) {
            result.company = activeCompany.name || result.company;
            result.company_id = activeCompany.id;
        }
        this.state.userProfile = result;
        this.userId = result.id;
        this.tz = result.current_tz;
    }

    _subscribeChatBus() {
        const busService = this.env.services && this.env.services["bus_service"];
        if (!busService || this._chatBusBound) {
            return;
        }
        this._chatBusBound = true;
        this._chatRefreshTimer = null;
        this._chatRefreshing = false;
        this._chatBusHandler = () => {
            if (this._chatBusDead) {
                return;
            }
            if (this._chatRefreshTimer) {
                clearTimeout(this._chatRefreshTimer);
            }
            this._chatRefreshTimer = setTimeout(() => {
                this._chatRefreshTimer = null;
                if (this._chatRefreshing) {
                    return;
                }
                this._chatRefreshing = true;
                Promise.resolve(this.renderChats())
                    .catch(() => {})
                    .then(() => {
                        this._chatRefreshing = false;
                    });
            }, 500);
        };
        busService.subscribe("discuss.channel/new_message", this._chatBusHandler);
    }

    _unsubscribeChatBus() {
        if (this._chatBusBound) {
            this._chatBusDead = true;
            if (this._chatRefreshTimer) {
                clearTimeout(this._chatRefreshTimer);
                this._chatRefreshTimer = null;
            }
            this._chatBusBound = false;
        }
    }

    async renderChats() {
        try {
            let partnerId = this.user.partnerId;
            if (!partnerId) {
                const me = await this.orm.searchRead(
                    "res.users",
                    [["id", "=", this.user.userId]],
                    ["partner_id"]
                );
                partnerId =
                    me && me[0] && me[0].partner_id && me[0].partner_id[0];
            }
            if (!partnerId) {
                this.state.chats = [];
                return;
            }

            const members = await this.orm.searchRead(
                "discuss.channel.member",
                [["partner_id", "=", partnerId]],
                ["channel_id"]
            );
            const channelIds = [
                ...new Set(
                    (members || [])
                        .map((member) => member.channel_id && member.channel_id[0])
                        .filter(Boolean)
                ),
            ];
            if (!channelIds.length) {
                this.state.chats = [];
                return;
            }

            const channels = await this.orm.searchRead(
                "discuss.channel",
                [
                    ["id", "in", channelIds],
                    ["channel_type", "=", "chat"],
                ],
                ["name"]
            );
            if (!channels.length) {
                this.state.chats = [];
                return;
            }

            const otherByChannel = new Map();
            const others = await this.orm.searchRead(
                "discuss.channel.member",
                [
                    ["channel_id", "in", channels.map((channel) => channel.id)],
                    ["is_self", "=", false],
                ],
                ["partner_id", "channel_id"]
            );
            for (const member of others || []) {
                const channelId = member.channel_id && member.channel_id[0];
                const partner =
                    member.partner_id && member.partner_id[0];
                if (
                    channelId &&
                    partner &&
                    !otherByChannel.has(channelId)
                ) {
                    otherByChannel.set(channelId, {
                        id: partner,
                        name: (member.partner_id && member.partner_id[1]) || "",
                    });
                }
            }
            const otherPartnerIds = [
                ...new Set(
                    [...otherByChannel.values()].map((other) => other.id)
                ),
            ];
            if (otherPartnerIds.length) {
                const partnerNames = await this.orm.searchRead(
                    "res.partner",
                    [["id", "in", otherPartnerIds]],
                    ["name"]
                );
                const nameById = new Map(
                    (partnerNames || []).map((partner) => [
                        partner.id,
                        partner.name,
                    ])
                );
                for (const other of otherByChannel.values()) {
                    if (nameById.has(other.id)) {
                        other.name = nameById.get(other.id);
                    }
                }
            }

            const messages = await this.orm.searchRead(
                "mail.message",
                [
                    ["model", "=", "discuss.channel"],
                    ["res_id", "in", channels.map((channel) => channel.id)],
                    ["message_type", "=", "comment"],
                ],
                ["author_id", "body", "date", "res_id"],
                { order: "date desc", limit: 200 }
            );
            const latestByChannel = new Map();
            for (const message of messages || []) {
                if (!latestByChannel.has(message.res_id)) {
                    latestByChannel.set(message.res_id, message);
                }
            }

            this.state.chats = [...latestByChannel.values()]
                .sort((a, b) =>
                    String(b.date || "").localeCompare(String(a.date || ""))
                )
                .slice(0, 8)
                .map((message) => {
                    const channel = channels.find(
                        (item) => item.id === message.res_id
                    );
                    const other = otherByChannel.get(message.res_id);
                    const author =
                        message.author_id && message.author_id[0];
                    const isSelf = author === partnerId;
                    const displayName =
                        (other && other.name) ||
                        (channel && channel.name) ||
                        "Unknown";
                    return {
                        id: message.id,
                        author: displayName,
                        initial: (displayName[0] || "?").toUpperCase(),
                        avatarUrl: other
                            ? `/web/image/res.partner/${other.id}/avatar_128`
                            : partnerId
                              ? `/web/image/res.partner/${partnerId}/avatar_128`
                              : null,
                        preview:
                            (isSelf ? "You: " : "") +
                            this.stripHtmlPreview(message.body),
                        timeLabel: this.formatChatTime(message.date),
                        model: "discuss.channel",
                        resId: message.res_id,
                        partnerId: other ? other.id : partnerId,
                    };
                });
        } catch (error) {
            console.error("renderChats failed:", error);
            this.state.chats = [];
        }
    }

    stripHtmlPreview(html) {
        const div = document.createElement("div");
        div.innerHTML = html || "";
        const text = (div.textContent || "").replace(/\s+/g, " ").trim();
        return text.length > 80 ? text.slice(0, 80) + "…" : text;
    }

    formatChatTime(value) {
        if (!value) return "";
        const date = new Date(String(value).replace(" ", "T") + "Z");
        if (isNaN(date)) return value;
        const now = new Date();
        if (date.toDateString() === now.toDateString()) {
            return date.toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
            });
        }
        return date.toLocaleDateString([], { day: "numeric", month: "short" });
    }

    openDiscuss() {
        try {
            this.action.doAction("mail.action_discuss");
        } catch (error) {
            console.error("Unable to open Discuss:", error);
        }
    }

    openChat(chat) {
        if (!chat) {
            return;
        }
        const mailStore = this.env.services["mail.store"];
        if (mailStore && chat.resId && mailStore.Thread) {
            // Open the existing conversation itself. Going through
            // `openChat({partnerId})` creates/fetches a direct chat with the
            // other member, and Discuss refuses partners without a dedicated
            // user — which is exactly what the Cyllo AI assistant is.
            Promise.resolve(
                mailStore.Thread.getOrFetch(
                    { model: "discuss.channel", id: chat.resId },
                    ["channel_type"]
                )
            )
                .then((thread) => {
                    if (!thread || thread.open({ focus: true }) === false) {
                        this.openDiscuss();
                    }
                })
                .catch(() => this.openDiscuss());
            return;
        }
        if (chat.partnerId && mailStore) {
            Promise.resolve(
                mailStore.openChat({ partnerId: chat.partnerId })
            ).catch(() => this.openDiscuss());
            return;
        }
        this.openDiscuss();
    }

    async renderShortcuts() {
        try {
            const shortcuts = await this.orm.call(
                "res.users",
                "get_quick_access_shortcuts"
            );
            this.state.shortcuts = (shortcuts || []).filter(
                (shortcut) => shortcut.menu_id || shortcut.action_id
            );
        } catch (error) {
            console.error("Error fetching shortcuts:", error);
            this.state.shortcuts = [];
        }
    }

    async onQuickAccessSortDrop({ element, previous, next }) {
        const getId = (node) => {
            if (!node || !node.dataset || !node.dataset.shortcutId) {
                return false;
            }
            if (
                node.classList &&
                node.classList.contains("cy_dashboard_qa_placeholder")
            ) {
                return false;
            }
            return node.dataset.shortcutId;
        };
        const draggedId = String(getId(element) || "");
        if (!draggedId) {
            return;
        }

        const top = [...(this.state.shortcuts || [])];
        const from = top.findIndex(
            (shortcut) => String(shortcut.id) === draggedId
        );
        if (from < 0) {
            return;
        }
        const [moved] = top.splice(from, 1);
        const prevId = previous ? String(getId(previous) || "") : "";
        const nextId = next ? String(getId(next) || "") : "";

        if (prevId && prevId !== draggedId) {
            const index = top.findIndex(
                (shortcut) => String(shortcut.id) === prevId
            );
            if (index >= 0) {
                top.splice(index + 1, 0, moved);
            } else {
                top.push(moved);
            }
        } else if (nextId && nextId !== draggedId) {
            const index = top.findIndex(
                (shortcut) => String(shortcut.id) === nextId
            );
            if (index >= 0) {
                top.splice(index, 0, moved);
            } else {
                top.push(moved);
            }
        } else if (previous) {
            top.push(moved);
        } else if (next) {
            top.unshift(moved);
        } else {
            top.push(moved);
        }

        const seen = new Set();
        const deduped = [];
        for (const shortcut of top) {
            const key = String(shortcut.id);
            if (seen.has(key)) {
                continue;
            }
            seen.add(key);
            deduped.push(shortcut);
        }
        for (const shortcut of this.state.shortcuts || []) {
            if (!seen.has(String(shortcut.id))) {
                seen.add(String(shortcut.id));
                deduped.push(shortcut);
            }
        }
        this.state.shortcuts = deduped;
        try {
            await this.orm.call("res.users", "reorder_quick_access", [
                this.state.shortcuts.map((shortcut) => shortcut.id),
            ]);
        } catch (error) {
            console.error("Error persisting shortcut order:", error);
        }
        this._suppressShortcutClick = true;
        setTimeout(() => {
            this._suppressShortcutClick = false;
        }, 100);
    }

    getShortcutIcon(shortcut) {
        const appId = shortcut.app_id;
        const app = appId ? this.menuService.getMenu(appId) : null;
        if (app && app.webIconData) {
            return app.webIconData.startsWith("data:") ||
                app.webIconData.startsWith("/")
                ? app.webIconData
                : `data:image/png;base64,${app.webIconData}`;
        }
        if (appId) {
            return `/web/image/ir.ui.menu/${appId}/web_icon_data`;
        }
        return "/cyllo_dashboard/static/src/img/folder.png";
    }

    getShortcutViewInfo(shortcut) {
        const viewType = shortcut?.view_type;
        return viewType ? session.view_info?.[viewType] : null;
    }

    getShortcutViewIcon(shortcut) {
        return this.getShortcutViewInfo(shortcut)?.icon || "";
    }

    getShortcutViewLabel(shortcut) {
        return (
            this.getShortcutViewInfo(shortcut)?.display_name ||
            shortcut?.view_type ||
            ""
        );
    }

    getShortcutPath(shortcut) {
        return (shortcut && (shortcut.path || shortcut.name)) || "";
    }

    onShortcutSearch(ev) {
        this.state.shortcutSearch = ev.target.value;
    }

    get filteredShortcuts() {
        const term = (this.state.shortcutSearch || "").trim().toLowerCase();
        const list = this.state.shortcuts || [];
        if (!term) {
            return list;
        }
        return list.filter((shortcut) =>
            (shortcut.name || "").toLowerCase().includes(term)
        );
    }

    onChatSearch(ev) {
        this.state.chatSearch = ev.target.value;
    }

    get filteredChats() {
        const term = (this.state.chatSearch || "").trim().toLowerCase();
        const list = this.state.chats || [];
        if (!term) {
            return list;
        }
        return list.filter(
            (chat) =>
                (chat.author || "").toLowerCase().includes(term) ||
                (chat.preview || "").toLowerCase().includes(term)
        );
    }

    async onChangeLang(ev) {
        const langCode = typeof ev === "string" ? ev : ev.target.value;
        await this.orm.write("res.users", [this.userId], { lang: langCode });
        this.action.doAction("reload_context");
    }

    async onChangeTimezone(ev) {
        const tzCode = typeof ev === "string" ? ev : ev.target.value;
        await this.orm.write("res.users", [this.userId], { tz: tzCode });
        this.action.doAction("reload_context");
    }

    async onClickShortCutMenu(shortcut) {
        if (this._suppressShortcutClick) {
            this._suppressShortcutClick = false;
            return;
        }
        const menu = shortcut.menu_id
            ? this.menuService.getMenu(shortcut.menu_id)
            : null;
        const actionId = menu?.actionID || shortcut.action_id;
        if (!actionId) {
            return;
        }
        const options = { clearBreadcrumbs: true };
        if (menu) {
            options.onActionReady = () => this.menuService.setCurrentMenu(menu);
        }
        if (shortcut.view_type) {
            options.viewType = shortcut.view_type;
        }
        await this.action.doAction(actionId, options);
    }

    async onCreateShortcutRecord(shortcut) {
        const menu = shortcut.menu_id
            ? this.menuService.getMenu(shortcut.menu_id)
            : null;
        const actionId = menu?.actionID || shortcut.action_id;
        if (!actionId) {
            return;
        }
        const options = {
            clearBreadcrumbs: true,
            viewType: "form",
        };
        if (menu) {
            options.onActionReady = () => this.menuService.setCurrentMenu(menu);
        }
        await this.action.doAction(actionId, options);
    }

    async _syncOverviewMenu() {
        try {
            const app = this.menuService
                .getApps()
                .find((menu) =>
                    String(menu.xmlid || "").endsWith(
                        "menu_cyllo_dashboard_root"
                    )
                );
            if (!app) {
                return;
            }
            const current = this.menuService.getCurrentApp();
            if (!current || current.appID !== app.appID) {
                this.menuService.setCurrentMenu(app);
            }
        } catch {
        }
    }

    renderUserKpi() {
        this.orm.call("res.users", "get_user_presence_kpi").then((result) => {
            this.state.userKpi = result || {};
        });
    }

    onClickUserKpi(filter) {
        const kpi = this.state.userKpi || {};
        const idsByFilter = {
            total: kpi.total_ids,
            internal: kpi.internal_ids,
            portal: kpi.portal_ids,
            online: kpi.online_ids,
            away: kpi.away_ids,
            offline: kpi.offline_ids,
        };
        const titles = {
            total: "Total Users",
            internal: "Internal Users",
            portal: "Portal Users",
            online: "Online Users",
            away: "Away Users",
            offline: "Offline Users",
        };
        const ids = idsByFilter[filter] || [];
        this.action.doAction({
            name: titles[filter] || "Users",
            type: "ir.actions.act_window",
            res_model: "res.users",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["id", "in", ids.length ? ids : [0]]],
            target: "current",
        });
    }

    pct(part, total) {
        if (!total) {
            return 0;
        }
        return Math.min(Math.max((part / total) * 100, 0), 100);
    }

    get onlineWidth() {
        const kpi = this.state.userKpi || {};
        return this.pct(kpi.online || 0, kpi.internal || 0);
    }

    get awayWidth() {
        const kpi = this.state.userKpi || {};
        return this.pct(kpi.away || 0, kpi.internal || 0);
    }

    get offlineWidth() {
        const kpi = this.state.userKpi || {};
        return this.pct(kpi.offline || 0, kpi.internal || 0);
    }

    get storageUsedWidth() {
        const insights = this.state.performanceInsights || {};
        return this.pct(
            insights.used_memory || 0,
            insights.total_memory || 0
        );
    }

    get storageFreeWidth() {
        const insights = this.state.performanceInsights || {};
        const total = Number(insights.total_memory) || 0;
        const used = Number(insights.used_memory) || 0;
        return this.pct(Math.max(total - used, 0), total);
    }

    get storageFreeGb() {
        const insights = this.state.performanceInsights || {};
        const total = Number(insights.total_memory) || 0;
        const used = Number(insights.used_memory) || 0;
        return Math.round(Math.max(total - used, 0) * 100) / 100;
    }

    get storageUsedPercent() {
        return Math.round(this.storageUsedWidth * 10) / 10;
    }

    get storageStatusClass() {
        if (this.storageUsedWidth >= 85) {
            return "is-danger";
        }
        if (this.storageUsedWidth >= 70) {
            return "is-warning";
        }
        return "";
    }

    get ramUsedWidth() {
        const insights = this.state.performanceInsights || {};
        return Math.min(Math.max(Number(insights.ram_percent) || 0, 0), 100);
    }

    get ramFreeWidth() {
        return Math.max(100 - this.ramUsedWidth, 0);
    }

    get ramUsedGb() {
        const insights = this.state.performanceInsights || {};
        const total = Number(insights.total_ram) || 0;
        const percent = Number(insights.ram_percent) || 0;
        return Math.round(((total * percent) / 100) * 100) / 100;
    }

    get ramFreeGb() {
        const insights = this.state.performanceInsights || {};
        const total = Number(insights.total_ram) || 0;
        return Math.round(Math.max(total - this.ramUsedGb, 0) * 100) / 100;
    }

    get ramUsedPercent() {
        return Math.round(this.ramUsedWidth * 10) / 10;
    }

    get ramStatusClass() {
        if (this.ramUsedWidth >= 85) {
            return "is-danger";
        }
        if (this.ramUsedWidth >= 70) {
            return "is-warning";
        }
        return "";
    }

    get cpuUsedWidth() {
        const insights = this.state.performanceInsights || {};
        return Math.min(
            Math.max(Number(insights.total_cpu_usage) || 0, 0),
            100
        );
    }

    get cpuIdleWidth() {
        return Math.max(100 - this.cpuUsedWidth, 0);
    }

    get cpuIdlePercent() {
        return Math.round(this.cpuIdleWidth * 10) / 10;
    }

    get cpuUsedPercent() {
        return Math.round(this.cpuUsedWidth * 10) / 10;
    }

    async renderLoginUserDetails() {
        const [result, total] = await Promise.all([
            this.orm.searchRead(
                "login.user.detail",
                [],
                ["name", "date_time", "ip_address", "res_user_id"],
                { order: "id desc", limit: 6 }
            ),
            this.orm.searchCount("login.user.detail", []),
        ]);
        this.state.loginUserDetails = result;
        this.state.loginUserTotal = total;
    }

    onClickLoginUser(login) {
        if (!login.id) {
            return;
        }
        this.action.doAction({
            name: login.name || "Login Detail",
            type: "ir.actions.act_window",
            res_model: "login.user.detail",
            res_id: login.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAllLoginHistory() {
        this.action.doAction("cyllo_dashboard.action_view_login_details");
    }

    onQaScrollDown() {
        const grid = this.quickAccessGrid();
        if (grid) {
            grid.scrollTo({ top: grid.scrollHeight, behavior: "smooth" });
        }
    }

    openAllActivities() {
        document.body.click();
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Activities",
            res_model: "mail.activity",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["user_id", "=", this.userId]],
            context: { force_search_count: 1 },
            target: "current",
        });
    }

    openUserProfile() {
        document.body.click();
        if (!this.userId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: this.state.userProfile?.name || "User",
            res_model: "res.users",
            res_id: this.userId,
            views: [[false, "form"]],
            context: { form_view_ref: "base.view_users_form" },
            target: "current",
        });
    }

    formatLoginDateTime(dateTime) {
        if (!dateTime) {
            return "";
        }
        const date = new Date(String(dateTime).replace(" ", "T") + "Z");
        if (isNaN(date)) {
            return dateTime;
        }
        return date.toLocaleString(undefined, {
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    async getActivities() {
        const userId = this.userId ?? this.user.userId;
        const [groups, typeRows] = await Promise.all([
            this.orm.call("res.users", "get_dashboard_activities"),
            this.orm.formattedReadGroup(
                "mail.activity",
                [["user_id", "=", userId]],
                ["activity_type_id"],
                ["__count"]
            ),
        ]);
        this.state.activities = groups;
        const typeCounts = typeRows
            .map((row) => ({
                id: row.activity_type_id && row.activity_type_id[0],
                name: (row.activity_type_id && row.activity_type_id[1]) || "Other",
                count: row.__count || 0,
            }))
            .sort((a, b) => b.count - a.count);

        const typeIds = typeCounts.map((row) => row.id).filter(Boolean);
        let typeRecords = [];
        if (typeIds.length) {
            try {
                typeRecords = await this.orm.searchRead(
                    "mail.activity.type",
                    [["id", "in", typeIds]],
                    ["icon"]
                );
            } catch {
                typeRecords = [];
            }
        }
        const iconById = {};
        for (const record of typeRecords) {
            iconById[record.id] = record.icon || "";
        }
        this.state.activityTypeCounts = typeCounts.map((row) => ({
            ...row,
            icon: iconById[row.id] || "",
        }));
    }

    openActivityGroup(group, filter = "all") {
        document.body.click();
        const context = {
            force_search_count: 1,
        };
        if (filter === "all") {
            context.search_default_activities_overdue = 1;
            context.search_default_activities_today = 1;
        } else {
            context["search_default_activities_" + filter] = 1;
        }
        let domain = [["activity_ids.user_id", "=", this.userId]];
        if (group.model === "mail.activity") {
            domain = [["user_id", "=", this.userId]];
        }
        this.action.doAction(
            {
                context,
                domain,
                name: group.name,
                res_model: group.model,
                type: "ir.actions.act_window",
                views: this.availableViews(group),
            },
            { viewType: group.view_type }
        );
    }

    get activitiesTotalCount() {
        return this.activityKpiLegend.reduce(
            (total, item) => total + (item.count || 0),
            0
        );
    }

    get activitiesLateTotal() {
        return (this.state.activities || []).reduce(
            (total, group) =>
                total +
                (group.type === "activity" ? group.overdue_count || 0 : 0),
            0
        );
    }

    get activitiesTodayTotal() {
        return (this.state.activities || []).reduce(
            (total, group) =>
                total +
                (group.type === "meeting"
                    ? group.meetings
                        ? group.meetings.length
                        : 0
                    : group.today_count || 0),
            0
        );
    }

    get activitiesFutureTotal() {
        return (this.state.activities || []).reduce(
            (total, group) => total + (group.planned_count || 0),
            0
        );
    }

    get userKpiLegend() {
        const kpi = this.state.userKpi || {};
        const groups = [
            {
                filter: "online",
                label: "Online",
                cls: "bg-primary",
                ids: kpi.online_ids,
                count: kpi.online,
            },
            {
                filter: "away",
                label: "Away",
                cls: "bg-warning",
                ids: kpi.away_ids,
                count: kpi.away,
            },
            {
                filter: "offline",
                label: "Offline",
                cls: "bg-danger",
                ids: kpi.offline_ids,
                count: kpi.offline,
            },
            {
                filter: "portal",
                label: "Portal",
                cls: "bg-secondary",
                ids: kpi.portal_ids,
                count: kpi.portal,
                separated: true,
            },
        ];
        return groups.map((group) => {
            const ids = Array.isArray(group.ids) ? group.ids : [];
            return {
                count:
                    typeof group.count === "number" ? group.count : ids.length,
                label: group.label,
                cls: group.cls,
                filter: group.filter,
                tip: "View " + group.label + " users",
                separated: Boolean(group.separated),
                avatars:
                    group.count && !group.separated
                        ? ids.slice(0, 2).map((id) => this.imageLoader(id))
                        : [],
            };
        });
    }

    get activityKpiLegend() {
        const groups = Array.isArray(this.state.activities)
            ? this.state.activities
            : [];

        const meetings = groups
            .filter((group) => group.type === "meeting")
            .reduce(
                (sum, group) =>
                    sum + (group.meetings ? group.meetings.length : 0),
                0
            );
        const palette = ["bg-primary", "bg-warning", "bg-danger"];
        const iconPalette = {
            "bg-primary": "cy_kpi_icon_primary",
            "bg-warning": "cy_kpi_icon_warning",
            "bg-danger": "cy_kpi_icon_danger",
        };
        const legend = [];
        if (meetings) {
            legend.push({
                count: meetings,
                label: "Meetings",
                cls: "bg-primary",
                icon: "ri-calendar-line",
                iconColor: iconPalette["bg-primary"],
                filter: "all",
                tip: "Open all upcoming activities",
            });
        }
        const types = this.state.activityTypeCounts || [];
        const topCount = meetings ? 1 : 2;
        types.slice(0, topCount).forEach((item, index) => {
            const cls = palette[(index + 1) % palette.length];
            legend.push({
                count: item.count,
                label: item.name,
                cls,
                icon: item.icon || "",
                iconColor: iconPalette[cls],
                filter: "all",
                tip: "Open all upcoming activities",
            });
        });
        const rest = types
            .slice(topCount)
            .reduce((sum, item) => sum + (item.count || 0), 0);
        if (rest) {
            const othersCls = meetings ? "bg-danger" : "bg-primary";
            legend.push({
                count: rest,
                label: "Others",
                cls: othersCls,
                icon: "ri-time-line",
                iconColor: iconPalette[othersCls],
                filter: "all",
                tip: "Open all upcoming activities",
            });
        }
        return legend;
    }

    get activityKpiSegments() {
        const legend = this.activityKpiLegend;
        const total = this.activitiesTotalCount || 0;
        let accumulated = 0;
        return legend.map((item, index) => {
            const isLast = index === legend.length - 1;
            const width =
                !item.count || !total
                    ? 0
                    : isLast
                      ? Math.round((100 - accumulated) * 10) / 10
                      : Math.round((item.count / total) * 1000) / 10;
            accumulated += width;
            return {
                width,
                cls: item.cls,
                filter: "all",
                tip: item.tip,
            };
        });
    }

    get loginHistoryCount() {
        const total = this.state.loginUserTotal;
        if (typeof total === "number") {
            return total;
        }
        const logins = this.state.loginUserDetails;
        return Array.isArray(logins) ? logins.length : 0;
    }

    openGroupRow(group) {
        if (group.type === "meeting") {
            this.handleGroupClick(group);
        } else if (group.model === "mail.activity") {
            this.openActivityGroup(group);
        } else {
            this.openActivityView(group);
        }
    }

    openActivityView(group) {
        document.body.click();
        this.action.doAction(
            {
                context: { force_search_count: 1 },
                domain: [["activity_ids.user_id", "=", this.userId]],
                name: group.name,
                res_model: group.model,
                type: "ir.actions.act_window",
                views: [
                    [false, "activity"],
                    [false, "list"],
                    [false, "form"],
                ],
            },
            { viewType: "activity" }
        );
    }

    getUpcomingIcon(group) {
        return group.type === "meeting"
            ? "ri-calendar-line"
            : "ri-calendar-check-line";
    }

    handleGroupClick(group) {
        if (group.type === "meeting") {
            const today = new Date();
            const start = today.toISOString().split("T")[0] + " 00:00:00";
            const end = today.toISOString().split("T")[0] + " 23:59:59";
            this.action.doAction({
                type: "ir.actions.act_window",
                name: "Meetings",
                res_model: "calendar.event",
                views: [
                    [false, "kanban"],
                    [false, "form"],
                ],
                domain: [
                    ["start", ">=", start],
                    ["start", "<=", end],
                ],
                target: "current",
            });
        } else {
            this.openActivityGroup(group);
        }
    }

    availableViews() {
        return [
            [false, "kanban"],
            [false, "list"],
            [false, "form"],
            [false, "activity"],
        ];
    }

    renderPerformanceInsight() {
        rpc("/performance/memory").then((memoryResult) => {
            if (this._dashboardDestroyed) {
                return;
            }
            Object.assign(this.state.performanceInsights, memoryResult);
        });
        if (this.user.isAdmin) {
            this.fetchPerformanceSample();
            if (!this._performancePoll) {
                this._performancePoll = setInterval(
                    () => this.fetchPerformanceSample(),
                    CPU_SAMPLE_INTERVAL
                );
            }
        }
    }

    fetchPerformanceSample() {
        if (this._performanceFetching) {
            return;
        }
        this._performanceFetching = true;
        rpc("/performance")
            .then((performanceResult) => {
                if (
                    this._dashboardDestroyed ||
                    !performanceResult ||
                    !performanceResult.is_admin
                ) {
                    return;
                }
                this.pushCpuSample(performanceResult.total_cpu_usage);
                if (!this.state.performanceInsights.is_admin) {
                    Object.assign(
                        this.state.performanceInsights,
                        performanceResult
                    );
                } else {
                    this.state.performanceInsights.total_cpu_usage =
                        performanceResult.total_cpu_usage;
                }
                this.renderOverviewCharts();
            })
            .catch(() => {})
            .finally(() => {
                this._performanceFetching = false;
            });
    }

    get cpuHistoryStorageKey() {
        return `${CPU_HISTORY_KEY}:${this.user.userId}`;
    }

    loadCpuHistory() {
        try {
            const raw = browser.sessionStorage.getItem(
                this.cpuHistoryStorageKey
            );
            const samples = JSON.parse(raw || "[]");
            if (!Array.isArray(samples)) {
                return [];
            }
            const cutoff = Date.now() - CPU_HISTORY_WINDOW;
            return samples
                .filter(
                    (sample) =>
                        sample &&
                        Number.isFinite(sample.time) &&
                        Number.isFinite(sample.value) &&
                        sample.time >= cutoff
                )
                .map((sample) => ({
                    value: Math.min(Math.max(sample.value, 0), 100),
                    time: sample.time,
                    label: this.formatCpuSampleLabel(sample.time),
                }));
        } catch {
            return [];
        }
    }

    saveCpuHistory() {
        try {
            browser.sessionStorage.setItem(
                this.cpuHistoryStorageKey,
                JSON.stringify(this.cpuHistory)
            );
        } catch {
        }
    }

    formatCpuSampleLabel(time) {
        return new Date(time).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        });
    }

    pushCpuSample(value) {
        const now = Date.now();
        const cpu = Math.min(Math.max(Number(value) || 0, 0), 100);
        const cutoff = now - CPU_HISTORY_WINDOW;
        this.cpuHistory = this.cpuHistory.filter(
            (sample) => sample.time >= cutoff
        );
        this.cpuHistory.push({
            value: cpu,
            time: now,
            label: this.formatCpuSampleLabel(now),
        });
        this.saveCpuHistory();
    }

    stopPerformancePolling() {
        if (this._performancePoll) {
            clearInterval(this._performancePoll);
            this._performancePoll = null;
        }
    }
}

actionRegistry.add("cyllo_user_dashboard", UserDashboard);
// The dashboard lives at /cyllo/home. Core registers a built-in "home" client
// action (a redirect to /) under that same key, and URL states are resolved by
// registry key before action path. Override it so /cyllo/home mounts the
// dashboard instead of redirecting to the launchpad.
actionRegistry.add("home", UserDashboard, { force: true });
