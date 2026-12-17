/** @odoo-module **/

import { DiscussSidebarChannelActions } from "@mail/discuss/core/public_web/discuss_sidebar_channel_actions";
import { ChannelInvitation } from "@mail/discuss/core/common/channel_invitation";
import { ImStatus } from "@mail/core/common/im_status";
import { Thread } from "@mail/core/common/thread_model";
import { DiscussApp } from "@mail/core/public_web/discuss_app_model";
import { fields } from "@mail/model/misc";
import { isToday } from "@mail/utils/common/dates";
import { htmlToTextContentInline } from "@mail/utils/common/format";

import { Component, onMounted, onWillUnmount, proxy, t, useProps } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { Dialog } from "@web/core/dialog/dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const { DateTime } = luxon;

const ACTIVE_TAB_LS = "cyllo_web.discuss_sidebar_active_tab";

/** Tab ids used before mailboxes and chats were grouped by view type. */
const LEGACY_TAB_IDS = {
    inbox: "mailbox",
    notification: "mailbox",
    notifications: "mailbox",
    starred: "mailbox",
};

/**
 * Registry of the tabs displayed in the Cyllo Discuss sidebar.
 *
 * A tab describes where its conversations come from and what can be started
 * from the contextual "+ ..." button:
 *
 * ```
 * {
 *     id, label, sequence,
 *     iconClass?, iconText?, iconImg?,
 *     filters: [{ id, label, includes(thread), isAvailable?(store) }],
 *     getThreads(store): Thread[],
 *     getNotifications?(store): { id, failure?, message? }[],
 *     getCounter?(store): number,
 *     getAction?({ env, store }): { label, onClick() },
 *     onSelect?({ env, store }): void,
 *     isAvailable?(store): boolean,
 *     includeHidden?: boolean,
 *     preserveOrder?: boolean,
 *     mobile?: boolean,
 *     emptyTitle?, emptySubtitle?, emptyIconClass?, emptyIconImg?,
 * }
 * ```
 *
 * `mobile` tabs are also mirrored in the mobile bottom tab bar, `includeHidden`
 * lists conversations that are not `displayInSidebar` (unpinned chats and
 * mailboxes), `preserveOrder` keeps the order returned by `getThreads` instead
 * of sorting by unread/date and `onSelect` runs when the tab itself is clicked.
 *
 * `getNotifications` adds non-conversation rows (delivery failures, standalone
 * Inbox messages) above the threads of the tab. `getCounter` replaces the
 * default unread badge of the tab.
 *
 * `cyllo_ai` registers its own tab so the base web theme stays independent of
 * the AI addon.
 */
export const discussSidebarTabsRegistry = registry.category(
    "cyllo_web.discuss_sidebar_tabs"
);

/** @param {import("models").Thread} thread */
export function isMeetingThread(thread) {
    return (
        thread.channel_type === "group" &&
        (thread.default_display_mode === "video_full_screen" ||
            Boolean(thread.rtc_session_ids?.length))
    );
}

/** @param {import("models").Thread} thread */
export function isCylloAiThread(thread) {
    return Boolean(thread.cyllo_ai_session);
}

/**
 * Whether the user receives notifications in Odoo. Inbox and History are only
 * relevant for those users; Starred messages are always available.
 *
 * @param {import("models").Store} store
 */
export function hasInboxMailbox(store) {
    return store.self?.main_user_id?.notification_type === "inbox";
}

/**
 * Rail tab listing a conversation, if any. Used to follow the thread opened in
 * the content area (systray, notification row or `active_id` URL).
 *
 * @param {import("models").Thread} [thread]
 * @returns {string|undefined}
 */
export function tabIdOfThread(thread) {
    if (!thread) {
        return undefined;
    }
    if (thread.model === "mail.box") {
        return "mailbox";
    }
    if (isCylloAiThread(thread)) {
        return "ai";
    }
    if (thread.channel_type === "channel") {
        return "channels";
    }
    if (thread.channel_type === "livechat") {
        return "livechat";
    }
    if (isMeetingThread(thread)) {
        return "meetings";
    }
    if (thread.channel_type === "group") {
        return "groups";
    }
    if (thread.channel_type === "chat") {
        return "chats";
    }
    return undefined;
}

