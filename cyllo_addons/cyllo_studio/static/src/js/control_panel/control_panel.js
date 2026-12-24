/** @odoo-module **/
/**
 * Cyllo Studio Control Panel Patch
 *
 * Extends Odoo's ControlPanel component to add custom Studio features:
 * 1. Maintains Kanban scale in sessionStorage and triggers scale changes via the event bus.
 * 2. Detects when editing `ir.model.access` or `ir.rule` and triggers a `studio_editable_list` event.
 * 3. Emits the active views and current view type when ControlPanel is mounted.
 * 4. Handles cleanup on unmounting by resetting `studio_editable_list`.
 * 5. Adds a custom Kanban preview event handler.
 * 6. Extends default ControlPanel components to include Pager.
 *
 * Props:
 * - type: Optional string to identify the panel type.
 * - isSearchView: Optional boolean to indicate if it’s in search view mode.
 */
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { patch } from '@web/core/utils/patch';
import { useService } from "@web/core/utils/hooks";
import { onMounted, onWillUnmount, proxy, useEffect } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useOwnedDialogs } from "@web/core/utils/hooks";
import { ReportCreationDialog } from "./report_creation_dialog";
import { isStudioMode } from "@cyllo_studio/js/root/studio_utils";


/**
 * The control panel buttons Studio knows by name.
 *
 * `archAttribute` is set when hiding the button is a real, saveable view
 * change; everything else comes from code in the module named by `origin` and
 * is therefore read-only in the Properties panel.
 */
const STUDIO_CONTROL_PANEL_BUTTONS = [
    {
        key: "new",
        selector: ".o_list_button_add, .o_form_button_create, .cy-cp-new-record",
        label: _t("New"),
        origin: "web",
        archAttribute: "create",
    },
    {
        key: "upload_rfq",
        selector: ".o_cy_upload_rfq_button",
        label: _t("Upload RFQ"),
        origin: "cyllo_sales",
    },
    {
        key: "shortcut",
        selector: ".o_cy_shortcut_button",
        label: _t("Add to Shortcuts"),
        origin: "cyllo_web",
    },
    {
        key: "split_view",
        selector: ".o_list_split_toggle",
        label: _t("Split View"),
        origin: "cyllo_web",
    },
];

