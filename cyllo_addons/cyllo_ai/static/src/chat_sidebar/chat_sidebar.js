/** @odoo-module **/
import { Component, proxy, onMounted, onWillUnmount, onWillStart, signal, t, useProps } from "@odoo/owl";
// Owl 3 components have no render() method: render(component) re-renders.
import { onWillRender, render } from "@web/owl2/utils";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { SessionRenameDialog } from "./session_rename_dialog";

export class ChatSidebar extends Component {
    props = useProps({
        onClose: t.function().optional(),
        onSelect: t.function().optional(),
    });
    setup() {
        // services
        this.orm = useService('orm');
        this.dialog = useService('dialog');
        this.user = user;

        // ui state
        this.state = proxy({
            sessions: [],
            loading: true,
            closing: false,
        });

        // layout
        this.width = 300; // px
        this.gap = 0;
        this.root = signal.ref();

        // Track active company IDs for change detection
        this.lastActiveCompanyIds = this._getActiveCompanyIds();

        onWillStart(async () => {
            await this._loadSessions();
        });

        onMounted(() => {
            window.addEventListener('resize', this._onResize);
            const el = this.root?.();
            requestAnimationFrame(() => {
                el.classList.add("cy_ai_ready");
            });
        });
        onWillUnmount(() => {
            window.removeEventListener('resize', this._onResize);
        });

        onWillRender(() => {
            // Check if active company selection has changed
            const currentActiveIds = this._getActiveCompanyIds();
            if (!this._areCompanyIdsEqual(currentActiveIds, this.lastActiveCompanyIds)) {
                this.lastActiveCompanyIds = currentActiveIds;
                this._loadSessions();
            }
        });

        this.env.bus.addEventListener("LOAD_SIDEBAR", ({ detail }) => {
            this._loadSessions();
        });
    }

    // Helper to get active company IDs
    _getActiveCompanyIds() {
        return user.activeCompanies?.map((company) => company.id) || [];
    }

    // Helper to compare two arrays of company IDs
    _areCompanyIdsEqual(arr1, arr2) {
        if (arr1.length !== arr2.length) return false;
        const sorted1 = [...arr1].sort((a, b) => a - b);
        const sorted2 = [...arr2].sort((a, b) => a - b);
        return sorted1.every((val, index) => val === sorted2[index]);
    }

    async _loadSessions() {
        this.state.loading = true;

        try {
            const companyIds = this._getActiveCompanyIds();
            // Simple backend call - let Python do the work
            const sessions = await this.orm.call(
                'chatbot.history',
                'get_user_sessions',
                [companyIds]
            );

            this.state.sessions = sessions;

        } catch (e) {
            console.error('Failed to load chat sessions:', e);
            this.state.sessions = [];
        } finally {
            this.state.loading = false;
        }
    }
    async deleteSession(ev, session) {
        ev.stopPropagation();
        ev.preventDefault();  // Prevent any default behavior

        try {
            const companyIds = this._getActiveCompanyIds();

            // Call the backend to delete the session
            await this.orm.call(
                'chatbot.history',
                'delete_session',
                [session.session_id, companyIds]  // Pass company_ids for proper deletion
            );

            // Update the UI by removing the deleted session
            this.state.sessions = this.state.sessions.filter(
                (s) => s.session_id !== session.session_id
            );

        } catch (error) {
            console.error('Failed to delete session:', error);
            // Optionally show an error message to the user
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
            // Call the backend to rename the session
            await this.orm.call(
                'chatbot.history',
                'rename_session',
                [], // Positional args (empty)
                {   // Keyword args (explicit names)
                    session_id: session.session_id,
                    new_title: newTitle
                }
            );

            // Update the title in the UI
            const sessionObj = this.state.sessions.find(s => s.session_id === session.session_id);
            if (sessionObj) {
                sessionObj.title = newTitle;
            }
        } catch (error) {
            console.error('Failed to edited session title:', error);
        }
    }

    selectSession(s) {
        if (this.props && typeof this.props.onSelect === 'function') {
            this.props.onSelect(s);
        }
    }

    chatSideBarClose() {
        this.state.closing = true

        setTimeout(() => {
            this.props.onClose?.();  // notify parent AFTER animation
        }, 200);
    }
    _onResize = () => {
        render(this);
    }
}

ChatSidebar.template = "ChatSidebar";
ChatSidebar.components = { Dropdown, DropdownItem };
