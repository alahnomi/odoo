/** @odoo-module **/
import { Component, onWillStart, onWillUnmount, proxy } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { SystrayMenu } from "@cyllo_web/webclient/systray/systray_menu";

// Mirrors CONFIG_CHANNEL in models/cyllo_ai_config.py: the server broadcasts
// the active config's state on this channel whenever it changes.
const CONFIG_CHANNEL = "cyllo_ai_config";

/**
 * Navbar owl launcher.
 *
 * Lives in cyllo_ai so it only exists while Cyllo AI is installed. The
 * cyllo_web systray template is extended below to mount it on the LEFT of the
 * bordered "tray pill" (company/user menus stay on its right).
 */
export class AiSystray extends Component {
    static template = "cyllo_ai.AiSystray";

    setup() {
        this.busService = useService("bus_service");
        this.state = proxy({ isConfigured: false });
        this.ui = useService("ui");
        this.onConfigChangedBound = (payload) => this.onConfigChanged(payload);
        onWillStart(async () => {
            try {
                await this.busService.addChannel(CONFIG_CHANNEL);
            } catch {
                // No live bus (e.g. worker unavailable): fall back to the
                // initial RPC below, which still decides the icon's state.
            }
            // Show/hide the owl as soon as an administrator saves the config,
            // without requiring a page reload.
            this.busService.subscribe(CONFIG_CHANNEL, this.onConfigChangedBound);
            await this.refreshConfigured();
        });
        onWillUnmount(() => {
            this.busService.unsubscribe(CONFIG_CHANNEL, this.onConfigChangedBound);
        });
    }

    async refreshConfigured() {
        try {
            // Same gate as the floating launcher: no owl until the assistant
            // has been configured by an administrator.
            this.state.isConfigured =
                (await rpc("/cyllo/get_ai_widget_enabled")) === "1";
        } catch {
            this.state.isConfigured = false;
        }
    }

    onConfigChanged(payload) {
        if (payload && "configured" in payload) {
            this.state.isConfigured = !!payload.configured;
        } else {
            this.refreshConfigured();
        }
    }

    onClick() {
        this.env.bus.trigger("CY_AI:OPEN_CHAT");
    }
}

// Make the <AiSystray/> tag used by the inherited navbar template resolvable.
SystrayMenu.components = { ...SystrayMenu.components, AiSystray };
