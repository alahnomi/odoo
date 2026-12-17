/** @odoo-module **/
import { AccountMoveListController } from "@account/views/account_move_list/account_move_list_controller";
import { AccountMoveKanbanController } from "@account/views/account_move_kanban/account_move_kanban_controller";
import { View } from "@web/views/view";

AccountMoveListController.components={
   ...AccountMoveListController.components, View
}

AccountMoveKanbanController.components={
   ...AccountMoveKanbanController.components
}