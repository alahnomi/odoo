import { patch } from "@web/core/utils/patch";

import { ProductCatalogKanbanModel } from "@product/product_catalog/kanban_model";
import { ProductCatalogKanbanRecord } from "@product/product_catalog/kanban_record";


patch(ProductCatalogKanbanModel.prototype, {
    _getOrderLinesInfoParams(params, productIds) {
        const res = super._getOrderLinesInfoParams(params, productIds);
        const taskId = params.context?.default_project_task_product_id;
        return taskId ? { ...res, project_task_id: taskId } : res;
    },
});

patch(ProductCatalogKanbanRecord.prototype, {
    _getUpdateQuantityAndGetPriceParams() {
        const res = super._getUpdateQuantityAndGetPriceParams();
        const taskId = this.props.record.context?.default_project_task_product_id;
        return taskId ? { ...res, project_task_id: taskId } : res;
    },
});
