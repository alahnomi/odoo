/** @odoo-module **/
import { ActionContainer } from '@web/webclient/actions/action_container';
import { patch } from '@web/core/utils/patch';
import { useBus, useService } from "@web/core/utils/hooks";
import { onMounted, onPatched, onWillUpdateProps, proxy, xml } from "@odoo/owl";

patch(ActionContainer.prototype,{
    setup(){
        super.setup()
        this.action = useService("action");
        this.state = proxy({
            showMenuSidebar: true,
            isPromptDialog: false,
        });
        const flagPromptDialog = () => {
            if(this.info.componentProps?.action?.tag == 'PromptDialog'){
                this.props.updateState("isAI", true);
            }
        };
        onMounted(flagPromptDialog);
        onPatched(flagPromptDialog);
    }
})
ActionContainer.template = "cyllo_studio_ai.ActionContainer"

