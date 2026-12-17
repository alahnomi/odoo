/** @odoo-module **/

import { usePlugin } from "@odoo/owl";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";
import { patch } from "@web/core/utils/patch";
import { LoadingIndicator } from "@web/webclient/loading_indicator/loading_indicator";

patch(LoadingIndicator.prototype, {
    setup() {
        super.setup(...arguments);
        this.debugMode = usePlugin(DebugModePlugin);
    },
});
