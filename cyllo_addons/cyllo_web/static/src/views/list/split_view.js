/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { registerTemplateExtension } from "@web/core/templates";
import { getDefaultConfig, View } from "@web/views/view";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";
import {
    Component,
    onWillDestroy,
    onWillStart,
    proxy,
    t,
    useProps,
    useSubEnv,
    xml,
} from "@odoo/owl";


const flagCache = new Map();

function fetchSplitFlag(orm, resModel) {
    if (!flagCache.has(resModel)) {
        flagCache.set(
            resModel,
            orm.silent
                .call("ir.model", "get_list_split_view", [resModel])
                .catch(() => false)
        );
    }
    return flagCache.get(resModel);
}

const splitState = { rev: 0, byModel: {} };
const splitStore = proxy(splitState);

class SplitFormHost extends Component {
    props = useProps({ viewProps: t.any() });
    static components = { View };
    static template = xml`<View t-props="this.props.viewProps"/>`;
    setup() {
        const fresh = getDefaultConfig();
        useSubEnv({
            config: {
                ...fresh,
                ...this.env.config,
                breadcrumbs: fresh.breadcrumbs,
                getDisplayName: fresh.getDisplayName,
                setDisplayName: fresh.setDisplayName,
                viewSwitcherEntries: [],
                isSplitPane: true,
            },
        });
    }
}

const LIST_CLONE_TEMPLATES = [
    "purchase.ListView",
    "project.ProjectListView",
    "project.ProjectTaskListView",
    "project.ProjectUpdateListView",
    "hr_expense.ListView",
    "hr_holidays.HolidaysListView",
    "website_slides.SlideChannelPartnerListView",
    "stock.StockOrderpoint.listView",
];
const splitPaneOperation = (cloneName) =>
    `<t t-inherit="${cloneName}" t-inherit-mode="extension">` +
    `<xpath expr="//t[@t-component='this.props.Renderer']/parent::Layout" position="inside">` +
    `<t t-call="cyllo_web.SplitPane"/>` +
    `</xpath>` +
    `</t>`;

let clonePaneExtensionsDone = false;
function registerClonePaneExtensions() {
    if (clonePaneExtensionsDone) {
        return;
    }
    clonePaneExtensionsDone = true;
    for (const cloneName of LIST_CLONE_TEMPLATES) {
        registerTemplateExtension(
            cloneName,
            "/cyllo_web/static/src/views/list/split_view.xml",
            splitPaneOperation(cloneName)
        );
    }
}
registerClonePaneExtensions();

patch(ListController.prototype, {
    setup() {
        super.setup();
        this.notification = useService("notification");
        this.split = proxy({ active: false, resId: false });
        onWillStart(async () => {
            if (!this.env.inDialog) {
                this.env.config.splitToggleModel = this.props.resModel;
                const active = await fetchSplitFlag(this.orm, this.props.resModel);
                this.split.active = active;
                splitStore.byModel[this.props.resModel] = {
                    enabled: true,
                    active,
                    resId: false,
                    toggle: () => this.toggleSplit(),
                };
                splitStore.rev++;
            }
        });
        onWillDestroy(() => {
            const entry = splitStore.byModel[this.props.resModel];
            if (entry && entry.toggle) {
                entry.enabled = false;
                entry.resId = false;
                entry.toggle = null;
                splitStore.rev++;
            }
        });
    },

    get splitViewProps() {
        return {
            type: "form",
            resModel: this.props.resModel,
            resId: this.split.resId,
            context: this.props.context,
            views: this.env.config.views,
            loadActionMenus: true,
            display: { controlPanel: {}, searchPanel: false, mode: "edit" },
            preventCreate: true,
            searchMenuTypes: [],
            onSave: () => this.model.load(),
        };
    },

    async toggleSplit() {
        const active = !this.split.active;
        const resModel = this.props.resModel;
        flagCache.set(resModel, Promise.resolve(active));
        const entry = splitStore.byModel[resModel];
        try {
            await this.orm.call("ir.model", "set_list_split_view", [resModel, active]);
            this.split.active = active;
            if (!active) {
                this.split.resId = false;
                if (entry) {
                    entry.resId = false;
                }
            }
            if (entry) {
                entry.active = active;
            }
            splitStore.rev++;
        } catch {
            flagCache.set(resModel, Promise.resolve(!active));
            if (entry) {
                entry.active = !active;
            }
            splitStore.rev++;
            this.notification.add(
                _t("Failed to save the split view preference for this model."),
                { title: _t("Split view"), type: "warning" }
            );
        }
    },

    closeSplit() {
        this.split.resId = false;
        const entry = splitStore.byModel[this.props.resModel];
        if (entry) {
            entry.resId = false;
        }
    },

    async openRecord(record, { force, newWindow } = {}) {
        if (this.split.active && !force && !newWindow) {
            if (await record.isDirty()) {
                await record.save();
            }
            this.split.resId = record.resId;
            const entry = splitStore.byModel[this.props.resModel];
            if (entry) {
                entry.resId = record.resId;
            }
            return;
        }
        await super.openRecord(record, { force, newWindow });
    },

    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems();
        if (this.split.active) {
            delete items.delete;
        }
        return items;
    },

    get className() {
        const cls = super.className;
        return this.split.active && this.split.resId ? `${cls} o_list_split_on` : cls;
    },
});

ListController.prototype.splitHostComponent = SplitFormHost;

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.splitRowStore = proxy(splitState);
    },

    getRowClass(record) {
        const classNames = super.getRowClass(record);
        const ownList = !this.env.inDialog && !this.env.config?.isSplitPane;
        const activeResId = ownList
            ? this.splitRowStore.byModel[this.props.list.resModel]?.resId
            : false;
        return activeResId && record.resId === activeResId
            ? `${classNames} o_split_view_active`
            : classNames;
    },
});

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.splitToggleStore = proxy(splitState);
    },

    get splitToggleVisible() {
        this.splitToggleStore.rev;
        if (this.uiService.isSmall) {
            return false;
        }
        if (this.env.config?.viewType !== "list") {
            return false;
        }
        const resModel = this.env.config?.splitToggleModel;
        const entry = resModel && this.splitToggleStore.byModel[resModel];
        return !!(entry && entry.enabled && entry.toggle);
    },

    get splitToggleActive() {
        this.splitToggleStore.rev;
        const resModel = this.env.config?.splitToggleModel;
        return !!this.splitToggleStore.byModel[resModel]?.active;
    },

    toggleSplitFromControlPanel() {
        const resModel = this.env.config?.splitToggleModel;
        splitStore.byModel[resModel]?.toggle?.();
    },
});

const stockMailLayout = FormRenderer.prototype.mailLayout;
patch(FormRenderer.prototype, {
    mailLayout(hasAttachmentContainer) {
        if (this.env.config?.isSplitPane) {
            return "BOTTOM_CHATTER";
        }
        return stockMailLayout.call(this, hasAttachmentContainer);
    },
});

patch(FormController.prototype, {
    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems();
        if (this.env.config.isSplitPane) {
            delete items.delete;
        }
        return items;
    },

    get className() {
        const classes = super.className;
        if (this.env.config?.isSplitPane) {
            delete classes["o_xxl_form_view h-100"];
        }
        return classes;
    },
});