/** @type {Set<(thread: import("models").Thread|undefined) => void>} */
const threadTabListeners = new Set();

/**
 * Notify the mounted sidebars whenever the Discuss thread changes. The thread
 * can be set from outside the sidebar (systray, notification, `active_id`
 * URL), so following it through the field update is more reliable than
 * watching the thread from the component render.
 */
patch(DiscussApp.prototype, {
    _threadOnUpdate() {
        super._threadOnUpdate();
        for (const listener of threadTabListeners) {
            listener(this.thread);
        }
    },
});

/** @param {import("models").Thread} thread */
export function unreadCounterOf(thread) {
    return Math.max(
        thread.importantCounter ?? 0,
        thread.self_member_id?.message_unread_counter ?? 0
    );
}

/**
 * Threads listed by a tab, including the ones the stock sidebar keeps hidden
 * (unpinned chats, mailboxes).
 *
 * @param {import("models").Store} store
 * @param {object} tab
 * @returns {import("models").Thread[]}
 */
export function filterTabThreads(store, tab) {
    return (tab.getThreads?.(store) || []).filter(
        (thread) => tab.includeHidden || thread.displayInSidebar
    );
}

/**
 * Unread badge of a tab, ignoring muted conversations.
 *
 * @param {import("models").Store} store
 * @param {object} tab
 */
export function tabUnreadCounter(store, tab) {
    return filterTabThreads(store, tab).reduce(
        (counter, thread) =>
            counter +
            (thread.self_member_id?.mute_until_dt ? 0 : unreadCounterOf(thread)),
        0
    );
}

/**
 * Plain text shown under the conversation name.
 *
 * Messages already present in the client are preferred (they stay live), the
 * server-side preview is the fallback for conversations that were never opened
 * in this session.
 *
 * @param {import("models").Thread} thread
 */
export function previewOfThread(thread) {
    const text = htmlToTextContentInline(
        thread.newestPersistentOfAllMessage?.previewText || ""
    );
    if (text) {
        return text;
    }
    if (thread.cyllo_last_message_preview) {
        return thread.cyllo_last_message_preview;
    }
    return _t("This is the start of your conversation");
}

/** @param {import("models").Thread} thread */
export function lastMessageDateOfThread(thread) {
    return (
        thread.newestPersistentOfAllMessage?.datetime ??
        thread.cyllo_last_message_dt ??
        thread.lastInterestDt
    );
}

/**
 * Rows of the notification feed that are not conversations: message delivery
 * failures and messages received in the Inbox that have no thread of their
 * own. The systray lists them above the notification threads.
 *
 * @param {import("models").Store} store
 * @returns {{ id: string, failure?: object, message?: object }[]}
 */
export function notificationFeedOf(store) {
    const feed = [];
    for (const failure of store.failures ?? []) {
        feed.push({ id: `failure-${failure.id}`, failure });
    }
    for (const message of store.standaloneInboxMessages ?? []) {
        feed.push({ id: `message-${message.id}`, message });
    }
    return feed;
}

/**
 * Text used by the sidebar search to match a notification feed row.
 *
 * @param {{ failure?: object, message?: object }} row
 */
function notificationSearchText(row) {
    if (row.failure) {
        return `${row.failure.modelName ?? ""} ${row.failure.body ?? ""}`;
    }
    if (row.message) {
        return `${row.message.authorName ?? ""} ${htmlToTextContentInline(
            row.message.previewText || ""
        )}`;
    }
    return "";
}

/**
 * Label of a delivery failure, matching the systray ("SMS Failure: Contact").
 *
 * @param {object} failure
 */
export function failureDisplayName(failure) {
    if (failure.type === "sms") {
        return _t("SMS Failure: %(modelName)s", { modelName: failure.modelName });
    }
    if (failure.type === "email") {
        return _t("Email Failure: %(modelName)s", { modelName: failure.modelName });
    }
    return _t("Failure: %(modelName)s", { modelName: failure.modelName });
}

