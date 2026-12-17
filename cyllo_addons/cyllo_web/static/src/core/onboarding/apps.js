/** @odoo-module **/

import { Component, useProps } from "@odoo/owl";

export class Apps extends Component {
    static template = "cyllo_web.apps";
    props = useProps();

    select_app(app_id) {
        this.env.bus.trigger("update_selected_apps", {
            app_id: app_id
        });
    }
}
