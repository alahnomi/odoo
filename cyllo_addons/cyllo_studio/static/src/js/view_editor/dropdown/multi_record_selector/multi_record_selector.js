/** @odoo-module **/
import { onWillStart, onWillUpdateProps, useProps } from "@odoo/owl";
import { BadgeTag } from "@web/core/tags_list/badge_tag";
import { TagsList } from "@web/core/tags_list/tags_list";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { isId } from "@web/core/tree_editor/utils";
import { imageUrl } from "@web/core/utils/urls";
import { useTagNavigation } from "@web/core/record_selectors/tag_navigation_hook";
import { MultiRecordSelector } from "@web/core/record_selectors/multi_record_selector";
import { CylloMultiRecordAutocomplete } from "@cyllo_studio/js/view_editor/components/record_autocomplete/multi_record_autocomplete";

/**
 * CylloMultiRecordSelector
 *
 * Extends Odoo's MultiRecordSelector component to support:
 * - Custom autocomplete with `CylloMultiRecordAutocomplete`
 * - Tag management with `TagsList`
 * - Dynamic placeholder behavior based on selected tags
 *
 * Provides a user interface to select multiple records from a given model,
 * while handling display names, tag deletion, and synchronization with props.
 */
export class CylloMultiRecordSelector extends MultiRecordSelector {
    props = useProps();
    static components = { CylloMultiRecordAutocomplete, TagsList, BadgeTag };
    static template = "cyllo_studio.MultiRecordSelector";

    setup() {
        this.nameService = useService("name");
        useTagNavigation("multiRecordSelector", {
            delete: (index) => this.deleteTag(index),
        });
        onWillStart(() => this.computeDerivedParams());
        onWillUpdateProps((nextProps) => this.computeDerivedParams(nextProps));
    }

    /**
     * Compute derived UI parameters from props.
     *
     * Loads display names for selected record IDs and generates
     * the tag objects used to render the tag list.
     *
     * @param {Object} props - Optional new props, defaults to current props
     */
    async computeDerivedParams(props = this.props) {
        const displayNames = await this.getDisplayNames(props);
        this.tags = this.getTags(props, displayNames);
    }

    async getDisplayNames(props) {
        const ids = this.getIds(props);
        return this.nameService.loadDisplayNames(props.resModel, ids);
    }

    /**
     * Placeholder should be empty if there is at least one tag. We cannot use
     * the default behavior of the input placeholder because even if there is
     * a tag, the input is still empty.
     */
    get placeholder() {
        return this.getTags(this.props, {}).length ? "" : this.props.placeholder;
    }

    getIds(props = this.props) {
        return props.resIds;
    }

    get isAvatarModel() {
        return ["res.partner", "res.users", "hr.employee", "hr.employee.public"].includes(
            this.props.resModel
        );
    }

    getTags(props, displayNames) {
        return props.resIds.map((id, index) => {
            const text =
                typeof displayNames[id] === "string"
                    ? displayNames[id]
                    : _t("Inaccessible/missing record ID: %s", id);
            return {
                text,
                onDelete: () => {
                    this.deleteTag(index);
                },
                img:
                    this.isAvatarModel &&
                    isId(id) &&
                    imageUrl(this.props.resModel, id, "avatar_128"),
            };
        });
    }

    deleteTag(index) {
        this.props.update([
            ...this.props.resIds.slice(0, index),
            ...this.props.resIds.slice(index + 1),
        ]);
    }

    update(resIds) {
        this.props.update([...this.props.resIds, ...resIds]);
    }
}