/**
 * Compact date of the sidebar rows: time for today, month/day for the current
 * year and the full date for older entries.
 *
 * @param {import("@web/core/l10n/dates").DateTime} [datetime]
 */
export function sidebarDateText(datetime) {
    if (!datetime) {
        return "";
    }
    if (isToday(datetime)) {
        return datetime.toLocaleString(DateTime.TIME_SIMPLE);
    }
    if (datetime.year === DateTime.now().year) {
        return datetime.toLocaleString({ month: "short", day: "numeric" });
    }
    return datetime.toLocaleString(DateTime.DATE_MED);
}

/**
 * Last message preview/date sent by `cyllo_web` for the sidebar rows.
 *
 * @type {import("models").Thread}
 */
patch(Thread.prototype, {
    setup() {
        super.setup(...arguments);
        this.cyllo_last_message_preview = fields.Attr("");
        this.cyllo_last_message_dt = fields.Datetime();
    },
});

/**
 * Dialog opened by the Chats "+ Chat" and Groups "+ Group" buttons.
 *
 * `mode: "chat"` starts a one-to-one chat and accepts a single partner;
 * `mode: "group"` creates a group conversation and requires at least two
 * partners so that it cannot silently fall back to a direct chat.
 */
export class CylloNewChatDialog extends Component {
    static components = { ChannelInvitation, Dialog };
    props = useProps({ close: t.any(), mode: t.any().optional("chat") });

    static template = "cyllo_web.CylloNewChatDialog";

    setup() {
        super.setup();
        this.store = useService("mail.store");
        this.invitePeopleState = proxy({
            selectablePartners: [],
            selectedPartners: [],
            searchStr: "",
        });
    }

    get isGroup() {
        return this.props.mode === "group";
    }

    get selectedCount() {
        return this.invitePeopleState.selectedPartners.length;
    }

    get canConfirm() {
        return this.isGroup ? this.selectedCount >= 2 : this.selectedCount === 1;
    }

    get dialogTitle() {
        return this.isGroup ? _t("Make Group Chat") : _t("Make Chat");
    }

    get createText() {
        return this.isGroup ? _t("Create Group") : _t("Open Chat");
    }

    get confirmHint() {
        return this.isGroup
            ? _t("Select at least two people to create a group.")
            : _t("Select one person to start a chat.");
    }

    onClickConfirm() {
        if (!this.canConfirm) {
            return;
        }
        const partnerIds = this.invitePeopleState.selectedPartners.map(
            (partner) => partner.id
        );
        if (this.isGroup) {
            this.store.createGroupChat({
                partners_to: [...new Set([this.store.self.id, ...partnerIds])],
            });
        } else {
            this.store.startChat(partnerIds);
        }
        this.props.close();
    }
}

/**
 * One conversation row of the sidebar.
 */
export class CylloSidebarThread extends Component {
    static template = "cyllo_web.CylloSidebarThread";
    static components = { DiscussSidebarChannelActions, Dropdown };
    props = useProps({ thread: t.any() });

    setup() {
        super.setup();
        this.store = useService("mail.store");
        this.actionsDropdown = useDropdownState();
    }

    get thread() {
        return this.props.thread;
    }

    get isActive() {
        return this.thread.eq(this.store.discuss.thread);
    }

    get isUnread() {
        return (
            unreadCounterOf(this.thread) > 0 &&
            !this.thread.self_member_id?.mute_until_dt
        );
    }

    get isMuted() {
        return Boolean(this.thread.self_member_id?.mute_until_dt);
    }

    get counter() {
        return this.isMuted ? 0 : unreadCounterOf(this.thread);
    }

    get counterMuted() {
        // Like the stock sidebar: the Starred badge counts every starred
        // message, it is not a pending-notification badge.
        return this.thread.model === "mail.box" && this.thread.id === "starred";
    }

    get preview() {
        if (this.thread.model === "mail.box") {
            if (this.thread.id === "starred") {
                return _t("Starred messages");
            }
            if (this.thread.id === "history") {
                return _t("Messages you sent");
            }
            return _t("Your notifications");
        }
        return previewOfThread(this.thread);
    }

