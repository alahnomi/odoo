/** @odoo-module **/
import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useInputField } from "@web/views/fields/input_field_hook";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export const DEFAULT_SKILL_ICON = "ri-flashlight-line";

/**
 * Remix Icon class for a skill icon value ("ri-bank-line", "bank-line" or
 * "bank"). Anything empty or not a valid name (e.g. an old emoji) gives the
 * default, same as the server's normalize_skill_icon.
 */
export function skillIconClass(value) {
    let icon = (value || "").trim().toLowerCase();
    if (icon.startsWith("ri ")) {
        icon = icon.slice(3).trim();
    }
    if (!icon || !/^(ri-)?[a-z0-9]+(-[a-z0-9]+)*$/.test(icon)) {
        return DEFAULT_SKILL_ICON;
    }
    if (!icon.startsWith("ri-")) {
        icon = "ri-" + icon;
    }
    return [icon, icon + "-line"].find(iconExists) || DEFAULT_SKILL_ICON;
}

const iconCache = new Map();

/** True when the Remix Icon font draws something for this class: a class
 *  without a rule has no ::before content. */
function iconExists(cls) {
    if (!iconCache.has(cls)) {
        const el = document.createElement("i");
        el.className = cls;
        el.style.display = "none";
        document.body.appendChild(el);
        const content = getComputedStyle(el, "::before").content;
        el.remove();
        iconCache.set(cls, !!content && content !== "none" && content !== "normal" && content !== '""');
    }
    return iconCache.get(cls);
}

/**
 * Icon field of a skill: a text box for the Remix Icon name with the icon
 * drawn beside it, updated as the user types.
 */
export class SkillIconField extends Component {
    static template = "cyllo_ai.SkillIconField";
    props = useProps({ ...standardFieldProps, placeholder: t.string().optional() });
    input = signal.ref();

    setup() {
        this.state = proxy({ typed: null });
        useInputField({
            ref: this.input,
            getValue: () => this.props.record.data[this.props.name] || "",
            parse: (value) => value.trim(),
        });
    }

    get iconClass() {
        const typed = this.state.typed;
        return skillIconClass(typed !== null ? typed : this.props.record.data[this.props.name]);
    }

    onInput(ev) {
        this.state.typed = ev.target.value;
    }

    onBlur() {
        this.state.typed = null;
    }
}

registry.category("fields").add("cy_ai_icon", {
    component: SkillIconField,
    supportedTypes: ["char"],
    extractProps: ({ placeholder }) => ({ placeholder }),
});
