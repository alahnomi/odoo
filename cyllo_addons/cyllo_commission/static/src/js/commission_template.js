import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class SelectCommissionPlan extends Interaction {
    static selector = ".commission-container";
    dynamicContent = {
        ".plan-card": { "t-on-click": this.selectPlan },
        "#compareToggle": { "t-on-click": this.toggleCompareTable },
    };

    selectPlan(ev) {
        const selectedCard = ev.currentTarget;
        for (const card of this.el.querySelectorAll(".plan-card")) {
            card.classList.remove("selected");
            const btn = card.querySelector(".select-btn");
            if (btn) {
                btn.classList.remove("selected");
                btn.textContent = "Select Plan";
            }
        }
        const selectBtn = selectedCard.querySelector(".select-btn");
        if (selectBtn) {
            selectBtn.classList.add("selected");
            selectBtn.textContent = "Selected";
        }
        selectedCard.classList.add("selected");
        this.el.querySelector("#selectedPlanInput").value = selectedCard.dataset.planId;
        this.el.querySelector("#submitBtn").disabled = false;
        this.el.querySelector("#validationMessage").style.display = "none";
    }

    toggleCompareTable() {
        this.el.querySelector("#comparisonTable").classList.toggle("active");
        this.el.querySelector("#compareToggle").classList.toggle("active");
    }
}

registry
    .category("public.interactions")
    .add("cyllo_commission.select_commission_plan", SelectCommissionPlan);
