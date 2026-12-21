/** @odoo-module **/

import { t } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { ActionDialog } from "@web/webclient/actions/action_dialog";

const cylloTitle = t.string().optional("Cyllo");

Dialog.propsSchema = { ...Dialog.propsSchema, title: cylloTitle };

ActionDialog.propsSchema = { ...ActionDialog.propsSchema, title: cylloTitle };