    get mailboxIconClass() {
        if (this.thread.model !== "mail.box") {
            return null;
        }
        if (this.thread.id === "inbox") {
            return "ri-notification-3-line";
        }
        if (this.thread.id === "starred") {
            return "ri-star-line";
        }
        if (this.thread.id === "history") {
            return "ri-history-line";
        }
        return "ri-mail-line";
    }

    get rowName() {
        // Threads are nested in a channel in Discuss; the flat Cyllo sidebar
        // repeats the parent name so a thread is not shown out of context.
        return this.thread.parent_channel_id
            ? this.thread.fullNameWithParent
            : this.thread.displayName;
    }

    get dateText() {
        return sidebarDateText(lastMessageDateOfThread(this.thread));
    }

    get statusClass() {
        if (this.thread.channel_type !== "chat" || isCylloAiThread(this.thread)) {
            return null;
        }
        const imStatus = this.thread.correspondent?.persona?.im_status;
        return ["online", "away", "busy"].includes(imStatus) ? `o-${imStatus}` : null;
    }

    get actionsTitle() {
        return this.thread.channel_type === "channel"
            ? _t("Channel Actions")
            : _t("Conversation Actions");
    }

    async onClick() {
        // A thread of a followed channel can be opened even before joining it;
        // the stock thread panel joins on click, so do the same here.
        if (
            this.thread.parent_channel_id &&
            !this.thread.hasSelfAsMember
        ) {
            const storeData = await rpc("/discuss/channel/join", {
                channel_id: this.thread.id,
            });
            this.store.insert(storeData);
        }
        this.thread.open({ focus: true });
    }

    /** @param {KeyboardEvent} ev */
    onKeydown(ev) {
        switch (ev.key) {
            case "Enter":
            case " ":
                ev.preventDefault();
                this.onClick();
                break;
        }
    }
}

/**
 * One notification row of the sidebar: a delivery failure or a standalone
 * Inbox message, as listed by the systray "Notifications" tab.
 */
export class CylloSidebarNotification extends Component {
    static template = "cyllo_web.CylloSidebarNotification";
    props = useProps({ notification: t.any() });

    setup() {
        super.setup();
        this.store = useService("mail.store");
    }

    get failure() {
        return this.props.notification.failure;
    }

    get message() {
        return this.props.notification.message;
    }

    get iconSrc() {
        if (this.failure) {
            return this.failure.iconSrc;
        }
        return this.message.author?.avatarUrl || this.store.DEFAULT_AVATAR;
    }

    get name() {
        if (this.failure) {
            return failureDisplayName(this.failure);
        }
        return this.message.authorName || _t("Notification");
    }

    get preview() {
        if (this.failure) {
            return this.failure.body;
        }
        return htmlToTextContentInline(this.message.previewText || "");
    }

    get dateText() {
        return sidebarDateText(
            this.failure ? this.failure.datetime : this.message.datetime
        );
    }

    get counter() {
        // Like the systray, only show a counter when several notifications
        // are grouped under the same failure.
        return this.failure && this.failure.notifications.length > 1
            ? this.failure.notifications.length
            : 0;
    }

    get markAsReadTitle() {
        return _t("Mark as read");
    }

    onClick() {
        if (this.failure) {
            this.onClickFailure();
            return;
        }
        if (!this.store.inbox) {
            return;
        }
        this.store.inbox.highlightMessage = this.message;
        this.store.inbox.setAsDiscussThread();
    }

    onClickFailure() {
        const notifications = this.failure.notifications;
        const message = notifications[0]?.mail_message_id;
        const threadIds = new Set(
            notifications.map((notification) => notification.mail_message_id?.thread?.id)
        );
        if (threadIds.size === 1 && message?.thread) {
            message.thread.open({ focus: true, fromMessagingMenu: true });
            return;
        }
        this.openFailureView();
    }

