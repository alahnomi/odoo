/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import {
    Component,
    onWillDestroy,
    onWillStart,
    proxy,
    signal,
    useLayoutEffect,
    useSubEnv,
} from "@odoo/owl";
import { Apps } from "./apps";
import { AppSearchBar } from "./app_search_bar";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { ColorList } from "@web/core/colorlist/colorlist";
import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";
import { user } from "@web/core/user";
import { loadDotLottie } from "@cyllo_web/core/dotlottie/dotlottie_loader";

const storageKey = (key) => `${key}_${session.db}`;

/** Cross-fade the text of an element (500ms out, then 500ms in). */
function fadeToText(el, text) {
    if (!el?.isConnected || typeof el.animate !== "function") {
        return;
    }
    const fadeOut = el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 500, fill: "forwards" });
    fadeOut.onfinish = () => {
        if (!el.isConnected) {
            return;
        }
        el.textContent = text;
        el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 500, fill: "forwards" });
    };
}

const COLORPICKER = ['cy_onboarding_color_label_transparent', 'cy_onboarding_color_label_red', 'cy_onboarding_color_label_orange', 'cy_onboarding_color_label_yellow', 'cy_onboarding_color_label_blue', 'cy_onboarding_color_label_sakura', 'cy_onboarding_color_label_beige', 'cy_onboarding_color_label_turquoise', 'cy_onboarding_color_label_purple', 'cy_onboarding_color_label_pink', 'cy_onboarding_color_label_green', 'cy_onboarding_color_label_lavender']


export class Onboarding extends Component {
    static template = "cyllo_web.onboarding";
    static components = {
        Apps,
        AppSearchBar,
        SelectMenu,
        ColorList,
    };

