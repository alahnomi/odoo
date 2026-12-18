/** @odoo-module **/

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { SystrayMenu } from "@cyllo_web/webclient/systray/systray_menu";

import { Component, onWillStart, proxy, useProps } from "@odoo/owl";

/**
 * Odoo 19 / cyllo_web rewrite.
 *
 * This used to `patch()` a `Systray` component exported by
 * `@cyllo_web/js/systray/cyllo_systray/systray` and graft the button into that
 * component's template with `t-inherit="Systray"`. cyllo_web no longer ships
 * that module -- the tray was rebuilt as `SystrayMenu`
 * (cyllo_web/static/src/webclient/systray/systray_menu.js), which renders
 * whatever is in the standard "systray" registry. The old import resolved to
 * nothing, so this whole file threw on load and the Studio button never
 * appeared.
 *
 * So register a real systray item instead. SystrayMenu splits the registry in
 * two: "flex" items live inside the draggable `.tray_pill` (and in its overflow
 * manager), "fixed" items render bare, after the pill. Studio belongs with the
 * fixed ones -- it is not a reorderable tray widget -- which also keeps it out
 * of the overflow dropdown.
 */
export const STUDIO_SYSTRAY_KEY = "cyllo_studio.StudioMenu";

export class StudioSystrayItem extends Component {
    static template = "cyllo_studio.StudioSystrayItem";
    props = useProps();

    setup() {
        this.state = proxy({ hasAccess: false });
        onWillStart(async () => {
            const [isUser, isAdmin] = await Promise.all([
                user.hasGroup("cyllo_studio.group_cyllo_studio_user"),
                user.hasGroup("cyllo_studio.group_cyllo_studio_admin"),
            ]);
            this.state.hasAccess = !!(isUser || isAdmin);
        });
    }

    _restrict(message) {
        this.env.services.notification.add(message, {
            type: "danger",
            title: _t("Restricted"),
        });
    }

    _onClick() {
        sessionStorage.setItem("UndoRedo", JSON.stringify([]));
        sessionStorage.setItem("ReDO", JSON.stringify([]));
        // 17 kept the action state in the URL hash (/web#model=..&view_type=..).
        // 19 puts it in the PATH (/odoo/action-xx/..), so location.hash is empty and
        // both of these were always null -- every guard below silently passed, and
        // Studio could be opened from Settings and the other restricted views.
        // The action service is the supported way to ask what is on screen.
        const controller = this.env.services.action.currentController;
        const model = controller?.props?.resModel || null;
        const viewType = controller?.view?.type || controller?.props?.viewType || null;
        if (model === "res.config.settings") {
            return this._restrict(_t("Studio mode cannot be activated from Settings!"));
        }
        if (["workflowCard", "reconcile"].includes(viewType)) {
            return this._restrict(
                _t("Studio mode cannot be activated in %s view!", viewType)
            );
        }
        if (model === "pos.order" && viewType === "form") {
            return this._restrict(_t("Studio mode cannot be activated from this view!"));
        }
        // Block Studio in specific models
        const restrictedModels = ['ir.module.module', 'res.users', 'res.company', 'login.user.detail', 'shortcut.menu',
            'plan.allocation', 'document.file', 'request.document', 'document.template.request', 'crm.lead', 'dashboard.sheet',
            'dashboard.config', 'allocation.type','work.auto','document.request.template'];
        if (restrictedModels.includes(model)) {
            return this._restrict(_t("Studio mode cannot be activated from this view!"));
        }
        const currentUrl = new URL(window.location.href);
        const urlParams = currentUrl.searchParams;
        urlParams.delete("studio");
        urlParams.set("studio", "1");
        window.location.href = currentUrl.toString();
    }
}

// Core puts web.user_menu at sequence 0 and SwitchCompanyMenu at sequence 1.
// SystrayMenu reverses the registry (so it walks sequences descending), hence a
// sequence above 1 lands Studio immediately BEFORE the company switcher.
registry
    .category("systray")
    .add(STUDIO_SYSTRAY_KEY, { Component: StudioSystrayItem }, { sequence: 2 });

patch(SystrayMenu.prototype, {
    _isFixed(item) {
        return item.key === STUDIO_SYSTRAY_KEY || super._isFixed(item);
    },
});