    openFailureView() {
        const failure = this.failure;
        if (!failure.resModel) {
            return;
        }
        const isSms = failure.type === "sms";
        this.env.services.action.doAction({
            name: isSms ? _t("SMS Failures") : _t("Mail Failures"),
            type: "ir.actions.act_window",
            view_mode: "kanban,list,form",
            views: [
                [false, "kanban"],
                [false, "list"],
                [false, "form"],
            ],
            target: "current",
            res_model: failure.resModel,
            domain: [[isSms ? "message_has_sms_error" : "message_has_error", "=", true]],
            context: { create: false },
        });
    }

    async onClickMarkAsRead() {
        if (this.failure) {
            await this.env.services.orm.call(
                this.failure.resModel,
                "notify_cancel_by_type",
                [],
                { notification_type: this.failure.type }
            );
        } else {
            await this.message.setDone();
        }
    }

    /** @param {KeyboardEvent} ev */
    onKeydown(ev) {
        switch (ev.key) {
            case "Enter":
            case " ":
                ev.preventDefault();
                this.onClick();
                break;
        }
    }
}

/**
 * Redesigned Discuss sidebar: an icon rail with one tab per view type
 * (Mailbox / Chats / Groups / Channels / Live Chats / Meetings / AI) and a
 * conversation panel with quick actions, search and filters.
 */
export class CylloDiscussSidebar extends Component {
    static template = "cyllo_web.CylloDiscussSidebar";
    static components = {
        CylloSidebarNotification,
        CylloSidebarThread,
        Dropdown,
        ImStatus,
    };

    setup() {
        super.setup();
        this.store = useService("mail.store");
        this.dialog = useService("dialog");
        this.notification = useService("mail.notification.permission");
        const rawStoredTabId = browser.localStorage.getItem(ACTIVE_TAB_LS);
        const storedTabId = LEGACY_TAB_IDS[rawStoredTabId] ?? rawStoredTabId;
        const storedTab =
            storedTabId && discussSidebarTabsRegistry.get(storedTabId, false);
        const storedTabAvailable =
            storedTab &&
            (!storedTab.isAvailable || storedTab.isAvailable(this.store));
        this.state = proxy({
            activeTabId: storedTabAvailable ? storedTabId : "chats",
            filterId: "all",
            searchTerm: "",
            threadIds: [],
            threadsLoading: false,
        });
        this.onDiscussThreadUpdate = (thread) => this.syncTabWithThread(thread);
        onMounted(() => {
            threadTabListeners.add(this.onDiscussThreadUpdate);
            // Restore the tab of a thread opened from an `active_id` URL.
            this.syncTabWithThread(this.store.discuss.thread);
            if (this.activeTab.getNotifications) {
                this.loadNotifications();
            }
        });
        onWillUnmount(() => threadTabListeners.delete(this.onDiscussThreadUpdate));
    }

    get tabs() {
        return discussSidebarTabsRegistry
            .getAll()
            .filter((tab) => !tab.isAvailable || tab.isAvailable(this.store))
            .sort((tab1, tab2) => (tab1.sequence ?? 50) - (tab2.sequence ?? 50));
    }

    get activeTab() {
        return (
            discussSidebarTabsRegistry.get(this.state.activeTabId, false) ||
            this.tabs[0]
        );
    }

    get filters() {
        return [
            { id: "all", label: _t("All") },
            ...(this.activeTab.filters || []).filter(
                (filter) => !filter.isAvailable || filter.isAvailable(this.store)
            ),
        ];
    }

    get activeFilter() {
        return this.filters.find((filter) => filter.id === this.state.filterId);
    }

    get newAction() {
        return this.activeTab.getAction?.({ env: this.env, store: this.store });
    }

    get notificationRequest() {
        return {
            body: _t("Stay tuned! Enable push notifications to never miss a message."),
            displayName: _t("Turn on notifications"),
            partner: this.store.odoobot,
        };
    }

    get enableText() {
        return _t("Enable");
    }

    get emptyTitle() {
        if (this.isThreadFilterActive) {
            return _t("No threads yet");
        }
        return this.activeTab.emptyTitle || _t("Nothing here yet");
    }

    get emptySubtitle() {
        if (this.isThreadFilterActive) {
            return _t("Threads started in your channels will appear here.");
        }
        return this.activeTab.emptySubtitle;
    }

