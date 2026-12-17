/** @odoo-module **/

import { MessagingMenu } from "@mail/core/public_web/messaging_menu";

import { patch } from "@web/core/utils/patch";

import {
    discussSidebarTabsRegistry,
    filterTabThreads,
    isCylloAiThread,
    isMeetingThread,
    tabUnreadCounter,
} from "./discuss_sidebar";

/**
 * Mobile Discuss uses the stock messaging menu (bottom tab bar) instead of the
 * Cyllo sidebar. Mirror the tabs marked `mobile` in the Cyllo registry so the
 * Meetings and Cyllo AI conversations can be reached from both layouts.
 * Groups stay in the stock Chats tab on mobile.
 */
patch(MessagingMenu.prototype, {
    get _tabs() {
        const tabs = super._tabs;
        const tabIds = new Set(tabs.map((tab) => tab.id));
        // Meetings and AI are pulled out of the Chats tab, like on desktop.
        const chatsTab = tabs.find((tab) => tab.id === "chat");
        if (chatsTab) {
            chatsTab.counter = this.store.discuss.chats.threadsWithCounter.filter(
                (thread) => !isMeetingThread(thread) && !isCylloAiThread(thread)
            ).length;
        }
        for (const tab of discussSidebarTabsRegistry.getAll()) {
            if (!tab.mobile || tabIds.has(tab.id)) {
                continue;
            }
            if (tab.isAvailable && !tab.isAvailable(this.store)) {
                continue;
            }
            tabs.push({
                counter: tabUnreadCounter(this.store, tab),
                icon: tab.iconClass,
                iconImg: tab.iconImg,
                id: tab.id,
                label: tab.label,
                sequence: tab.sequence,
            });
        }
        return tabs;
    },

    get threads() {
        const tab = discussSidebarTabsRegistry.get(
            this.store.discuss.activeTab,
            false
        );
        if (tab?.mobile && tab.getThreads) {
            const searchTerm = normalize(this.store.discuss.searchTerm);
            return filterTabThreads(this.store, tab)
                .filter(
                    (thread) =>
                        !searchTerm ||
                        normalize(thread.displayName).includes(searchTerm)
                )
                .sort(compareThreads);
        }
        if (this.store.discuss.activeTab === "chat") {
            // Cyllo lists meetings and AI sessions in their own tabs.
            return super.threads.filter(
                (thread) => !isMeetingThread(thread) && !isCylloAiThread(thread)
            );
        }
        return super.threads;
    },
});

function normalize(value) {
    return (value || "").toLocaleLowerCase();
}

function compareThreads(thread1, thread2) {
    return (
        (thread2.lastInterestDt?.ts ?? 0) -
            (thread1.lastInterestDt?.ts ?? 0) ||
        (thread2.id || 0) - (thread1.id || 0)
    );
}
