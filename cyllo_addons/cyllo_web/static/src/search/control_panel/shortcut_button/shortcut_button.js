/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { fetchShortcuts, invalidateShortcutCache } from "@cyllo_web/core/commands/shortcuts";

import { proxy, useLayoutEffect } from "@odoo/owl";

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.menuService = useService("menu");
        this.orm = useService("orm");
        this.notificationService = useService("notification");
        this.shortcutState = proxy({ id: null, busy: false });
        this.shortcutRequestToken = 0;
        useLayoutEffect(
            (actionId, viewType) => {
                this.shortcutState.id = null;
                this.shortcutRequestToken++;
                if (actionId && this.showShortcutButton) {
                    this.loadShortcut(
                        actionId,
                        viewType,
                        this.shortcutRequestToken
                    );
                }
            },
            () => [this.env.config.actionId, this.env.config.viewType]
        );
    },

    get showShortcutButton() {
        return Boolean(
            this.env.config.actionId &&
                this.env.config.viewType !== "form" &&
                !this.env.inDialog
        );
    },

    get shortcutButtonLabel() {
        return this.shortcutState.id
            ? _t("Remove from Shortcuts")
            : _t("Add to Shortcuts");
    },

    async loadShortcut(actionId, viewType, token) {
        let shortcutId = null;
        try {
            // One shared request per session (see fetchShortcuts) instead of one
            // query for every screen that is opened.
            const shortcuts = await fetchShortcuts(this.orm, { maxAge: Infinity });
            const shortcut = shortcuts.find(
                (s) =>
                    s.action_id?.[0] === actionId &&
                    (s.view_type || false) === (viewType || false)
            );
            shortcutId = shortcut?.id || null;
        } catch {
            shortcutId = null;
        }
        if (
            this.shortcutRequestToken === token &&
            this.env.config.actionId === actionId &&
            (this.env.config.viewType || false) === (viewType || false)
        ) {
            this.shortcutState.id = shortcutId;
        }
    },

    getCurrentMenu() {
        const actionId = this.env.config.actionId;
        if (!actionId) {
            return null;
        }
        const currentApp = this.menuService.getCurrentApp();
        const matches = this.menuService
            .getAll()
            .filter((menu) => menu.actionID === actionId);
        if (!matches.length) {
            return null;
        }
        const inCurrentApp = matches.filter(
            (menu) => currentApp && menu.appID === currentApp.id
        );
        const candidates = inCurrentApp.length ? inCurrentApp : matches;
        return candidates.find((menu) => menu.id === currentApp?.id) || candidates[0];
    },

    async onClickShortcut() {
        if (this.shortcutState.busy || !this.showShortcutButton) {
            return;
        }
        const actionId = this.env.config.actionId;
        const viewType = this.env.config.viewType || false;
        const token = ++this.shortcutRequestToken;
        const stillOnSameView = () =>
            this.shortcutRequestToken === token &&
            this.env.config.actionId === actionId &&
            (this.env.config.viewType || false) === viewType;
        this.shortcutState.busy = true;
        try {
            if (this.shortcutState.id) {
                await this.orm.unlink("ir.ui.menu.shortcut", [this.shortcutState.id]);
                if (stillOnSameView()) {
                    this.shortcutState.id = null;
                }
                this.notificationService.add(_t("Removed from Shortcuts"), {
                    type: "success",
                });
            } else {
                const menu = this.getCurrentMenu();
                const name =
                    this.env.config.getDisplayName?.() ||
                    menu?.name ||
                    this.env.config.actionName ||
                    _t("Shortcut");
                const [shortcutId] = await this.orm.create("ir.ui.menu.shortcut", [
                    {
                        name,
                        menu_id: menu?.id || false,
                        action_id: actionId,
                        view_type: viewType,
                    },
                ]);
                if (stillOnSameView()) {
                    this.shortcutState.id = shortcutId;
                }
                this.notificationService.add(_t("Added to Shortcuts"), {
                    type: "success",
                });
            }
            invalidateShortcutCache();
        } catch {
            this.notificationService.add(_t("Could not update Shortcuts"), {
                type: "danger",
            });
            // The shared list may be out of date (e.g. changed in another tab).
            invalidateShortcutCache();
            if (stillOnSameView()) {
                this.loadShortcut(actionId, viewType, token);
            }
        } finally {
            this.shortcutState.busy = false;
        }
    },
});