patch(ControlPanel.prototype, {
    setup() {
        super.setup()
        this.action = useService("action");
        this.state = proxy({
            ...this.state,
            scale: sessionStorage.getItem('kanbanScale') || '100%',
        })
        this.addDialog = useOwnedDialogs();

        onMounted(() => {
            if (this.env?.searchModel?.resModel === 'ir.access' || this.env?.searchModel?.resModel === 'ir.rule') {
                this.env.bus.trigger('studio_editable_list', true);
            }
            if (this.env?.config.views) {
                this.env.bus.trigger("ACTIVE-VIEWS", {
                    views: this.env.config.views,
                    viewType: this.env.config.viewType
                });
            }
        })

        onWillUnmount(() => {
            if (this.env?.searchModel?.resModel === 'ir.access' || this.env?.searchModel?.resModel === 'ir.rule') {
                this.env.bus.trigger('studio_editable_list', false);
            }
        })

        useEffect(() => {
            sessionStorage.setItem('kanbanScale', this.state.scale)
            this.env.bus.trigger("KanbanScale", { scale: this.state.scale })
        }, () => [this.state.scale])
    },
    /**
     * Trigger Kanban preview event.
     */
    handleKanbanPreview() {
        this.env.bus.trigger("KanbanPreview")
    },
    /**
     * Open the Report Creation Dialog.
     */
    handleCreateNewReport() {
        this.addDialog(ReportCreationDialog, {});
    },
    /**
     * Open the Email Template Editor client action.
     */
    handleCreateNewEmailTemplate() {
        this.action.doAction({
            type: 'ir.actions.client',
            tag: 'edit_email_template',
            params: {
                template_id: false,
                res_model_id: this.env.searchModel?.globalContext?.default_model_id || false,
            }
        });
    },
    /**
     * Select a control panel button instead of running it.
     *
     * Runs in the capture phase on `.o_control_panel_breadcrumbs`, which is the
     * common ancestor of the button row, the breadcrumb and the gear menu, so a
     * single handler can stop New / Upload RFQ / Add to Shortcuts / Split View
     * from firing and open the matching Studio Properties panel instead.
     *
     * @param {PointerEvent} ev
     */
    onStudioControlPanelClick(ev) {
        if (!isStudioMode()) {
            return;
        }
        const target = ev.target;
        // Studio's own affordance keeps its click.
        if (target.closest(".cy-cp-add-button")) {
            return;
        }
        const cog = target.closest(".o_cp_action_menus");
        const button = target.closest(
            ".o_control_panel_main_buttons button, .o_control_panel_main_buttons a"
        );
        if (!cog && !button) {
            // Breadcrumb links and the status indicator keep working.
            return;
        }
        ev.stopPropagation();
        ev.preventDefault();

        const root = target.closest(".o_control_panel");
        root?.querySelectorAll(".cy-cp-selected").forEach((el) =>
            el.classList.remove("cy-cp-selected")
        );
        (cog || button).classList.add("cy-cp-selected");

        if (cog) {
            this.env.bus.trigger("COG_MENU_DETAILS", {
                model: this.env.searchModel?.resModel,
                viewType: this.env.config?.viewType,
            });
            return;
        }
        this.env.bus.trigger("CP_BUTTON_DETAILS", this.studioButtonInfo(button));
    },

    /**
     * Describe a control panel button for the Properties panel.
     *
     * Only "New" is backed by the view arch (the root `create` attribute); the
     * others are rendered by code in their own module, so the panel shows them
     * read-only with a note saying where they come from.
     *
     * @param {HTMLElement} button
     * @returns {Object}
     */
    studioButtonInfo(button) {
        const known = STUDIO_CONTROL_PANEL_BUTTONS.find((def) =>
            button.matches(def.selector)
        );
        const icon = button.querySelector("i");
        return {
            key: known ? known.key : "other",
            label: (button.textContent || "").trim() || (known && known.label) || "",
            icon: icon ? icon.className : "",
            origin: known ? known.origin : _t("another module"),
            archAttribute: (known && known.archAttribute) || false,
            model: this.env.searchModel?.resModel || "",
            viewType: this.env.config?.viewType || "",
        };
    },

    /**
     * Whether the Studio search-view editor is open (passed by studio.CylloLayout).
     *
     * Core's ControlPanel declares its props with useProps({display}); Owl 3
     * only exposes declared keys on `this.props`, so the extra `isSearchView`
     * prop is read from the raw node props instead.
     */
    get studioIsSearchView() {
        return !!this.__owl__.props?.isSearchView;
    },

    /**
     * Whether the "Add button" chip belongs in this control panel (not on forms:
     * the form header has its own "+").
     */
    get studioCanAddButton() {
        return (
            isStudioMode() &&
            !this.studioIsSearchView &&
            ["list", "kanban"].includes(this.env.config?.viewType)
        );
    },

    /**
     * Start the regular Studio "new button" flow.
     *
     * Same bus event, same Add panel and same arch write the form header "+"
     * uses (see aside_bar.js createButton / view_button.js), so nothing about
     * adding a button is duplicated here.
     */
    addStudioControlPanelButton() {
        const viewType = this.env.config?.viewType;
        this.env.bus.trigger("BUTTON_DETAILS", {
            type: "ButtonProperties",
            path: viewType === "form" ? "/form/header" : `/${viewType}`,
            position: "inside",
            newButton: true,
            newHeader: viewType === "form",
        });
    },

    get shouldShowPager() {
        const hasValidPagerProps = this.pagerProps &&
            typeof this.pagerProps.offset === 'number' &&
            typeof this.pagerProps.limit === 'number' &&
            typeof this.pagerProps.onUpdate === 'function';

        if (!hasValidPagerProps) {
            return false;
        }

        return !this.studioIsSearchView;
    }
})
// The template is NOT swapped any more: studio.CylloControlPanel was a copy of
// web.ControlPanel and silently dropped every `t-inherit="web.ControlPanel"`
// extension other modules declare (Upload RFQ, Add to Shortcuts, Split View)
// as well as the gear menu. Studio's own changes are now an extension of the
// same template (control_panel.xml). Pager, Dropdown and DropdownItem are
// already part of core's ControlPanel.components.
