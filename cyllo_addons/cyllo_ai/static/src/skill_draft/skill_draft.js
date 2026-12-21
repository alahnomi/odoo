/** @odoo-module **/
import { Component, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/**
 * "Draft With AI" on the skill form: asks the server for a drafted
 * name/summary/instructions and writes them into the unsaved form, so it
 * works on a brand-new skill whose required fields are still empty.
 */
export class SkillDraftButton extends Component {
    static template = "cyllo_ai.SkillDraftButton";
    props = useProps({ ...standardWidgetProps });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({ busy: false });
    }

    /** Draft from the description box and the picked agents, skills and
     *  tools, then fill the form fields in place. */
    async onClick() {
        const data = this.props.record.data;
        const description = (data.draft_description || "").trim();
        if (!description) {
            this.notification.add("Describe what you want the skill to do first.", { type: "warning" });
            return;
        }
        this.state.busy = true;
        try {
            const vals = await this.orm.call("cyllo.ai.skill", "draft_skill_values", [
                description,
                data.agent_ids.currentIds,
                data.related_skill_ids.currentIds,
                data.tool_ids.currentIds,
            ]);
            await this.props.record.update(vals);
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("view_widgets").add("cyllo_ai_skill_draft", {
    component: SkillDraftButton,
});