    get isThreadFilterActive() {
        return this.activeTab.id === "channels" && this.state.filterId === "thread";
    }

    get isFetching() {
        if (this.isThreadFilterActive && this.state.threadsLoading) {
            return true;
        }
        if (
            this.activeTab.getNotifications &&
            this.store.inbox?.status === "loading" &&
            !this.hasRows
        ) {
            return true;
        }
        return this.store.channels.status === "fetching" && !this.rows.length;
    }

    get showPushPermission() {
        return (
            ["chats", "mailbox"].includes(this.activeTab.id) &&
            !this.state.searchTerm &&
            this.state.filterId === "all" &&
            this.notification.permission === "prompt" &&
            !this.store.isNotificationPermissionDismissed &&
            Boolean(this.store.odoobot)
        );
    }

    get channelThreads() {
        // Root channels come from the store; their sub channels are added
        // when the Thread filter asks for them (or when one is opened).
        const threads = new Map();
        for (const thread of this.store.discuss.channels.threads) {
            threads.set(thread.id, thread);
            for (const subThread of thread.sub_channel_ids) {
                threads.set(subThread.id, subThread);
            }
        }
        for (const id of this.state.threadIds) {
            const thread = this.store.Thread.get({
                model: "discuss.channel",
                id,
            });
            if (thread) {
                threads.set(thread.id, thread);
            }
        }
        return [...threads.values()];
    }

    get rows() {
        const threads = this.isThreadFilterActive
            ? this.channelThreads.filter(
                  (thread) => thread.parent_channel_id
              )
            : filterTabThreads(this.store, this.activeTab);
        const searchTerm = normalizeTerm(this.state.searchTerm);
        const filter = this.activeFilter;
        const filtered = threads.filter((thread) => {
            if (filter?.includes && !filter.includes(thread)) {
                return false;
            }
            if (!searchTerm) {
                return true;
            }
            return (
                normalizeTerm(thread.displayName).includes(searchTerm) ||
                normalizeTerm(previewOfThread(thread)).includes(searchTerm)
            );
        });
        // Mailboxes keep the Inbox / Starred / History order.
        return this.activeTab.preserveOrder ? filtered : filtered.sort(compareThreads);
    }

    get notificationRows() {
        if (!this.activeTab.getNotifications) {
            return [];
        }
        if (
            this.activeTab.id === "mailbox" &&
            !["all", "inbox"].includes(this.state.filterId)
        ) {
            // Delivery failures and standalone messages belong to the Inbox.
            return [];
        }
        const rows = this.activeTab.getNotifications(this.store);
        const searchTerm = normalizeTerm(this.state.searchTerm);
        if (!searchTerm) {
            return rows;
        }
        return rows.filter((row) =>
            normalizeTerm(notificationSearchText(row)).includes(searchTerm)
        );
    }

    get hasRows() {
        return this.rows.length > 0 || this.notificationRows.length > 0;
    }

    selectTab(tab) {
        this.state.activeTabId = tab.id;
        this.state.filterId = "all";
        this.state.searchTerm = "";
        browser.localStorage.setItem(ACTIVE_TAB_LS, tab.id);
        tab.onSelect?.({ env: this.env, store: this.store });
        if (tab.getNotifications) {
            this.loadNotifications();
        }
    }

    /**
     * Select the tab matching the conversation opened in the content area.
     * Only called when the Discuss thread changes, so browsing the tabs
     * manually is not overridden.
     *
     * @param {import("models").Thread} [thread]
     */
    syncTabWithThread(thread) {
        const tabId = tabIdOfThread(thread);
        if (!tabId) {
            return;
        }
        const tab = this.tabs.find((candidate) => candidate.id === tabId);
        if (!tab || tab.id === this.state.activeTabId) {
            return;
        }
        this.selectTab(tab);
    }

    tabCounter(tab) {
        return tab.getCounter
            ? tab.getCounter(this.store)
            : tabUnreadCounter(this.store, tab);
    }