    async setup() {
        this.showLoading = false
        useLayoutEffect(() => {
            const showLoading = () => {
                const erpFacts = [
                    "Cyllo is an open-source ERP designed to streamline business processes.",
                    "Cyllo analytics boost decision-making and drive growth.",
                    "AI-powered Cyllo offers advanced BI for smarter insights.",
                    "Cyllo's modular design customizes ERP for Sales, HR, and more.",
                    "User-friendly Cyllo helps teams adapt quickly, improving productivity."
                ];
                var factIndex = 0;
                if (this.rootRef()) {
                    this.rootRef().querySelector('#cy_onboarding_cyllo_info').textContent = erpFacts[factIndex];
                }
                factIndex++;
                return setInterval(() => {
                    const info = this.rootRef()?.querySelector('#cy_onboarding_cyllo_info');
                    if (!info) {
                        clearInterval(timeSetter);
                        return;
                    }
                    fadeToText(info, erpFacts[factIndex]);
                    factIndex = (factIndex + 1) % erpFacts.length;
                }, 5000);
            }
            var timeSetter;
            if (this.showLoading) {
                timeSetter = showLoading()
            } else {
                clearInterval(timeSetter)
            }
            return () => {
                clearInterval(timeSetter)
            }
        }, () => [this.showLoading])
        // The loading animation uses <dotlottie-player>: fetch it while the data loads.
        loadDotLottie().catch(() => {});
        this.ormService = useService("orm");
        this.menuService = useService("menu");
        this.notification = useService("notification");
        document.querySelector(".o_main_navbar")?.style.setProperty("display", "none");
        document.querySelector(".cy_menu_sidebar")?.style.setProperty("display", "none");
        document.querySelector(".o_action_manager")?.style.setProperty("padding-left", "0", "important");
        this.rootRef = signal.ref()
        this.radioState = proxy({
            selectedColor: false
        })
        const storedAppsToInstall = sessionStorage.getItem(storageKey('apps_to_install'));
        const storedAppDetails = sessionStorage.getItem(storageKey('app_details'));
        const storedIndustryApps = sessionStorage.getItem(storageKey('industry_apps'));
        let parsedAppsToInstall;
        let parsedAppDetails;
        let parsedIndustryApps;
        try {
            parsedAppsToInstall = storedAppsToInstall ? JSON.parse(storedAppsToInstall) : [];
            parsedAppDetails = storedAppDetails ? JSON.parse(storedAppDetails) : [];
            parsedIndustryApps = storedIndustryApps ? JSON.parse(storedIndustryApps) : [];
        } catch (error) {
            parsedAppsToInstall = [];
            parsedAppDetails = [];
            parsedIndustryApps = [];
        }
        this.state = proxy({
            apps_to_install: parsedAppsToInstall,
            app_details: parsedAppDetails,
            loading: false,
            skipClicked: false,
            country: 0,
            states: [],
            industries: [],
            industryVerticals: [],
            industry: false,
            selected_industry_vertical: sessionStorage.getItem(storageKey('selected_industry_vertical'))
                ? Number(sessionStorage.getItem(storageKey('selected_industry_vertical')))
                : false,
            industry_apps: parsedIndustryApps,
            user: false,
            selectedPanelOpen: false,
            all_modules: false,
            image: null,
            imageMimeType: null,
            template: sessionStorage.getItem(storageKey('template')) || 'company',
        });
        this.orm = useService("orm");
        this.isHidden = false;
        this.lastSearchDomain = [];
        this.matchingAppIds = null;
        onWillStart(async () => await this.load_data());
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.getStartedClicked = false
        useBus(this.env.bus, "update_selected_apps", (ev) => {
            this.select_app(ev.detail.app_id);
        });
        useSubEnv({
            get_loading: this.Loading.bind(this),
            user_data: this.state.user_data,
        });
        onWillDestroy(() => setTimeout(() => {
            if (this.getStartedClicked) {
                window.location.reload()
            }
        }, 1000)
        )
        if (localStorage.getItem(storageKey("Reload")) === "true") {
            localStorage.setItem(storageKey("Reload"), false)
            sessionStorage.removeItem(storageKey('template'));
            sessionStorage.removeItem(storageKey('apps'));
            sessionStorage.removeItem(storageKey('apps_to_install'));
            sessionStorage.removeItem(storageKey('app_details'));
            sessionStorage.removeItem(storageKey('industry_apps'));
            sessionStorage.removeItem(storageKey('selected_industry_vertical'));
            document.querySelector(".o_main_navbar")?.style.setProperty("display", "flex");
            document.querySelector(".cy_menu_sidebar")?.style.setProperty("display", "flex");
            document.querySelector(".o_action_manager")?.style.removeProperty("padding-left");
            const homeApp = this.menuService
                .getApps()
                .find((app) => app.xmlid === "cyllo_dashboard.menu_cyllo_dashboard_root");
            if (homeApp) {
                await this.menuService.selectMenu(homeApp);
            } else if (registry.category("actions").contains("cyllo_user_dashboard")) {
                await this.action.doAction({
                    type: 'ir.actions.client',
                    name: _t('Dashboard'),
                    tag: 'cyllo_user_dashboard',
                });
            } else {
                let firstMenu = null;
                for (const app of this.menuService.getApps()) {
                    firstMenu = this._getFirstActionableMenu(app);
                    if (firstMenu) {
                        break;
                    }
                }
                if (firstMenu) {
                    await this.menuService.selectMenu(firstMenu);
                }
            }
            this.env.bus.trigger("RESET_MENUS", {
                mainMenu: true,
            });
        }
    }

    _getFirstActionableMenu(menu) {
        if (!menu || menu.xmlid === "cyllo_web.menu_action_first_time") {
            return null;
        }
        if (menu.actionID) {
            return menu;
        }
        for (const childId of menu.children || []) {
            const firstMenu = this._getFirstActionableMenu(
                this.menuService.getMenu(childId)
            );
            if (firstMenu) {
                return firstMenu;
            }
        }
        return null;
    }

    updateLoadingContent() {
        this.showLoading = true;
    }

    setTemplate(newTemplate) {
        this.state.template = newTemplate;
        sessionStorage.setItem(storageKey('template'), newTemplate);
        if (newTemplate === 'user' && this.state.user_data) {
            this.loadUsers();
        }
    }

