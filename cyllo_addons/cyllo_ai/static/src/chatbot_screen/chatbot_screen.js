/** @odoo-module **/
import { onMounted, onWillUnmount, onWillStart, status, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { SessionRenameDialog } from "../chat_sidebar/session_rename_dialog";
import { ChatBot } from "../chatbot/chatbot";

export class ChatBotScreen extends ChatBot {
    props = useProps({
        ...standardActionServiceProps,
        action: t.object().optional(),
        actionId: t.or([t.number(), t.string()]).optional(),
    });

    // Holds a session_id fired by the bubble's openInScreen() just before
    // selectMenu() triggers a navigation. Consumed once in onWillStart.
    static _pendingSessionId = null;

    setup() {
        super.setup(...arguments);
        // Always open and never minimised in screen mode.
        this.state.chatOn = true;
        this.state.minimized = false;
        // Lets the inherited CY_AI:CATCH_ME_UP listener ignore this instance.
        this.isScreen = true;
        this.dialog = useService("dialog");

        onWillStart(async () => {
            await this.loadRecentSessions();
            // Restore session passed from the bubble via openInScreen().
            // Two paths: selectMenu (bus event stored in _pendingSessionId)
            // or doAction (action context cy_ai_session_id).
            const fromBus = ChatBotScreen._pendingSessionId;
            const fromCtx = this.props.action?.context?.cy_ai_session_id;
            const passedSessionId = fromBus || fromCtx;
            ChatBotScreen._pendingSessionId = null;  // consume immediately
            if (passedSessionId && passedSessionId !== this.state.session_id) {
                await this.loadSession(passedSessionId);
            }
        });

        // Hide the global floating bubble (ChatBot main_component) while this
        // screen is mounted, and restore it when the user navigates away.
        onMounted(() => this.env.bus.trigger("CY_AI:HIDE_BUBBLE"));
        onWillUnmount(() => this.env.bus.trigger("CY_AI:SHOW_BUBBLE"));
    }

    async loadRecentSessions() {
        try {
            const companyIds = this._getActiveCompanyIds();
            const sessions = await this.orm.call(
                'chatbot.history',
                'get_user_sessions',
                [companyIds]
            );
            this.state.sessions = sessions || [];
        } catch (e) {
            if (status(this) === "destroyed") {
                return;
            }
            console.error('Failed to load recent sessions:', e);
            this.state.sessions = [];
        }
    }

    async deleteSession(ev, session) {
        ev.stopPropagation();
        ev.preventDefault();
        try {
            const companyIds = this._getActiveCompanyIds();
            await this.orm.call('chatbot.history', 'delete_session', [session.session_id, companyIds]);
            this.state.sessions = this.state.sessions.filter((s) => s.session_id !== session.session_id);
            if (session.session_id === this.state.session_id) {
                // The open conversation no longer exists: start a fresh one so
                // the screen never shows a deleted transcript.
                await this.resetChat();
            }
        } catch (error) {
            console.error('Failed to delete session:', error);
        }
    }

    openRenameDialog(session) {
        this.dialog.add(SessionRenameDialog, {
            initialTitle: session.title || "",
            onSave: (title) => this.editSessionTitle(session, title),
        });
    }

    async editSessionTitle(session, newTitle) {
        try {
            await this.orm.call('chatbot.history', 'rename_session', [], {
                session_id: session.session_id,
                new_title: newTitle,
            });
            const sessionObj = this.state.sessions.find((s) => s.session_id === session.session_id);
            if (sessionObj) sessionObj.title = newTitle;
            if (session.session_id === this.state.session_id) {
                this.state.currentTitle = newTitle;
            }
        } catch (error) {
            console.error('Failed to edit session title:', error);
        }
    }

    async resetChat() {
        await super.resetChat(...arguments);
        await this.loadRecentSessions();
    }

    async newChat() {
        // No empty session is registered here: the first sent message creates
        // the Discuss chat and its history row, so "Recent Chats" only lists
        // conversations that actually exist.
        await super.resetChat(...arguments);
        await this.loadRecentSessions();
    }

    async handleSend() {
        await super.handleSend(...arguments);
        await this.loadRecentSessions();
    }
}

ChatBotScreen.template = "ChatBotScreen";
ChatBotScreen.components = { ...ChatBot.components, Dropdown, DropdownItem };

registry.category("actions").add("cyllo_ai.ChatBotScreen", ChatBotScreen);

// The bubble's openInScreen() triggers CY_AI:OPEN_SESSION on env.bus before
// calling selectMenu(). env.bus is an EventBus that also dispatches a native
// CustomEvent on the document with the same name — capture it here at module
// level so _pendingSessionId is set before onWillStart runs.
document.addEventListener("CY_AI:OPEN_SESSION", (ev) => {
    ChatBotScreen._pendingSessionId = ev.detail || null;
});
