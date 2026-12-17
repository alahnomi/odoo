/** @odoo-module **/
import { registry } from "@web/core/registry";
import { exprToBoolean } from "@web/core/utils/strings";
import { visitXML } from "@web/core/utils/xml";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { stringToOrderBy } from "@web/search/utils/order_by";
import { Field } from "@web/views/fields/field";
import { getActiveActions } from "@web/views/utils";
import { Widget } from "@web/views/widgets/widget";

import { GanttController } from "./gantt_controller";
import { GanttRenderer } from "./gantt_renderer";

export class GanttArchParser {
    parse(xmlDoc, relatedModels, modelName) {
        const fieldNodes = {};
        const widgetNodes = {};
        const fieldNextIds = {};
        let widgetNextId = 0;
        const groupBy = {
            buttons: {},
            fields: {},
        };
        const defaultOrder = stringToOrderBy(xmlDoc.getAttribute("default_order"));
        const jsClass = xmlDoc.getAttribute("js_class");
        const startDate =
            xmlDoc.getAttribute("date_start") || xmlDoc.getAttribute("start_date");
        const endDate =
            xmlDoc.getAttribute("date_stop") || xmlDoc.getAttribute("end_date");
        const color = xmlDoc.getAttribute("color");
        const defaultGroup =
            xmlDoc.getAttribute("default_group_by") || xmlDoc.getAttribute("group_by");
        const isLocked = exprToBoolean(xmlDoc.getAttribute("is_locked"), false);
        const showAllData = exprToBoolean(xmlDoc.getAttribute("show_all"), false);
        const activeActions = getActiveActions(xmlDoc);
        activeActions.archiveGroup = exprToBoolean(xmlDoc.getAttribute("archivable"), true);
        activeActions.createGroup = exprToBoolean(xmlDoc.getAttribute("group_create"), true);
        activeActions.deleteGroup = exprToBoolean(xmlDoc.getAttribute("group_delete"), true);
        activeActions.editGroup = exprToBoolean(xmlDoc.getAttribute("group_edit"), true);
        activeActions.quickCreate =
            activeActions.create && exprToBoolean(xmlDoc.getAttribute("quick_create"), true);

        visitXML(xmlDoc, (node) => {
            if (node.tagName === "templates") {
                // The templates node only contains the definition of the
                // popover template: its content is not part of the view.
                return false;
            }
            if (node.tagName === "field") {
                const fieldInfo = Field.parseFieldNode(
                    node,
                    relatedModels,
                    modelName,
                    "gantt",
                    jsClass
                );
                if (!(fieldInfo.name in fieldNextIds)) {
                    fieldNextIds[fieldInfo.name] = 0;
                }
                const fieldId = `${fieldInfo.name}_${fieldNextIds[fieldInfo.name]++}`;
                fieldNodes[fieldId] = fieldInfo;
                node.setAttribute("field_id", fieldId);
            } else if (node.tagName === "div" && node.classList.contains("oe_chatter")) {
                return false;
            } else if (node.tagName === "widget") {
                const widgetInfo = Widget.parseWidgetNode(node);
                const widgetId = `widget_${++widgetNextId}`;
                widgetNodes[widgetId] = widgetInfo;
                node.setAttribute("widget_id", widgetId);
            }
        });

        return {
            fieldNodes,
            widgetNodes,
            groupBy,
            defaultOrder,
            activeActions,
            startDate,
            endDate,
            color,
            defaultGroup,
            isLocked,
            showAllData,
            modelName,
            relatedModels,
        };
    }
}

export const ganttView = {
    type: "gantt",
    display_name: "Gantt",
    icon: "ri-timeline-view",
    multiRecord: true,
    Controller: GanttController,
    Renderer: GanttRenderer,
    Model: RelationalModel,
    ArchParser: GanttArchParser,
    buttonTemplate: "web.ListView.Buttons",
    props: (genericProps, view) => {
        const { arch, relatedModels, resModel } = genericProps;
        const archInfo = new view.ArchParser().parse(arch, relatedModels, resModel);
        return {
            ...genericProps,
            Model: view.Model,
            Renderer: view.Renderer,
            archInfo,
        };
    },
};

registry.category("views").add("gantt", ganttView);
