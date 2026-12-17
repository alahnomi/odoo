/** @odoo-module **/

import {
    Component,
    onWillStart,
    onWillUpdateProps,
    proxy,
    t,
    useProps,
} from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// How many partners to list inline before the rest are only reachable through
// "Search More...". Deliberately larger than web's RecordAutocomplete
// SEARCH_LIMIT (7): there the list is a preview under a text input, here it IS
// the way you pick, so it should cover the whole ledger in the normal case.
const INLINE_LIMIT = 80;

/**
 * Partner filter for the accounting reports, shaped like the Journals /
 * Accounts filters next to it: one grey dropdown button, one tickable row per
 * partner, and a "Search More..." entry that opens the full partner search
 * dialog for anything past INLINE_LIMIT.
 *
 * Replaces the MultiRecordSelector that used to sit here - a bare autocomplete
 * input with tag chips, which neither matched the surrounding filter buttons
 * nor let you see what was selectable without typing.
 *
 * Self-contained on purpose: it loads its own list from `domain`, so the four
 * reports that use it (Partner Ledger, Bank Book, Cash Book, Aged Receivable)
 * keep working through the same three members they already expose -
 * selectedPartnerIds / partnerFilterDomain / addPartner.
 */
export class PartnerFilter extends Component {
    static template = "cyllo_accounting.PartnerFilter";
    static components = { Dropdown, DropdownItem };
    props = useProps({
        resIds: t.array(),
        update: t.function(),
        domain: t.array().optional([]),
    });
    

    setup() {
        this.orm = useService("orm");
        this.addDialog = useOwnedDialogs();
        this.state = proxy({ partners: [], hasMore: false });
        onWillStart(() => this.loadPartners(this.props));
        onWillUpdateProps((nextProps) => {
            // The domain is rebuilt from the report's own data (the partners
            // that actually appear in it), so it changes whenever the period
            // or company filters do.
            if (JSON.stringify(nextProps.domain) !== JSON.stringify(this.props.domain)) {
                return this.loadPartners(nextProps);
            }
        });
    }

    async loadPartners(props) {
        // No `order` on purpose: display_name is a non-stored compute on
        // res.partner, so ordering by it raises "Cannot convert
        // res.partner.display_name to SQL because it is not stored". The
        // model's own _order ("complete_name ASC, id DESC") is already
        // alphabetical and stored/indexed, so the limit still cuts a sensible
        // page; the fetched page is then sorted locale-aware for display.
        const records = await this.orm.searchRead(
            "res.partner",
            props.domain || [],
            ["display_name"],
            { limit: INLINE_LIMIT + 1 }
        );
        this.state.hasMore = records.length > INLINE_LIMIT;
        this.state.partners = records
            .slice(0, INLINE_LIMIT)
            .sort((a, b) => (a.display_name || "").localeCompare(b.display_name || ""));
    }

    isSelected(partnerId) {
        return this.props.resIds.includes(partnerId);
    }

    toggle(partnerId) {
        this.props.update(
            this.isSelected(partnerId)
                ? this.props.resIds.filter((id) => id !== partnerId)
                : [...this.props.resIds, partnerId]
        );
    }

    clearSelection() {
        this.props.update([]);
    }

    onSearchMore() {
        const SelectCreateDialog = registry.category("dialogs").get("select_create");
        this.addDialog(SelectCreateDialog, {
            title: _t("Search: Partners"),
            resModel: "res.partner",
            domain: this.props.domain || [],
            noCreate: true,
            multiSelect: true,
            onSelected: (resIds) => {
                const ids = Array.isArray(resIds) ? resIds : [resIds];
                // Union, not replace: picking in the dialog adds to whatever is
                // already ticked in the list.
                this.props.update([...new Set([...this.props.resIds, ...ids])]);
            },
        });
    }
}
