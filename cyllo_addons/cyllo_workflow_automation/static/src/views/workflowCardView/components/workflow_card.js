/** @odoo-module */
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Component, onWillStart, onWillUpdateProps, useListener, proxy, signal, useProps } from "@odoo/owl";
import { RenameAutomationDialog } from "../../../js/components/renameAutomationDialog/renameAutomationDialog";
import { imageUrl } from "@web/core/utils/urls";
import { fileTypeMagicWordMap } from "@web/views/fields/image/image_field";


function getImageSrcFromRecordInfo(record, model, field, idOrIds) {
    const id = (Array.isArray(idOrIds) ? idOrIds[0] : idOrIds) || null;
    const isCurrentRecord = record.resModel === model && (record.resId === id || (!record.resId && !id));
    const fieldVal = record.data[field];
    if (isCurrentRecord && fieldVal && !/^\d+(\.\d*)? [^0-9]+$/.test(fieldVal)) {
        return `data:image/${fileTypeMagicWordMap[fieldVal[0]]};base64,${fieldVal}`;
    }
    const unique = isCurrentRecord && record.data.write_date;
    return imageUrl(model, id, field, { unique });
}

export class WorkflowCard extends Component {
    props = useProps();
    setup() {
        this.state = proxy({
            img: "",
            icon: "",
            modelName: "",
            triggerName: "",
            // Track in-progress toggle to prevent double-clicks firing twice.
            toggling: false,
            active: true,
            menuOpen: false,
        });
        this.action = useService('action')
        this.orm = useService("orm");
        this.dialogService = useService('dialog')
        this.notification = useService('notification')
        this.moreRef = signal.ref()

        const syncActiveState = (props) => {
            const active = props?.value?.data?.active;
            this.state.active = active !== false;
        };
        syncActiveState(this.props);

        onWillStart(async () => {
            // 1. Resolve function icon and trigger name
            const func = this.props.value?.data?.function_id;
            const funcId = Array.isArray(func)
                ? func[0]
                : (func && typeof func === 'object' && func.id ? func.id : (typeof func === 'number' ? func : null));
            if (typeof funcId === "number" && Number.isInteger(funcId) && funcId > 0) {
                try {
                    const res = await this.orm.read('work.function', [funcId], ['name', 'icon']);
                    if (res?.[0]) {
                        this.state.icon = res[0].icon || "";
                        if (!this.state.triggerName) {
                            this.state.triggerName = res[0].name || "";
                        }
                    }
                } catch (e) {
                    console.warn("Failed to read function icon/name:", e);
                }
            }

            // 2. Resolve model name if missing or only partially loaded
            if (!this.modelName) {
                const modelVal = this.WorkflowCard?.model_id;
                const mId = Array.isArray(modelVal)
                    ? modelVal[0]
                    : (modelVal && typeof modelVal === 'object' && modelVal.id ? modelVal.id : (typeof modelVal === 'number' ? modelVal : null));

                if (mId && Number.isInteger(mId) && mId > 0) {
                    try {
                        const mRes = await this.orm.read('ir.model', [mId], ['name', 'display_name']);
                        if (mRes?.[0]) {
                            this.state.modelName = mRes[0].display_name || mRes[0].name || "";
                        }
                    } catch (e) {
                        console.warn("Failed to read ir.model name:", e);
                    }
                }
            }

            // 3. Fallback: inspect flow_data on work.auto if modelName is still unresolved
            if (!this.modelName && this.recordId) {
                try {
                    const autoRes = await this.orm.read('work.auto', [this.recordId], ['model_id', 'flow_data']);
                    if (autoRes?.[0]) {
                        const autoRec = autoRes[0];
                        if (autoRec.model_id) {
                            this.state.modelName = Array.isArray(autoRec.model_id)
                                ? autoRec.model_id[1]
                                : (autoRec.model_id.display_name || autoRec.model_id.name || "");
                        } else if (autoRec.flow_data) {
                            const homeData = autoRec.flow_data?.drawflow?.Home?.data || {};
                            for (const node of Object.values(homeData)) {
                                if (node?.data?.type === 'model' || node?.name === 'model') {
                                    const mId = node?.data?.model?.[0] || node?.data?.primary_model_id;
                                    if (mId && Number.isInteger(Number(mId)) && Number(mId) > 0) {
                                        const [irModel] = await this.orm.read('ir.model', [Number(mId)], ['name', 'display_name']);
                                        if (irModel) {
                                            this.state.modelName = irModel.display_name || irModel.name || "";
                                            // Auto-repair model_id on the record in DB
                                            this.orm.write('work.auto', [this.recordId], { model_id: Number(mId) }).catch(() => {});
                                            break;
                                        }
                                    } else if (node?.data?.primary_model_name) {
                                        this.state.modelName = node.data.primary_model_name;
                                        break;
                                    }
                                }
                            }
                        }
                    }
                } catch (e) {
                    console.warn("Failed to inspect work.auto for model info:", e);
                }
            }
        });
        onWillUpdateProps((nextProps) => {
            syncActiveState(nextProps);
        });
        useListener(document, "click", this.onDocumentClick.bind(this), { capture: true });
    }

