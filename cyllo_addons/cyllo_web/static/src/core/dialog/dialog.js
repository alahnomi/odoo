/** @odoo-module **/

import { t } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { ActionDialog } from "@web/webclient/actions/action_dialog";

// Dialog props are declared with a schema since Odoo 20 (no more defaultProps).
const cylloTitle = t.string().optional("Cyllo");

Dialog.propsSchema = { ...Dialog.propsSchema, title: cylloTitle };

ActionDialog.propsSchema = { ...ActionDialog.propsSchema, title: cylloTitle };
