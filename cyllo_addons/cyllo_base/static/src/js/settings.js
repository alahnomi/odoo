/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SettingsFormCompiler } from "@web/webclient/settings_form_view/settings_form_compiler";

const isEnterpriseEdition = () => Boolean(odoo.info && odoo.info.isEnterprise);

const SETTINGS_APP_ICONS = {
    account: "/cyllo_base/static/src/icons/invoicing.svg",
    calendar: "/cyllo_base/static/src/icons/calendar.svg",
    crm: "/cyllo_base/static/src/icons/crm.svg",
    event: "/cyllo_base/static/src/icons/events.svg",
    fleet: "/cyllo_base/static/src/icons/fleet.svg",
    general_settings: "/cyllo_base/static/src/icons/settings.svg",
    hr: "/cyllo_base/static/src/icons/employee.svg",
    hr_attendance: "/cyllo_base/static/src/icons/attendance.svg",
    hr_expense: "/cyllo_base/static/src/icons/expenses.svg",
    hr_recruitment: "/cyllo_base/static/src/icons/recruitment.svg",
    hr_timesheet: "/cyllo_base/static/src/icons/task_log.svg",
    lunch: "/cyllo_base/static/src/icons/lunch.svg",
    maintenance: "/cyllo_base/static/src/icons/maintenance.svg",
    mass_mailing: "/cyllo_base/static/src/icons/email_marketing.svg",
    mrp: "/cyllo_base/static/src/icons/manufacturing.svg",
    point_of_sale: "/cyllo_base/static/src/icons/pos.svg",
    project: "/cyllo_base/static/src/icons/project.svg",
    purchase: "/cyllo_base/static/src/icons/purchase.svg",
    repair: "/cyllo_base/static/src/icons/repair.svg",
    sale_management: "/cyllo_base/static/src/icons/sales.svg",
    stock: "/cyllo_base/static/src/icons/inventory.svg",
    website: "/cyllo_base/static/src/icons/website.svg",
    website_slides: "/cyllo_base/static/src/icons/eLearning.svg",
};


export function isEnterpriseSetting(el) {
    if (isEnterpriseEdition()) {
        return false;
    }
    if (el.querySelector('field[widget="upgrade_boolean"]')) {
        return true;
    }
    return (
        !el.querySelector("field") &&
        Boolean(el.querySelector('a[href*="third_party_shipper.html"]'))
    );
}

patch(SettingsFormCompiler.prototype, {
    compileApp(el, params) {
        const icon = SETTINGS_APP_ICONS[el.getAttribute("name")];
        if (icon) {
            el.setAttribute("logo", icon);
        }
        return super.compileApp(el, params);
    },

    compileSetting(el, params) {
        if (isEnterpriseSetting(el)) {
            return;
        }
        return super.compileSetting(el, params);
    },

    compileBlock(el, params) {
        const settings = [...el.children].filter(
            (child) => child.tagName.toLowerCase() === "setting"
        );
        if (
            settings.length &&
            el.children.length === settings.length &&
            settings.every(isEnterpriseSetting)
        ) {
            return;
        }
        return super.compileBlock(el, params);
    },
});
