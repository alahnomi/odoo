/** @odoo-module **/

// Loading the core CRM tour first ensures it is registered when this module
// runs, so we can replace it below.
import "@crm/js/tours/crm";

import { registry } from "@web/core/registry";

const tourRegistry = registry.category("web_tour.tours");

if (tourRegistry.contains("crm_tour")) {
    const crmTour = tourRegistry.get("crm_tour");

    // Cyllo removes the standard desktop apps menu from the navbar, so the
    // stock CRM tour steps that open that menu and click the CRM app can never
    // find their trigger. Start the tour on the CRM pipeline instead and skip
    // those navigation steps.
    tourRegistry.add(
        "crm_tour",
        {
            ...crmTour,
            url: "/odoo/crm",
            steps: () =>
                crmTour.steps().filter((step) => {
                    const trigger = step.trigger || "";
                    return (
                        !trigger.includes(".o_navbar_apps_menu") &&
                        !trigger.includes('data-menu-xmlid="crm.crm_menu_root"')
                    );
                }),
        },
        { force: true }
    );
}
