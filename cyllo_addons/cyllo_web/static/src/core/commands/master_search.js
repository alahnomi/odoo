/** @odoo-module **/

import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

const commandCategoryRegistry = registry.category("command_categories");
const commandSetupRegistry = registry.category("command_setup");
const commandProviderRegistry = registry.category("command_provider");

commandCategoryRegistry.add(
    "master_search_results",
    { name: _t("Master Search"), namespace: "#" },
    { sequence: 20 }
);

commandSetupRegistry.add(
    "#",
    {
        debounceDelay: 200,
        emptyMessage: _t("No record found"),
        name: _t("records"),
        placeholder: _t("Search for a record..."),
    },
    { force: true }
);

function masterSearchItemName(item) {
    const name = item.name;
    if (name && typeof name === "object") {
        const value = name.en_US || Object.values(name).find(Boolean);
        return value == null ? "" : String(value);
    }
    return name == null ? "" : String(name);
}

function openRecord(env, item) {
    env.services.action.doAction({
        type: "ir.actions.act_window",
        res_model: item.model,
        res_id: item.id,
        target: "current",
        views: [[false, "form"]],
    });
}

function openModel(env, model) {
    env.services.action.doAction({
        type: "ir.actions.act_window",
        res_model: model.model,
        name: model.name,
        target: "current",
        view_mode: "list,form",
        views: [[false, "list"], [false, "form"]],
    });
}

function addModelCommand(env) {
    return {
        action() {
            env.services.action.doAction({
                res_model: "ir.model",
                name: _t("Models"),
                target: "current",
                type: "ir.actions.act_window",
                view_mode: "list,form",
                views: [[false, "list"], [false, "form"]],
            });
        },
        category: "master_search_results",
        name: _t("Add a model to master search"),
    };
}

commandProviderRegistry.add(
    "master_search",
    {
        namespace: "#",
        async provide(options) {
            // Odoo 20 runs providers inside the palette scope without an `env`
            // argument: grab the services synchronously, before any await.
            const env = { services: { action: useService("action"), orm: useService("orm") } };
            const result = [addModelCommand(env)];
            const companyIds = user.activeCompanies.map((company) => company.id);

            if (options.searchValue) {
                const groups = await rpc("/cy/master/search", {
                    query: options.searchValue,
                    page: 1,
                    company_ids: companyIds,
                })
                    .then(([data]) => data)
                    .catch(() => []);
                for (const group of groups) {
                    for (const item of group) {
                        if (!item.isChild) {
                            continue;
                        }
                        result.push({
                            action: () => openRecord(env, item),
                            category: "master_search_results",
                            name: masterSearchItemName(item),
                        });
                    }
                }
                return result;
            }

            const models = await env.services.orm
                .searchRead(
                    "ir.model",
                    [["master_search", "=", true]],
                    ["name", "model"],
                    { limit: 3, order: "id desc" }
                )
                .catch(() => []);
            const perModelRecords = await Promise.all(
                models.map((model) =>
                    env.services.orm
                        .searchRead(model.model, [], ["display_name"], {
                            limit: 5,
                            order: "id desc",
                        })
                        .catch(() => [])
                )
            );
            models.forEach((model, index) => {
                const records = perModelRecords[index];
                if (!records.length) {
                    return;
                }
                result.push({
                    action: () => openModel(env, model),
                    category: "master_search_results",
                    name: model.name,
                });
                for (const record of records) {
                    result.push({
                        action: () => openRecord(env, { model: model.model, id: record.id }),
                        category: "master_search_results",
                        name: record.display_name,
                    });
                }
            });
            return result;
        },
    },
    { force: true }
);
