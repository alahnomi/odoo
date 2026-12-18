/** @odoo-module **/
import { registry } from "@web/core/registry";
import { ganttView } from "@cyllo_web/views/gantt/gantt_view";
import { GanttRenderer } from "@cyllo_web/views/gantt/gantt_renderer";

const { DateTime } = luxon;
const TIME_FORMAT = "hh:mm a";

export class PlanningGanttRenderer extends GanttRenderer {
    /**
     * Format a date/datetime value into a 12-hour time-only string (hh:mm a).
     *
     * @param {string|Date|Object} value
     * @returns {string}
     */
    formatTimeOnly(value) {
        if (!value) {
            return "";
        }
        if (value instanceof Date) {
            return DateTime.fromJSDate(value).toFormat(TIME_FORMAT);
        }
        if (value?.toFormat) {
            return value.toFormat(TIME_FORMAT);
        }
        if (typeof value === "string") {
            const parsed = DateTime.fromFormat(value, "yyyy-MM-dd HH:mm:ss");
            if (parsed.isValid) {
                return parsed.toFormat(TIME_FORMAT);
            }
            const iso = DateTime.fromISO(value);
            if (iso.isValid) {
                return iso.toFormat(TIME_FORMAT);
            }
        }
        return "";
    }

    /**
     * Format start and end values as "hh:mm a - hh:mm a".
     *
     * @param {string|Date|Object} startValue
     * @param {string|Date|Object} endValue
     * @returns {string}
     */
    formatTimeRange(startValue, endValue) {
        const startTime = this.formatTimeOnly(startValue);
        const endTime = this.formatTimeOnly(endValue);
        if (startTime && endTime) {
            return `${startTime} - ${endTime}`;
        }
        return startTime || endTime || "";
    }

    /**
     * Show only from and to time inside the Gantt bar.
     *
     * @param {Object[]} records
     */
    createTasks(records) {
        super.createTasks(records);
        const recordById = new Map();
        for (const rec of records) {
            if (rec[this.archInfo.startDate] && !recordById.has(rec.id)) {
                recordById.set(rec.id, rec);
            }
        }
        for (const task of this.tasks) {
            const rec = recordById.get(task.id);
            if (!rec) {
                continue;
            }
            const timeLabel = this.formatTimeRange(
                rec[this.archInfo.startDate],
                rec[this.archInfo.endDate]
            );
            if (timeLabel) {
                task.content = timeLabel;
            }
        }
    }

    /**
     * Keep the bar content formatted as 12-hour time after dragging or
     * resizing a shift bar.
     */
    setupOptions() {
        super.setupOptions();
        const origOnMove = this.options.onMove;
        this.options.onMove = async (item, callback) => {
            await origOnMove(item, (updatedItem) => {
                if (updatedItem) {
                    const timeLabel = this.formatTimeRange(
                        updatedItem.start,
                        updatedItem.end
                    );
                    if (timeLabel) {
                        updatedItem.content = timeLabel;
                    }
                }
                callback(updatedItem);
            });
        };
    }
}

export const planningGanttView = {
    ...ganttView,
    Renderer: PlanningGanttRenderer,
};

registry.category("views").add("planning_gantt", planningGanttView);