    /**
     * Fetches the users (and the language names they display) for the
     * "Users" step. They are not part of the data loaded when onboarding starts.
     */
    async loadUsers() {
        try {
            const { users, res_lang } = await this.ormService.call(
                "res.users",
                "custom_users_data",
                []
            );
            this.state.user_data.users = users;
            this.state.user_data.res_lang = res_lang;
        } catch (error) {
            console.error("Onboarding loadUsers failed:", error);
        }
    }

    get footerConfig() {
        if (this.state.template === 'user') {
            return { showBack: true, showReadyHeader: false, continueLabel: 'Continue' };
        }
        if (this.state.template === 'industry') {
            return { showBack: true, showReadyHeader: false, continueLabel: 'Continue' };
        }
        if (this.state.template === 'main_content') {
            return {
                showBack: true,
                showReadyHeader: true,
                continueLabel: this.state.apps_to_install.length > 0 ? 'Continue' : 'Skip',
            };
        }
        return { showBack: false, showReadyHeader: false, continueLabel: 'Continue' };
    }

    onFooterBack() {
        if (this.state.template === 'user') {
            this.back_second();
        } else if (this.state.template === 'industry') {
            this.setTemplate('user');
        } else if (this.state.template === 'main_content') {
            this.back_first();
        }
    }

    onFooterContinue() {
        if (this.state.template === 'company') {
            this.redirectUser();
        } else if (this.state.template === 'user') {
            this.setTemplate('industry');
        } else if (this.state.template === 'industry') {
            this.saveIndustryAndContinue();
        } else if (this.state.template === 'main_content') {
            this.getStarted();
        }
    }

    async saveIndustryAndContinue() {
        try {
            if (this.state.id) {
                await this.orm.call("res.users", "update_company", [], {
                    id: this.state.id,
                    industry_id: this.state.industry || false,
                });
            }
        } catch (error) {
            console.error("Onboarding saveIndustryAndContinue failed:", error);
        }
        this.setTemplate("main_content");
    }

    back_first() {
        this.setTemplate("industry");
    }

    Loading() {
        this.state.loading = !this.state.loading;
    }

    toggleSelectedPanel() {
        if (this.state.apps_to_install.length === 0) {
            return;
        }
        this.state.selectedPanelOpen = !this.state.selectedPanelOpen;
    }

    delete_apps_from_list(app) {
        this.state.app_details = this.state.app_details.filter((detail) => detail.id !== app.id);
        this.state.apps_to_install = this.state.apps_to_install.filter((value) => value !== app.id);
        this.state.industry_apps = (this.state.industry_apps || []).filter((item) => item.id !== app.id);
        sessionStorage.setItem(storageKey('apps_to_install'), JSON.stringify(this.state.apps_to_install));
        sessionStorage.setItem(storageKey('app_details'), JSON.stringify(this.state.app_details));
        sessionStorage.setItem(storageKey('industry_apps'), JSON.stringify(this.state.industry_apps));
    }

    clearSelectedApps() {
        this.state.app_details = [];
        this.state.apps_to_install = [];
        sessionStorage.setItem(storageKey('apps_to_install'), JSON.stringify(this.state.apps_to_install));
        sessionStorage.setItem(storageKey('app_details'), JSON.stringify(this.state.app_details));
    }

    back_second() {
        this.setTemplate("company")
    }

