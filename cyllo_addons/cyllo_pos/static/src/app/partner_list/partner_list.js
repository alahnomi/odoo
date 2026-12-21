import { patch } from "@web/core/utils/patch";
import { PartnerList } from "@point_of_sale/app/screens/partner_list/partner_list";
import { PosStore } from "@point_of_sale/app/services/pos_store";

/**
 * Split the text typed in the customer search box into the default values of
 * the new customer: digits (with + space - ( ) allowed) go to the phone,
 * anything else goes to the name.
 */
function getPartnerDefaultsFromSearch(query) {
    const text = (query || "").trim();
    if (!text) {
        return {};
    }
    const isPhone = /^[0-9]+$/.test(text.replace(/[+\s()-]/g, ""));
    return isPhone ? { default_phone: text } : { default_name: text };
}

patch(PosStore.prototype, {
    editPartnerContext(partner) {
        return { ...super.editPartnerContext(...arguments), ...(this.cyNewPartnerDefaults || {}) };
    },
});

patch(PartnerList.prototype, {
    /** Prefill the new customer form with the searched name or phone number. */
    async editPartner(p = false) {
        if (p) {
            return super.editPartner(...arguments);
        }
        this.pos.cyNewPartnerDefaults = getPartnerDefaultsFromSearch(this.state.query);
        try {
            return await super.editPartner(...arguments);
        } finally {
            this.pos.cyNewPartnerDefaults = null;
        }
    },
});
