/** @odoo-module **/

import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { SaveConfetti, SaveFireworks,BuildMessage } from "./effect/effects";
const effectRegistry = registry.category("effects");

function saveConfettiEffect(params = {}) {
    const notification = useService("notification");
    const message = params.message || "Record Saved Successfully!";
    const isLocked = params.locked || false;
    const icon = message === "Locked!" ? "ri-lock-2-fill" : "ri-lock-unlock-fill";
    if (user.showEffect) {
        return {
            Component: SaveConfetti,
            props: { message, isLocked, icon},
        };
    }
    notification.add(message);
}

function saveFireworksEffect(params = {}) {
    const notification = useService("notification");
    const message = params.message || "Record Saved Successfully!";
    if (user.showEffect) {
        return {
            Component: SaveFireworks,
            props: { message },
        };
    }
    notification.add(message);
}
function saveBuildingLoading(params = {}) {
    const notification = useService("notification");
    const message = params.message || "Building your Flow....!";
    const image = params.image || "";
    if (user.showEffect) {
        return {
            Component: BuildMessage,
            props: { message, image },
        };
    }
    notification.add(message);
}

effectRegistry.add("save_confetti", saveConfettiEffect);
effectRegistry.add("save_fireworks", saveFireworksEffect);
effectRegistry.add("save_Loading", saveBuildingLoading);