    async load_data() {
        try {
            // The apps catalogue and the company data do not depend on each
            // other: ask for both at once instead of one after the other.
            const [category, user_data] = await Promise.all([
                this.ormService.call("ir.module.module", "custom_data", []),
                this.ormService.call("res.users", "custom_user_data", [user.userId]),
            ]);
            this.category = category[0]
            this.category_with_all_apps = category[1]
            this.category_all_apps_pool = category[2]
            this.state.category = this.category
            this.state.name = user_data.company_data[0].name
            this.state.id = user_data.company_data[0].id
            this.state.street = user_data.company_data[0].street
            this.state.street2 = user_data.company_data[0].street2
            this.state.country_state = user_data.company_data[0].state_id ? user_data.company_data[0].state_id[0] : false
            this.state.city = user_data.company_data[0].city
            this.state.pin = user_data.company_data[0].zip
            this.state.vat = user_data.company_data[0].vat
            this.state.company_registry = user_data.company_data[0].company_registry
            this.state.countries = user_data.countries
            this.state.country = user_data.company_data[0].country_id ? user_data.company_data[0].country_id[0] : false
            this.state.industries = user_data.industries
            this.state.industryVerticals = user_data.industry_verticals || []
            this.state.industry = user_data.company_data[0].industry_id ? user_data.company_data[0].industry_id[0] : false
            if (this.state.selected_industry_vertical) {
                const vert = (this.state.industryVerticals).find(v => v.id === Number(this.state.selected_industry_vertical));
                if (vert) {
                    if (!this.state.industry_apps || this.state.industry_apps.length === 0) {
                        this.autoSelectVerticalApps(vert);
                    }
                }
            } else if (this.state.industry) {
                const ind = (this.state.industries || []).find(i => i.id === this.state.industry);
                const vert = ind && (this.state.industryVerticals).find(v => v.base_industry === ind.name);
                if (vert) {
                    this.state.selected_industry_vertical = vert.id;
                    if (!this.state.industry_apps || this.state.industry_apps.length === 0) {
                        this.autoSelectVerticalApps(vert);
                    }
                }
            } else if (this.state.industry_apps && this.state.industry_apps.length > 0) {
                this.clearIndustryApps();
            }
            this.state.phone = user_data.company_data[0].phone
            this.state.mobile = user_data.company_data[0].mobile
            this.state.email = user_data.company_data[0].email
            this.state.website = user_data.company_data[0].website
            this.state.color = user_data.company_data[0].color
            // The users and languages are only needed by the "Users" step: they
            // are fetched when that step opens (see loadUsers).
            this.state.user_data = { ...user_data, users: [], res_lang: [] };
            this.state.states = user_data.country_state_data;
            if (this.state.template === 'user') {
                this.loadUsers();
            }
            if (user_data.first_time) {
                document.querySelector(".o_main_navbar")?.style.setProperty("display", "flex");
                document.querySelector(".cy_menu_sidebar")?.style.setProperty("display", "flex");
                document.querySelector(".o_action_manager")?.style.removeProperty("padding-left");
                await this.action.doAction({
                    type: 'ir.actions.act_window',
                    name: _t('User'),
                    res_model: 'res.users',
                    views: [
                        [false, 'form']
                    ],
                    view_mode: 'form',
                    res_id: user.userId,
                    target: 'current',
                })
            }
        } catch (error) {
            console.error("Onboarding load_data failed:", error);
        }
    }

    async applyCategoryFilter(domain) {
        const baseCategories = this.state.all_modules ? this.category_with_all_apps : this.category;
        if (!domain || domain.length === 0) {
            this.matchingAppIds = null;
            this.state.category = baseCategories;
            return;
        }
        const matchingRecords = await this.orm.searchRead("ir.module.module", domain, ["id"]);
        this.matchingAppIds = new Set(matchingRecords.map((record) => record.id));
        this.state.category = baseCategories
            .map((categ) => ({
                ...categ,
                child_apps: categ.child_apps.filter((app) => this.matchingAppIds.has(app.id)),
            }))
            .filter((categ) => categ.child_apps.length > 0);
    }

    onAppSearchDomainChange(domain) {
        this.lastSearchDomain = domain;
        this.applyCategoryFilter(domain);
    }

    setAppsFilter(showAll) {
        this.state.all_modules = showAll;
        this.applyCategoryFilter(this.lastSearchDomain);
    }

    get countryChoices() {
        return (this.state.countries || []).map((country) => ({
            value: country.id,
            label: country.name,
        }));
    }

    get stateChoices() {
        return (this.state.states || []).map((countryState) => ({
            value: countryState.id,
            label: countryState.display_name,
        }));
    }