    get Image() {
        const {
            value: record,
            model
        } = this.props
        return getImageSrcFromRecordInfo(record, model, "image_1920", this.recordId)
    }

    get WorkflowCard() {
        return this.props.value?.data || {};
    }

    get recordId() {
        return this.props.value?.resId
            || this.props.value?.evalContext?.id
            || this.WorkflowCard.id;
    }

    get triggerNames() {
        const rawTriggers = this.WorkflowCard?.trigger_function_ids;
        let list = [];
        if (rawTriggers) {
            if (Array.isArray(rawTriggers)) {
                list = rawTriggers;
            } else if (Array.isArray(rawTriggers.records)) {
                list = rawTriggers.records;
            } else if (rawTriggers.records && typeof rawTriggers.records === "object") {
                list = Object.values(rawTriggers.records);
            } else if (typeof rawTriggers === "object" && typeof rawTriggers[Symbol.iterator] === "function") {
                list = Array.from(rawTriggers);
            }
        }

        const names = list.map((item) => {
            if (Array.isArray(item)) {
                return item[1];
            }
            if (item && typeof item === "object") {
                return (
                    item.display_name ||
                    item.displayName ||
                    item.data?.display_name ||
                    item.data?.name ||
                    item.name ||
                    ""
                );
            }
            if (typeof item === "string") {
                return item;
            }
            return "";
        }).filter(Boolean);

        if (names.length) {
            return names;
        }

        // Fallback to function_id if trigger_function_ids didn't yield any names
        const func = this.WorkflowCard?.function_id;
        if (Array.isArray(func) && func[1]) {
            return [func[1]];
        }
        if (func && typeof func === "object") {
            const name = (
                func.display_name ||
                func.displayName ||
                func.data?.display_name ||
                func.data?.name ||
                func.name ||
                ""
            );
            if (name) {
                return [name];
            }
        }
        if (typeof func === "string" && func) {
            return [func];
        }

        if (this.state.triggerName) {
            return [this.state.triggerName];
        }

        return [];
    }

    get modelName() {
        const model = this.WorkflowCard?.model_id;
        if (Array.isArray(model)) {
            return model[1] || "";
        }
        if (model && typeof model === "object") {
            const name = (
                model.display_name ||
                model.displayName ||
                model.data?.display_name ||
                model.data?.name ||
                model.name ||
                ""
            );
            if (name) return name;
        }
        if (typeof model === "string") {
            return model;
        }
        if (this.state.modelName) {
            return this.state.modelName;
        }
        return "";
    }

    get validRecordIds() {
        const recordId = this.recordId;
        if (typeof recordId === "number" && Number.isInteger(recordId) && recordId > 0) {
            return [recordId];
        }
        if (typeof recordId === "string" && /^\d+$/.test(recordId)) {
            const parsedId = Number.parseInt(recordId, 10);
            if (parsedId > 0) {
                return [parsedId];
            }
        }
        return [];
    }

    async openView() {
        this.closeMenu();
        if (this.props.model == "work.auto") {
            this.action.doAction({
                target: "current",
                tag: "automation_view",
                type: "ir.actions.client",
                context: {
                    rec_id: this.recordId
                }
            })
        }
    }

    get isActive() {
        return this.state.active;
    }

    get isReusable() {
        return this.WorkflowCard.is_reusable === true;
    }

    toggleMenu(ev) {
        ev.stopPropagation();
        this.state.menuOpen = !this.state.menuOpen;
    }