    /**
     * Standalone Inbox messages (and delivery failures) are only fetched when
     * the systray opens. The notification feed needs them as soon as it is
     * displayed, so load them like the messaging menu does.
     */
    async loadNotifications() {
        const inbox = this.store.inbox;
        if (!inbox || inbox.isLoaded || inbox.status === "loading") {
            return;
        }
        await this.store.isReady;
        await inbox.fetchNewMessages();
    }

    selectFilter(filterId) {
        this.state.filterId = filterId;
        if (filterId === "thread" && this.activeTab.id === "channels") {
            this.loadThreads();
        }
    }

    async loadThreads() {
        if (this.state.threadsLoading) {
            return;
        }
        this.state.threadsLoading = true;
        try {
            const { store_data, thread_ids } = await rpc(
                "/cyllo_web/discuss/threads"
            );
            this.store.insert(store_data);
            this.state.threadIds = thread_ids;
        } finally {
            this.state.threadsLoading = false;
        }
    }

    onClickNew() {
        this.newAction?.onClick?.({ env: this.env, store: this.store });
    }

    onClickEnableNotifications() {
        this.notification.requestPermission();
    }

    onClickDismissNotifications(ev) {
        ev.stopPropagation();
        this.store.isNotificationPermissionDismissed = true;
    }
}

function normalizeTerm(value) {
    return (value || "")
        .toLocaleLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "");
}

function compareThreads(thread1, thread2) {
    const unread1 = unreadCounterOf(thread1) > 0 ? 1 : 0;
    const unread2 = unreadCounterOf(thread2) > 0 ? 1 : 0;
    if (unread1 !== unread2) {
        return unread2 - unread1;
    }
    const date1 = lastMessageDateOfThread(thread1)?.ts ?? 0;
    const date2 = lastMessageDateOfThread(thread2)?.ts ?? 0;
    if (date1 !== date2) {
        return date2 - date1;
    }
    return (thread2.id || 0) - (thread1.id || 0);
}

// -----------------------------------------------------------------------------
// Stock tabs
// -----------------------------------------------------------------------------

discussSidebarTabsRegistry.add("mailbox", {
    id: "mailbox",
    // Last tab: after Meetings (70) and the AI tab (80).
    sequence: 100,
    label: _t("Mailbox"),
    iconClass: "ri-inbox-fill",
    includeHidden: true,
    // Inbox / Starred / History keep their natural order instead of being
    // sorted by unread/date like conversations.
    preserveOrder: true,
    // Same feed as the systray "Notifications" tab: delivery failures and
    // standalone Inbox messages are listed above the mailboxes.
    getNotifications: (store) => notificationFeedOf(store),
    filters: [
        {
            id: "inbox",
            label: _t("Inbox"),
            isAvailable: (store) => hasInboxMailbox(store),
            includes: (thread) => thread.id === "inbox",
        },
        {
            id: "starred",
            label: _t("Starred"),
            includes: (thread) => thread.id === "starred",
        },
        {
            id: "history",
            label: _t("History"),
            isAvailable: (store) => hasInboxMailbox(store),
            includes: (thread) => thread.id === "history",
        },
    ],
    getThreads: (store) => {
        const mailboxes = [];
        if (hasInboxMailbox(store) && store.inbox) {
            mailboxes.push(store.inbox);
        }
        if (store.starred) {
            mailboxes.push(store.starred);
        }
        if (hasInboxMailbox(store) && store.history) {
            mailboxes.push(store.history);
        }
        return mailboxes;
    },
    getCounter: (store) =>
        (hasInboxMailbox(store) ? (store.inbox?.counter ?? 0) : 0) +
        (store.failures ?? []).reduce(
            (counter, failure) => counter + failure.notifications.length,
            0
        ),
    emptyTitle: _t("No mailboxes"),
    emptySubtitle: _t("Your mailboxes will appear here."),
}, { sequence: 100 });