    get selectedIndustryName() {
        if (this.state.selected_industry_vertical) {
            const vertical = (this.state.industryVerticals || []).find((v) => v.id === Number(this.state.selected_industry_vertical));
            if (vertical) {
                return vertical.name;
            }
        }
        const industry = (this.state.industries || []).find((i) => i.id === this.state.industry);
        return industry ? industry.name : '';
    }

    get displayCategories() {
        const categories = this.state.category || [];
        if ((!this.state.industry && !this.state.selected_industry_vertical) || this.state.industry_apps.length === 0) {
            return categories;
        }
        const industryIds = new Set(this.state.industry_apps.map((app) => app.id));
        const filteredIndustryApps = this.matchingAppIds
            ? this.state.industry_apps.filter((app) => this.matchingAppIds.has(app.id))
            : this.state.industry_apps;

        const rest = categories
            .map((categ) => ({
                ...categ,
                child_apps: categ.child_apps.filter((app) => !industryIds.has(app.id)),
            }))
            .filter((categ) => categ.child_apps.length > 0);

        if (filteredIndustryApps.length > 0) {
            const industryCategory = {
                id: `industry-${this.state.selected_industry_vertical || this.state.industry}`,
                name: this.selectedIndustryName,
                child_apps: filteredIndustryApps,
            };
            return [industryCategory, ...rest];
        }
        return rest;
    }

    get industryVerticals() {
        return this.state.industryVerticals || [];
    }

    get industryChoices() {
        return (this.state.industries || []).map((industry) => ({
            value: industry.id,
            label: industry.name,
        }));
    }

    clearAllApps() {
        this.state.apps_to_install = [];
        this.state.app_details = [];
        this.state.industry_apps = [];
        sessionStorage.removeItem(storageKey('apps_to_install'));
        sessionStorage.removeItem(storageKey('app_details'));
        sessionStorage.removeItem(storageKey('industry_apps'));
    }

    clearIndustryApps() {
        this.clearAllApps();
    }

    onIndustrySelect(verticalId) {
        verticalId = Number(verticalId);
        this.clearAllApps();
        if (this.state.selected_industry_vertical === verticalId) {
            this.state.selected_industry_vertical = false;
            this.state.industry = false;
            sessionStorage.removeItem(storageKey('selected_industry_vertical'));
        } else {
            this.state.selected_industry_vertical = verticalId;
            sessionStorage.setItem(storageKey('selected_industry_vertical'), verticalId);
            const vertical = (this.state.industryVerticals || []).find((v) => v.id === verticalId);
            if (vertical) {
                const dbInd = (this.state.industries || []).find((i) => i.name === vertical.base_industry);
                this.state.industry = dbInd ? dbInd.id : false;
                this.autoSelectVerticalApps(vertical);
            }
        }
    }

    autoSelectVerticalApps(vertical) {
        if (!vertical || !vertical.apps) {
            return;
        }
        const allApps = (this.category_all_apps_pool || this.category_with_all_apps || []).flatMap((categ) => categ.child_apps);
        const appsToInstall = this.state.apps_to_install.slice();
        const appDetails = this.state.app_details.slice();
        const industryApps = [];
        const industryIds = new Set();

        for (const name of vertical.apps) {
            const app = allApps.find((a) => a.name === name);
            if (!app) {
                continue;
            }
            if (!appsToInstall.includes(app.id)) {
                appsToInstall.push(app.id);
                appDetails.push(app);
            }
            if (!industryIds.has(app.id)) {
                industryApps.push(app);
                industryIds.add(app.id);
            }
        }
        this.state.apps_to_install = appsToInstall;
        this.state.app_details = appDetails;
        this.state.industry_apps = industryApps;
        sessionStorage.setItem(storageKey('apps_to_install'), JSON.stringify(appsToInstall));
        sessionStorage.setItem(storageKey('app_details'), JSON.stringify(appDetails));
        sessionStorage.setItem(storageKey('industry_apps'), JSON.stringify(industryApps));
    }

