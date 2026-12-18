/** @odoo-module **/

/**
 * ActivityDialog Component
 *
 * Opens a dialog to display activity records for a specific model.
 * If there are no activity records, shows a warning notification.
 */
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { Component, onMounted, proxy, useProps } from "@odoo/owl";
import { useService, useOwnedDialogs } from "@web/core/utils/hooks";
import { Record } from "@web/model/record";
import { CylloActivityRecord } from "./cyllo_activity_record";
import { DisplayNotification } from "@cyllo_studio/js/utils/display_notification";
import { ActivityPopover } from "./cyllo_activity_popover_dailog";
import { rpc } from "@web/core/network/rpc";


export class ActivityDialog extends Component {
    props = useProps();
	setup() {
        this.rpc = rpc;
        this.action = useService("action");
        this.dialogService = useService("dialog");
        this.addDialog = useOwnedDialogs();

        onMounted(() => {
            // Records render inline in the aside bar (see template). Only the
            // empty case still needs a notification.
            if (!this.props.records?.length) {
                return DisplayNotification(this, {
                    message: 'No Activity Records !!',
                    type: 'warning',
                    sticky: false,
                });
            }
        });
    }
}

ActivityDialog.components = {
	Dialog,
	Record,
	CylloActivityRecord,
	ActivityPopover
};
ActivityDialog.template = "cyllo_studio.CylloActivityDialog";

// Published for the EAGER studio bundle to pick up at render time.
// This module lives in web.assets_backend_lazy (it extends mail's lazy activity
// view), so studio_wrapper -- which is eager -- must not import it statically:
// that edge is what left modules parked when the lazy bundle had not arrived yet.
registry.category("cyllo_studio.lazy_components").add("ActivityDialog", ActivityDialog);
