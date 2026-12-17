/** @odoo-module **/

import { ControlPanel } from "@web/search/control_panel/control_panel";
import { FormRenderer } from "@web/views/form/form_renderer";
import { patch } from "@web/core/utils/patch";
import { onWillUnmount, proxy, useLayoutEffect } from "@odoo/owl";


export const chatterToggleState = { rev: 0 };

export const chatterToggleStore = proxy(chatterToggleState);

const CHATTER_SELECTOR = ".o_form_renderer > .o-mail-Form-chatter";
const SPLIT_PANE_SELECTOR = ".o_split_form_pane";

export const getChatters = () => {
    return [...document.querySelectorAll(CHATTER_SELECTOR)].filter(
        (el) => el.getClientRects().length > 0
    );
};

const getScopedChatters = (inSplitPane) => {
    return getChatters().filter(
        (el) => !!el.closest(SPLIT_PANE_SELECTOR) === inSplitPane
    );
};

export const getAsideChatters = () => {
    return getChatters().filter((el) => el.classList.contains("o-aside"));
};

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        useLayoutEffect(
            () => {
                chatterToggleStore.rev++;
            },
            () => [this.rootRef()]
        );
        onWillUnmount(() => {
            chatterToggleStore.rev++;
        });
    },
});

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.chatterToggleStore = proxy(chatterToggleState);
    },

    get chatterToggleVisible() {
        this.chatterToggleStore.rev;
        return getScopedChatters(!!this.env.config?.isSplitPane).length > 0;
    },

    get chatterToggleClosed() {
        this.chatterToggleStore.rev;
        if (this.env.config?.isSplitPane) {
            return false;
        }
        return document.body.classList.contains("chatter-toggle-closed");
    },

    onChatterToggle() {
        const chatters = getScopedChatters(!!this.env.config?.isSplitPane);
        if (chatters.some((el) => el.classList.contains("o-aside"))) {
            document.body.classList.toggle(
                "chatter-toggle-closed",
                !document.body.classList.contains("chatter-toggle-closed")
            );
            chatterToggleStore.rev++;
            return;
        }
        chatters[0]?.scrollIntoView({ behavior: "smooth", block: "start" });
    },
});
