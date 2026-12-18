/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, proxy } from "@odoo/owl";

export class CrmLeadDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = proxy({
            isDashboardVisible: true,
        });

        this.crmLeadData = {};

        onWillStart(async () => {
            this.crmLeadData = await this.orm.call(
                "crm.lead",
                "retrieve_crm_dashboard"
            );
        });
    }

    toggleDashboardVisibility() {
        this.state.isDashboardVisible = !this.state.isDashboardVisible;
    }

    async setSearchContext(ev, filterType) {
    // Prevent default link behavior
        let filter_name = ev.currentTarget.getAttribute("filter_name");
        let filters = filter_name.split(',');
        let searchItems = this.env.searchModel.getSearchItems((item) => filters.includes(item.name));
        this.env.searchModel.query = [];
        for (const item of searchItems){
            this.env.searchModel.toggleSearchItem(item.id);
        }
}
}

CrmLeadDashboard.template = 'cyllo_crm.crm_lead_dashboard'
