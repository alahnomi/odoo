/** @odoo-module **/
/**
 * Properties panel for the gear / 3-dots menu of the current view.
 *
 * The entries come from the bindings of the model (ir.actions.report for
 * Print, ir.actions.server / act_window for the rest) plus the built-in
 * Duplicate and Delete items, which are view arch attributes rather than
 * bindings. Each lever is a different kind of change, so the panel is explicit
 * about which one the user is pulling:
 *
 *  - groups  : restricts the action to groups. Per user, preferred.
 *  - binding : drops the binding, which removes the entry for everyone on the
 *              whole model, not only on this view.
 *  - arch    : duplicate="false" / delete="false" on the view root, saved
 *              through the regular Studio arch path.
 *
 * Everything Studio hides is journalled in cyllo.studio.cog.override so a
 * module update that restores a binding can be re-applied.
 */
import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import {
    MultiSelectDropDown
} from "@cyllo_studio/js/view_editor/dropdown/multi_select_dropdown/multi_select_dropdown";
import {
    CylloStudioDropdown
} from "@cyllo_studio/js/view_editor/dropdown/CylloStudioDropdown";

export class CogMenuProperties extends Component {
    static template = "cyllo_studio.CogMenuProperties";
    static components = { MultiSelectDropDown, CylloStudioDropdown };
    props = useProps();

    setup() {
        this.rpc = rpc;
        this.notification = useService("notification");
        this.state = proxy({
            loading: true,
            entries: [],
            static: { duplicate: true, delete: true },
            allGroups: {},
            busyId: null,
            adding: false,
            newAction: { name: "", type: "object", method: "", code: "" },
        });
        onWillStart(async () => {
            await Promise.all([this.loadEntries(), this.loadAllGroups()]);
            this.state.loading = false;
        });
    }

    get model() {
        return this.props.model || this.props.viewDetails?.model || "";
    }

    get viewType() {
        return this.props.viewType || this.props.viewDetails?.viewType || "";
    }

    get printEntries() {
        return this.state.entries.filter((entry) => entry.kind === "print");
    }

    get actionEntries() {
        return this.state.entries.filter((entry) => entry.kind === "action");
    }

    get actionTypeOptions() {
        return [
            { value: "object", label: _t("Call a model method") },
            { value: "code", label: _t("Run Python code") },
        ];
    }

    async loadEntries() {
        const result = await this.rpc("/cyllo_studio/cog/entries", {
            model: this.model,
            view_type: this.viewType,
            view_id: this.props.viewDetails?.viewId,
        });
        this.state.entries = result.entries || [];
        this.state.static = result.static || { duplicate: true, delete: true };
    }

    async loadAllGroups() {
        const groups = await this.rpc("/web/dataset/call_kw/res.groups/search_read", {
            model: "res.groups",
            method: "search_read",
            args: [[], ["id", "full_name"]],
            kwargs: { limit: 0 },
        });
        this.state.allGroups = Object.fromEntries(
            groups.map((group) => [String(group.id), group.full_name])
        );
    }

    entryKey(entry) {
        return `${entry.action_model}-${entry.id}`;
    }

    selectedGroups(entry) {
        return (entry.group_ids || []).map((group) => String(group.id));
    }

    /** True while an entry is being saved, to disable its controls. */
    isBusy(entry) {
        return this.state.busyId === this.entryKey(entry);
    }

    async _withEntry(entry, run, failureMessage) {
        this.state.busyId = this.entryKey(entry);
        try {
            await run();
        } catch (error) {
            this.notification.add(
                error?.data?.message || failureMessage,
                { type: "danger" }
            );
        } finally {
            this.state.busyId = null;
        }
    }

    /** Restrict an entry to groups (the preferred way to hide it). */
    async updateGroups(entry, selected) {
        await this._withEntry(entry, async () => {
            await this.rpc("/cyllo_studio/cog/entry/groups", {
                action_model: entry.action_model,
                action_id: entry.id,
                model: this.model,
                group_ids: selected.map((id) => parseInt(id, 10)),
            });
            await this.loadEntries();
        }, _t("The groups could not be saved."));
    }

    /** Hide an entry for everyone by removing its binding. */
    async toggleBinding(entry, ev) {
        const hidden = !ev.target.checked;
        await this._withEntry(entry, async () => {
            await this.rpc("/cyllo_studio/cog/entry/binding", {
                action_model: entry.action_model,
                action_id: entry.id,
                model: this.model,
                hidden,
            });
            await this.loadEntries();
        }, _t("The entry could not be updated."));
    }

    /** Undo whatever Studio did to a hidden entry. */
    async restoreEntry(entry) {
        await this._withEntry(entry, async () => {
            if (entry.hidden_by === "binding") {
                await this.rpc("/cyllo_studio/cog/entry/binding", {
                    action_model: entry.action_model,
                    action_id: entry.id,
                    model: this.model,
                    hidden: false,
                });
            } else {
                await this.rpc("/cyllo_studio/cog/entry/groups", {
                    action_model: entry.action_model,
                    action_id: entry.id,
                    model: this.model,
                    group_ids: [],
                });
            }
            await this.loadEntries();
        }, _t("The entry could not be restored."));
    }

    /** Duplicate / Delete are view arch attributes, not bindings. */
    async toggleStatic(attr, ev) {
        const enabled = ev.target.checked;
        try {
            await this.rpc("/cyllo_studio/cog/static", {
                model: this.model,
                view_type: this.viewType,
                view_id: this.props.viewDetails?.viewId,
                attr,
                enabled,
            });
            this.state.static[attr] = enabled;
        } catch (error) {
            ev.target.checked = !enabled;
            this.notification.add(
                error?.data?.message || _t("The entry could not be updated."),
                { type: "danger" }
            );
        }
    }

    async addAction() {
        const { name, type, method, code } = this.state.newAction;
        if (!name.trim()) {
            this.notification.add(_t("Give the action a name."), { type: "warning" });
            return;
        }
        try {
            await this.rpc("/cyllo_studio/cog/add_action", {
                model: this.model,
                name,
                action_type: type,
                method,
                code,
                view_types: "list,form",
            });
            this.state.newAction = { name: "", type: "object", method: "", code: "" };
            this.state.adding = false;
            await this.loadEntries();
            this.notification.add(_t("Exit Studio to see the new entry."), {
                title: _t("Action created"),
                type: "success",
            });
        } catch (error) {
            this.notification.add(
                error?.data?.message || _t("The action could not be created."),
                { type: "danger" }
            );
        }
    }
}
