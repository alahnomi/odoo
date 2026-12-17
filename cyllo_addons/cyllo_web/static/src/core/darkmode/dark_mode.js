import { Component, useProps, xml } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { cookie } from "@web/core/browser/cookie";
import { useDropdownCloser } from "@web/core/dropdown/dropdown_hooks";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

const COLOR_SCHEME_COOKIE = "color_scheme";
const SET_DARK_MODE_ROUTE = "/cyllo_web/set_dark_mode";

function getColorScheme() {
    const scheme = session.color_scheme || cookie.get(COLOR_SCHEME_COOKIE) || "light";
    return scheme === "dark" ? "dark" : "light";
}

const initialColorScheme = getColorScheme();
if (cookie.get(COLOR_SCHEME_COOKIE) !== initialColorScheme) {
    cookie.set(COLOR_SCHEME_COOKIE, initialColorScheme);
}

let saving = false;

class DarkModeSystray extends Component {
    static template = xml`
        <button type="button"
                class="bg-transparent border-0 p-0"
                t-att-data-tooltip="this.dark ? 'Switch to light mode' : 'Switch to dark mode'"
                t-att-aria-label="this.dark ? 'Switch to light mode' : 'Switch to dark mode'"
                t-on-click.stop="this.onClick">
            <i t-attf-class="fa-lg {{ this.dark ? 'ri-sun-line' : 'ri-moon-line' }}" role="img"/>
        </button>
    `;
    props = useProps({});

    setup() {
        this.dark = getColorScheme() === "dark";
        this.ui = useService("ui");
        this.dropdown = useDropdownCloser();
    }

    async onClick() {
        if (saving) {
            return;
        }
        saving = true;
        const enabled = !this.dark;
        const scheme = enabled ? "dark" : "light";
        this.ui.block({ message: _t("Switching theme…") });
        browser.setTimeout(() => this.ui.unblock(), 15000);
        try {
            await rpc(SET_DARK_MODE_ROUTE, { enabled });
            cookie.set(COLOR_SCHEME_COOKIE, scheme);
            await new Promise((resolve) => browser.setTimeout(resolve, 300));
            browser.location.reload();
        } catch (error) {
            this.ui.unblock();
            saving = false;
            throw error;
        }
    }
}

registry.category("systray").add(
    "cyllo_web.DarkMode",
    { Component: DarkModeSystray },
    { sequence: 45 }
);
