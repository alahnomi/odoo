/** @odoo-module **/

import { Message } from "@mail/core/common/message";
import { patch } from "@web/core/utils/patch";

patch(Message.prototype, {
    get isAlignedRight() {
        return Boolean(
            (this.env.inDiscussApp && !this.env.messageCard && this.message.isSelfAuthored) ||
                super.isAlignedRight
        );
    },
});
