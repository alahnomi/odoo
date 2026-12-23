/** @odoo-module **/

import { Component, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { LottieAnimation } from "@cyllo_workflow_automation/js/components/popups/lottie/lottie"

export class SaveLoading extends Component {
    props = useProps();
    setup() {
        this.state = proxy({
            isAnimating : true
        })
        super.setup()
    }
    static template= "SaveLoading"
}