    autoSelectIndustryApps(industryId) {
        const industry = (this.state.industries || []).find((i) => i.id === industryId);
        const vertical = industry && (this.state.industryVerticals || []).find((v) => v.base_industry === industry.name);
        this.clearAllApps();
        if (vertical) {
            this.autoSelectVerticalApps(vertical);
        }
    }

    async onCountrySelect(countryId) {
        if (!countryId) {
            this.state.states = [];
            this.state.country = false;
            this.state.country_state = false;
            return;
        }
        this.state.states = await this.orm.searchRead("res.country.state", [
            ['country_id', '=', countryId]
        ], ["display_name"]);
        this.state.country = countryId;
    }

    async onStateSelect(stateId) {
        this.state.country_state = stateId || false;
    }

    get colors() {
        return COLORPICKER
    }

    get colorListColors() {
        return [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    }

    onColorSelected(colorId) {
        this.state.color = colorId;
    }

    colorClick(selectedColor, selectedNum) {
        const colorItemEls = this.rootRef().querySelectorAll(".cy_onboarding_color");
        this.state.color = selectedNum
        const isSelected = Array.from(colorItemEls).some((colorItemEl) =>
            colorItemEl.classList.contains("cy_onboarding_color_selected")
        );
        colorItemEls.forEach((colorItemEl) => {
            if (isSelected) {
                colorItemEl.classList.remove("cy_onboarding_color_selected", "cy_onboarding_color_excluded");
            } else {
                const label = colorItemEl.querySelector(".cy_onboarding_color_label");
                if (label.classList.contains(selectedColor)) {
                    colorItemEl.classList.add("cy_onboarding_color_selected");
                } else {
                    colorItemEl.classList.remove("cy_onboarding_color_selected");
                    colorItemEl.classList.add("cy_onboarding_color_excluded");
                }
            }
        });
    }

    async redirectUser() {
        await this.orm.call("res.users", "update_company", [], {
            id: this.state.id,
            name: this.state.name,
            street: this.state.street,
            street2: this.state.street2,
            state_id: this.state.country_state,
            city: this.state.city,
            zip: this.state.pin,
            vat: this.state.vat,
            company_registry: this.state.company_registry,
            country_id: this.state.country,
            industry_id: this.state.industry,
            phone: this.state.phone,
            mobile: this.state.mobile,
            email: this.state.email,
            website: this.state.website,
            color: this.state.color,
            logo: this.state.image
        })
        this.setTemplate("user")
    }

    triggerImageInput() {
        document.getElementById('imageInput').click();
    }

    async handleImageUpload(event) {
        const fileInput = event.target;
        const file = await fileInput.files[0];

        if (file && !['image/jpeg', 'image/png', 'image/gif', 'image/webp'].includes(file.type)) {
            this.notification.add(_t("Unsupported image format. Please upload a JPEG, PNG, GIF or WEBP image."), { type: "danger" });
            fileInput.value = '';
            return;
        }

        if (file) {
            const reader = new FileReader();
            reader.onload = (e) => {
                var base64Data = e.target.result.split(',')[1];
                this.state.image = base64Data;
                this.state.imageMimeType = file.type;
            };
            reader.readAsDataURL(file);
        }

        const profile_card = this.rootRef().querySelector('.cy_onboarding_demo_card_hero_profile');
        if (profile_card) {
            profile_card.style.border = '2px solid transparent';
        }
    }

    clearImage() {
        this.state.image = null;
        this.state.imageMimeType = null;
        const previewImage = document.getElementById('previewImage');
        if (previewImage) {
            previewImage.src = '';
        }

        const profile_card = this.rootRef().querySelector('.cy_onboarding_demo_card_hero_profile');
        if (profile_card) {
            profile_card.style.border = 'none';
        }
    }

    skip_second() {
        this.setTemplate("user");
    }
    getLanguageName(languageCode) {
        const language = this.state.user_data.res_lang.find(lang => lang.code === languageCode);
        if (language) {
            return language.name;
        } else {
            return 'Unknown Language';
        }
    }

    async _getResUsersFormView() {
        const lookups = [
            [["name", "=", "res.users.form"]],
            [["name", "=", "res.users.view.form"]],
            [["model", "=", "res.users"], ["type", "=", "form"]],
        ];
        for (const domain of lookups) {
            const views = await this.env.services.orm.searchRead(
                "ir.ui.view",
                domain,
                ["name", "model", "type"],
            );
            if (views.length) {
                return views[0];
            }
        }
        return null;
    }

    async redirectToUserDetails(userId) {
        const views = await this._getResUsersFormView();
        this.action.doAction({
            type: 'ir.actions.act_window',
            name: _t('User'),
            res_model: 'res.users',
            views: [[views[0].id, "form"]],
            view_mode: 'form',
            res_id: userId,
            target: 'new',
        },
            {
                onClose: async () => {
                    await this.loadUsers();
                }
            });
    }

    async welcomeMessage() {
        this.rootRef().querySelector('#welcomeMessage').style.display = 'block';
    }

    async getStarted() {
        if (this.state.loading) {
            // An install is already running; ignore repeated clicks.
            return;
        }
        for (const li of document.querySelectorAll('li')) {
            if (li.textContent.includes("Action First Time")) {
                li.style.display = "none";
            }
        }
        this.getStartedClicked = true
        this.state.loading = true;
        try {
            await this.ormService.call("ir.module.module", "app_install", [this.state.apps_to_install]);
        } catch (error) {
            // Whatever went wrong (a module failing to install, a dropped
            // connection, ...) give the app selection screen back so the user
            // can adjust the selection and retry, instead of spinning forever.
            this.state.loading = false;
            this.getStartedClicked = false;
            // Re-throw so the error service still reports it to the user.
            throw error;
        }
        this.state.loading = false;
        await this.welcomeMessage();
        await new Promise(resolve => setTimeout(resolve, 3000));
        await this.orm.call('res.users', 'clean_up_menus', [user.userId]);
        document.querySelector(".cy_menu_sidebar")?.style.setProperty("display", "flex");
        document.querySelector(".o_action_manager")?.style.removeProperty("padding-left");
        sessionStorage.removeItem(storageKey('template'));
        sessionStorage.removeItem(storageKey('apps'));
        sessionStorage.removeItem(storageKey('apps_to_install'));
        sessionStorage.removeItem(storageKey('app_details'));
        sessionStorage.removeItem(storageKey('industry_apps'));
        sessionStorage.removeItem(storageKey('selected_industry_vertical'));
        localStorage.setItem(storageKey("Reload"), true)
        const homeUrl = new URL("/cyllo", window.location.origin);
        const debugMode = new URLSearchParams(window.location.search).get("debug");
        if (debugMode) {
            homeUrl.searchParams.set("debug", debugMode);
        }
        window.location.href = homeUrl.toString();
    }

    async openAddUserPopup() {
        const views = await this._getResUsersFormView();
        this.action.doAction({
            type: 'ir.actions.act_window',
            name: _t('Add a User'),
            res_model: 'res.users',
            views: [[views[0].id, "form"]],
            view_mode: 'form',
            target: 'new',
        }, {
            onClose: async () => {
                await this.loadUsers();
            }
        });
    }

    select_app(app_data) {
        if (app_data) {
            const app_id = app_data.id;
            const appsToInstall = this.state.apps_to_install.slice();
            const appDetails = this.state.app_details.slice();
            if (!appsToInstall.includes(app_id)) {
                appsToInstall.push(app_id);
                appDetails.push(app_data);
            } else {
                const indexToRemove = appsToInstall.indexOf(app_id);
                appsToInstall.splice(indexToRemove, 1);
                appDetails.splice(indexToRemove, 1);
            }
            sessionStorage.setItem(storageKey('apps_to_install'), JSON.stringify(appsToInstall));
            sessionStorage.setItem(storageKey('app_details'), JSON.stringify(appDetails));
            this.state.apps_to_install = appsToInstall;
            this.state.app_details = appDetails;
        }
    }
}
registry.category("actions").add("onboarding", Onboarding);