discussSidebarTabsRegistry.add("chats", {
    id: "chats",
    sequence: 20,
    label: _t("Chats"),
    iconClass: "ri-chat-1-fill",
    // Chats are listed even when their member row is unpinned: the tab is the
    // complete list of one-to-one conversations.
    includeHidden: true,
    filters: [
        {
            id: "unread",
            label: _t("Unread"),
            includes: (thread) => unreadCounterOf(thread) > 0,
        },
    ],
    getThreads: (store) =>
        store.discuss.chats.threads.filter(
            (thread) =>
                thread.channel_type === "chat" &&
                !thread.parent_channel_id &&
                !isCylloAiThread(thread)
        ),
    getAction: ({ env }) => ({
        label: _t("Chat"),
        onClick: () =>
            env.services.dialog.add(CylloNewChatDialog, { mode: "chat" }),
    }),
    emptyTitle: _t("No chats yet"),
    emptySubtitle: _t("Start a chat with one of your coworkers."),
}, { sequence: 20 });

discussSidebarTabsRegistry.add("groups", {
    id: "groups",
    sequence: 30,
    label: _t("Groups"),
    iconClass: "ri-group-fill",
    // Groups are listed even when their member row is unpinned: the tab is the
    // complete list of group conversations.
    includeHidden: true,
    filters: [
        {
            id: "unread",
            label: _t("Unread"),
            includes: (thread) => unreadCounterOf(thread) > 0,
        },
    ],
    getThreads: (store) =>
        store.discuss.chats.threads.filter(
            (thread) =>
                thread.channel_type === "group" &&
                !thread.parent_channel_id &&
                !isMeetingThread(thread) &&
                !isCylloAiThread(thread)
        ),
    getAction: ({ env }) => ({
        label: _t("Group"),
        onClick: () =>
            env.services.dialog.add(CylloNewChatDialog, { mode: "group" }),
    }),
    emptyTitle: _t("No groups yet"),
    emptySubtitle: _t("Create a group to talk with several people at once."),
}, { sequence: 30 });

discussSidebarTabsRegistry.add("channels", {
    id: "channels",
    sequence: 40,
    label: _t("Channels"),
    iconClass: "ri-hashtag",
    filters: [
        {
            id: "unread",
            label: _t("Unread"),
            includes: (thread) => unreadCounterOf(thread) > 0,
        },
        {
            id: "thread",
            label: _t("Threads"),
            includes: (thread) => Boolean(thread.parent_channel_id),
        },
    ],
    getThreads: (store) => store.discuss.channels.threads,
    getAction: ({ env }) => ({
        label: _t("Channel"),
        onClick: () => env.services.action.doAction("mail.discuss_channel_action"),
    }),
    emptyTitle: _t("No channels yet"),
    emptySubtitle: _t("Join a channel to follow its conversations."),
}, { sequence: 40 });

discussSidebarTabsRegistry.add("livechat", {
    id: "livechat",
    sequence: 60,
    label: _t("Live Chats"),
    iconClass: "ri-chat-3-line",
    // `im_livechat` adds `discuss.livechats`; without it the tab is hidden.
    isAvailable: (store) => Boolean(store.discuss.livechats),
    filters: [
        {
            id: "unread",
            label: _t("Unread"),
            includes: (thread) => unreadCounterOf(thread) > 0,
        },
    ],
    getThreads: (store) => store.discuss.livechats || [],
    emptyTitle: _t("No live chats yet"),
    emptySubtitle: _t("Customer conversations will appear here."),
}, { sequence: 60 });

discussSidebarTabsRegistry.add("meetings", {
    id: "meetings",
    sequence: 70,
    label: _t("Meetings"),
    iconClass: "ri-vidicon-fill",
    mobile: true,
    filters: [
        {
            id: "unread",
            label: _t("Unread"),
            includes: (thread) => unreadCounterOf(thread) > 0,
        },
    ],
    getThreads: (store) =>
        store.discuss.chats.threads.filter(
            (thread) => isMeetingThread(thread) && !isCylloAiThread(thread)
        ),
    getAction: ({ store }) => ({
        label: _t("Meeting"),
        onClick: () => store.startMeeting(),
    }),
    emptyTitle: _t("No meetings yet"),
    emptySubtitle: _t("Start a video call with your coworkers or customers."),
}, { sequence: 70 });