    closeMenu() {
        this.state.menuOpen = false;
    }

    async onClickRename() {
        this.closeMenu();
        const currentName = this.WorkflowCard.name || "";
        this.dialogService.add(RenameAutomationDialog, {
            title: _t("Rename Automation"),
            initialName: currentName,
            onConfirm: async (trimmedName) => {
                if (!trimmedName || trimmedName === currentName) {
                    return;
                }
                const recordIds = this.validRecordIds;
                if (!recordIds.length) {
                    return;
                }
                try {
                    await this.orm.write("work.auto", recordIds, { name: trimmedName });
                    this.notification.add(_t("Workflow renamed."));
                    await this._reloadList();
                } catch (error) {
                    this.notification.add(
                        error?.message || _t("Unable to rename the workflow."),
                        { type: "danger" }
                    );
                    throw error;
                }
            },
        });
    }

    onDocumentClick(ev) {
        if (!this.state.menuOpen) {
            return;
        }
        if (this.moreRef?.()?.contains(ev.target)) {
            return;
        }
        this.closeMenu();
    }

    async _reloadList() {
        try {
            await this.action.doAction('soft_reload');
        } catch (e) {
            const model = this.props.value?.model;
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "work.auto",
                views: [[false, "workflowCard"], [false, "list"], [false, "form"]],
                target: "main",
                name: "Workflow Automation",
                context: {
                    ...(model?.config?.context || {}),
                    active_test: false,
                },
            });
        }
    }

    async _doToggleActive(newActive) {
        if (this.state.toggling) return;
        this.state.toggling = true;
        this.closeMenu();
        const previousActive = this.state.active;
        this.state.active = newActive;
        const recordIds = this.validRecordIds;
        if (!recordIds.length) return;
        try {
            await this.orm.write('work.auto', recordIds, {
                active: newActive,
            }, {
                context: { active_test: false },
            });
            await this._reloadList();
            if (newActive) {
                this.notification.add(_t("Workflow activated."));
            } else {
                this.notification.add(_t("Workflow deactivated."));
            }
        } catch (error) {
            this.state.active = previousActive;
            this.notification.add(
                error?.message || _t("Unable to update the workflow status."),
                { type: "danger" }
            );
            throw error;
        } finally {
            this.state.toggling = false;
        }
    }

    async toggleActive(ev) {
        ev?.stopPropagation?.();

        if (this.state.toggling) return;

        const newActive = !this.isActive;

        if (!newActive && this.isReusable) {
            let dependents = [];
            const recordIds = this.validRecordIds;
            if (recordIds.length) {
                try {
                    dependents = await this.orm.call(
                        'work.auto', 'get_dependents', [recordIds]
                    );
                } catch (e) {
                    console.warn('get_dependents RPC failed:', e);
                }
            }

            if (dependents && dependents.length > 0) {
                const nameList = dependents
                    .map((d, i) => `${i + 1}. ${d.name}`)
                    .join('\n');

                this.dialogService.add(ConfirmationDialog, {
                    title: _t("Cannot Deactivate — Workflow In Use"),
                    body: _t(
                        "This reusable automation is currently used by %s active workflow(s):\n\n%s\n\n" +
                        "Please remove or disconnect the 'Reuse Automation' node(s) in those workflows before deactivating this automation.",
                        dependents.length,
                        nameList
                    ),
                    confirmLabel: _t("OK, Got it"),
                });
                return;
            }
        }

        await this._doToggleActive(newActive);
    }

    onClickDelete() {
        this.closeMenu();
        this.dialogService.add(ConfirmationDialog, {
            body: _t("Do you really want to Delete the record?"),
            confirm: (async () => {
                const recordIds = this.validRecordIds;
                if (!recordIds.length) {
                    return;
                }
                const domain = [['id', '!=', recordIds[0]]];
                this.action.doAction({
                    type: "ir.actions.act_window",
                    res_model: "work.auto",
                    views: [[false, "workflowCard"], [false, "list"], [false, "form"]],
                    target: "main",
                    name: "Workflow Automation",
                    domain,
                    context: { delete_node_id: recordIds[0] }
                })
                await this.orm.unlink("work.auto", recordIds)
            }),
        });
    }
}

WorkflowCard.template = `WorkflowCard`;
