/** @odoo-module **/
import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { useModelWithSampleData } from "@web/model/model";
import {
    extractFieldsFromArchInfo,
    makeActiveField,
} from "@web/model/relational_model/utils";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

export class GanttController extends Component {
    static template = "cyllo_web.GanttView";
    static components = { Layout, CogMenu, SearchBar };
    props = useProps({
        ...standardViewProps,
        Model: t.function(),
        Renderer: t.function(),
        archInfo: t.object(),
    });

    setup() {
        this.rootRef = signal.ref();
        this.searchBarToggler = useSearchBarToggler();
        this.archInfo = this.props.archInfo;
        this.activeActions = this.archInfo.activeActions;
        this.firstLoad = true;
        this.model = proxy(
            useModelWithSampleData(this.props.Model, this.modelParams)
        );
    }

    get modelParams() {
        const { activeFields, fields } = extractFieldsFromArchInfo(
            this.archInfo,
            this.props.fields
        );
        // The Gantt view requires these fields even when they are not
        // explicitly declared in the view architecture.
        const requiredFields = [
            "name",
            this.archInfo.startDate,
            this.archInfo.endDate,
            this.archInfo.defaultGroup,
            this.archInfo.color,
        ];
        for (const fieldName of requiredFields) {
            if (fieldName && this.props.fields[fieldName] && !activeFields[fieldName]) {
                activeFields[fieldName] = makeActiveField();
            }
        }
        return {
            config: {
                resModel: this.props.resModel,
                fields,
                activeFields,
                openGroupsByDefault: true,
            },
            groupByInfo: this.archInfo.groupBy.fields,
            limit: this.props.limit,
            countLimit: this.archInfo.countLimit,
            defaultOrderBy: this.archInfo.defaultOrder,
        };
    }

    get display() {
        const { controlPanel } = this.props.display;
        if (!controlPanel) {
            return this.props.display;
        }
        return {
            ...this.props.display,
            controlPanel: {
                ...controlPanel,
                layoutActions: !this.nbSelected,
            },
        };
    }

    get nbSelected() {
        return this.model.root.selection.length;
    }

    createRecord() {
        return this.props.createRecord?.();
    }
}
