/** @odoo-module **/
import { Component, onMounted, onWillDestroy, onWillStart, onWillUpdateProps, proxy, signal, useProps } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { useService } from "@web/core/utils/hooks";
import { ViewScaleSelector } from "@web/views/view_components/view_scale_selector";

const { DateTime } = luxon;

const COLORS = [
    "",
    "#FF9C9C",
    "#F7C698",
    "#FDE388",
    "#BBD7F8",
    "#D9A8CC",
    "#F8D6C8",
    "#89E1DB",
    "#97A6F9",
    "#FF9ECC",
    "#B7EDBE",
    "#E6DBFC",
];

const DATE_FORMAT = "yyyy-MM-dd HH:mm:ss";

export class GanttRenderer extends Component {
    static template = "cyllo_web.GanttRenderer";
    static components = { ViewScaleSelector };
    props = useProps();

    setup() {
        this.archInfo = this.props.archInfo;
        this.modelName = this.props.list.resModel;
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.rootRef = signal.ref();
        this.timelineRef = signal.ref();

        this.scales = {
            day: { description: "Day", hotkey: "d" },
            week: { description: "Week", hotkey: "w" },
            month: { description: "Month", hotkey: "m" },
            year: { description: "Year", hotkey: "y" },
        };
        this.tasks = [];
        this.groups = [];
        this.allRecords = [];
        this.records = [];
        this.relatedRecords = [];
        this.timeline = null;

        const start = DateTime.now().startOf("week");
        const end = DateTime.now().endOf("week");
        this.currentWindow = { start: start.toISO(), end: end.toISO() };
        this.state = proxy({
            displayDate: this.formatWindow(start, end),
            scale: "week",
            weekNumber: start.weekNumber,
        });

        this.defaultGroup = this.getCurrentGroup(this.props.list.groupBy);
        this.relatedModel = this.getRelatedModel(this.defaultGroup);
        const fields = [
            "name",
            this.archInfo.startDate,
            this.archInfo.endDate,
            this.defaultGroup,
            this.archInfo.color,
        ].filter(Boolean);
        this.fields = [...new Set(fields)];

        // vis-timeline (about 1.9 MB) is not part of the backend bundle: load it
        // when the first Gantt view opens.
        onWillStart(() => loadBundle("cyllo_web.vis_timeline_lib"));

        onMounted(() => {
            const { Timeline } = window.vis || {};
            if (!Timeline) {
                this.notification.add(
                    "The Gantt timeline library could not be loaded.",
                    { type: "danger" }
                );
                return;
            }
            this.timeline = new Timeline(this.timelineRef(), [], {});
            this.generateGantt();
        });

        onWillUpdateProps(async (nextProps) => {
            if (!this.timeline) {
                return;
            }
            const recordIds = nextProps.list.records.map((record) => record.resId);
            this.records = this.allRecords.filter((record) =>
                recordIds.includes(record.id)
            );
            const currentGroup = this.getCurrentGroup(nextProps.list.groupBy);
            if (this.defaultGroup !== currentGroup) {
                this.defaultGroup = currentGroup;
                this.relatedModel = this.getRelatedModel(this.defaultGroup);
                await this.loadGroupFieldValues();
                await this.loadRelatedRecords();
                this.updateImage(this.records);
                this.updateFields();
            }
            const domain = this.splitAndCreateDomain(nextProps.list.config.domain);
            if (this.archInfo.showAllData && this.relatedModel && domain) {
                const recordIds = await this.orm.search(this.relatedModel, domain);
                const result = this.relatedRecords.filter((item) =>
                    recordIds.includes(item.id)
                );
                const records = this.records.length
                    ? this.records.concat(result.filter((item) => !this.hasGroup(item.id)))
                    : result;
                this.createGroups(records);
                this.createTasks(records);
            } else {
                this.createGroups(this.records);
                this.createTasks(this.records);
            }
            this.timeline.setData({ groups: this.groups, items: this.tasks });
        });

        onWillDestroy(() => {
            if (this.timeline) {
                this.timeline.destroy();
                this.timeline = null;
            }
        });
    }

    /**
     * Returns the field used to group the tasks. Date groupings (with a
     * granularity) are not supported by the Gantt view.
     *
     * @param {string[]} groupBy
     * @returns {string|false}
     */
    getCurrentGroup(groupBy) {
        const group = groupBy[0] || this.archInfo.defaultGroup;
        if (!group) {
            return false;
        }
        if (group.includes(":")) {
            this.notification.add("Date field is not supported as Group By", {
                type: "warning",
            });
            const defaultGroup = this.archInfo.defaultGroup;
            return defaultGroup && !defaultGroup.includes(":") ? defaultGroup : false;
        }
        return group;
    }

    /**
     * @param {string|false} fieldName
     * @returns {string|null}
     */
    getRelatedModel(fieldName) {
        if (!fieldName) {
            return null;
        }
        const modelInfo = this.archInfo.relatedModels?.[this.modelName];
        const field = modelInfo?.fields?.[fieldName] || modelInfo?.[fieldName];
        return field?.relation || null;
    }

    /**
     * Updates the list of fields fetched from the server.
     */
    updateFields() {
        this.fields = [
            ...new Set(
                [
                    "name",
                    this.archInfo.startDate,
                    this.archInfo.endDate,
                    this.defaultGroup,
                    this.archInfo.color,
                ].filter(Boolean)
            ),
        ];
    }

    /**
     * Loads the values of the group field for all records when the grouping
     * field is not part of the fetched values anymore.
     */
    async loadGroupFieldValues() {
        if (
            !this.defaultGroup ||
            !this.allRecords.length ||
            this.allRecords[0].hasOwnProperty(this.defaultGroup)
        ) {
            return;
        }
        const groupByRecords = await this.orm.searchRead(
            this.modelName,
            [],
            [this.defaultGroup]
        );
        for (const record of this.allRecords) {
            const groupByRecord = groupByRecords.find(
                (item) => item.id === record.id
            );
            if (groupByRecord) {
                record[this.defaultGroup] = groupByRecord[this.defaultGroup];
            }
        }
    }

    /**
     * Loads the records of the model used to group the tasks.
     */
    async loadRelatedRecords() {
        if (!this.relatedModel) {
            this.relatedRecords = [];
            return;
        }
        // fields_get is readable by every user (ir.model.fields is not)
        const fieldsInfo = await this.orm.call(
            this.relatedModel,
            "fields_get",
            [["image_128"]],
            { attributes: ["type"] }
        );
        // Binary fields are no longer returned as base64 by searchRead, so
        // build an image URL instead (write_date busts the browser cache).
        const hasImage = Boolean(fieldsInfo.image_128);
        const fields = ["name", ...(hasImage ? ["write_date"] : [])];
        const result = await this.orm.searchRead(this.relatedModel, [], fields);
        this.relatedRecords = result.map(({ name, id, write_date }) => ({
            id,
            name,
            image: hasImage
                ? `/web/image/${this.relatedModel}/${id}/image_128?unique=${encodeURIComponent(write_date || "")}`
                : null,
        }));
    }

    /**
     * @param {Object[]} records
     */
    updateImage(records) {
        for (const record of records) {
            const groupId = this.getGroupId(record[this.defaultGroup]);
            record.image = this.relatedRecords.find(
                (item) => item.id === groupId
            )?.image;
        }
    }

    /**
     * @param {*} value
     * @returns {number|string|null}
     */
    getGroupId(value) {
        if (!value) {
            return null;
        }
        if (Array.isArray(value)) {
            return value[0];
        }
        if (typeof value === "object") {
            return value.id ?? value.resId ?? null;
        }
        return value;
    }

    /**
     * @param {number|string} groupId
     * @returns {boolean}
     */
    hasGroup(groupId) {
        return this.records.some(
            (record) => this.getGroupId(record[this.defaultGroup]) === groupId
        );
    }

    /**
     * Generates the initial Gantt content and configures the timeline.
     */
    async generateGantt() {
        const values = await this.orm.searchRead(this.modelName, [], this.fields);
        for (const value of values) {
            this.convertToLocal(value);
        }
        const records = this.props.list.records.map((record) => {
            const recordValues = values.find((value) => value.id === record.resId);
            return { ...record.data, ...(recordValues || {}) };
        });
        await this.loadRelatedRecords();
        this.updateImage(values);
        this.updateImage(records);
        this.allRecords = values;
        this.records = records;

        if (this.archInfo.showAllData && this.relatedModel) {
            const domain = this.splitAndCreateDomain(this.props.list.config.domain);
            if (domain) {
                const recordIds = await this.orm.search(this.relatedModel, domain);
                const result = this.relatedRecords.filter((item) =>
                    recordIds.includes(item.id)
                );
                this.records = records.length
                    ? records.concat(result.filter((item) => !this.hasGroup(item.id)))
                    : result;
            }
        }

        this.createGroups(this.records);
        this.createTasks(this.records);
        this.setupOptions();
        if (!this.timeline) {
            return;
        }
        this.timeline.setOptions(this.options);
        this.timeline.setData({ groups: this.groups, items: this.tasks });
        this.state.scale = "week";
    }

    /**
     * Configures the timeline options and its callbacks.
     */
    setupOptions() {
        const date = DateTime.now();
        const { isLocked, activeActions } = this.archInfo;
        this.options = {
            start: date.startOf("week").toISO(),
            end: date.endOf("week").toISO(),
            zoomable: false,
            horizontalScroll: true,
            verticalScroll: true,
            orientation: "both",
            timeAxis: { scale: "day", step: 1 },
            editable: {
                add: !isLocked && activeActions.create,
                updateTime: activeActions.edit,
                updateGroup: !isLocked && activeActions.edit && activeActions.editGroup,
                remove: !isLocked && activeActions.delete,
            },
        };

        // Open the record when double clicking on a bar.
        this.options.onUpdate = (item, callback) => {
            this.actionService.doAction(
                {
                    type: "ir.actions.act_window",
                    name: item.content,
                    target: "new",
                    res_id: Number(item.id),
                    res_model: this.modelName,
                    views: [[false, "form"]],
                },
                {
                    onClose: async () => {
                        const records = await this.orm.searchRead(
                            this.modelName,
                            [["id", "=", item.id]],
                            this.fields
                        );
                        if (!records.length) {
                            return;
                        }
                        const record = records[0];
                        this.convertToLocal(record);
                        record.image = this.relatedRecords.find(
                            (related) =>
                                related.id ===
                                this.getGroupId(record[this.defaultGroup])
                        )?.image;
                        this.allRecords = this.allRecords.map((task) =>
                            task.id === record.id ? record : task
                        );
                        this.env.searchModel._notify();
                    },
                }
            );
            callback(item);
        };

        // Create a record when dragging on an empty space.
        this.options.onAdd = (item, callback) => {
            const startDate = this.formatDateToString(item.start);
            const endDate = item.end ? this.formatDateToString(item.end) : startDate;
            const context = {
                [`default_${this.archInfo.startDate}`]: startDate,
                [`default_${this.archInfo.endDate}`]: endDate,
            };
            if (this.defaultGroup && item.group && item.group !== "x") {
                context[`default_${this.defaultGroup}`] = Number(item.group);
            }
            this.actionService.doAction(
                {
                    type: "ir.actions.act_window",
                    name: "New",
                    target: "new",
                    res_model: this.modelName,
                    views: [[false, "form"]],
                    context,
                },
                {
                    onClose: async () => {
                        let records = await this.orm.searchRead(
                            this.modelName,
                            [],
                            this.fields
                        );
                        records = records.filter(
                            (record) =>
                                !this.allRecords.some(({ id }) => id === record.id)
                        );
                        for (const record of records) {
                            this.convertToLocal(record);
                            record.image = this.relatedRecords.find(
                                (related) =>
                                    related.id ===
                                    this.getGroupId(record[this.defaultGroup])
                            )?.image;
                        }
                        if (records.length) {
                            this.records.push(...records);
                            this.allRecords.push(...records);
                            this.env.searchModel._notify();
                        }
                        callback(null);
                    },
                }
            );
        };

        // Move a task when dragging its bar.
        this.options.onMove = async (item, callback) => {
            if (this.archInfo.isLocked) {
                const task = this.tasks.find((task) => task.id === item.id);
                this.notification.add("Dragging is not allowed.", {
                    type: "warning",
                    sticky: false,
                });
                callback(task);
            } else if (this.defaultGroup) {
                const record = await this.updateItemOnDrag(item, this.defaultGroup);
                item.content = record.name;
                for (const data of this.records) {
                    if (data.id !== item.id) {
                        continue;
                    }
                    data.name = record.name;
                    if (record[this.archInfo.startDate]) {
                        data[this.archInfo.startDate] = this.toLocalDate(
                            record[this.archInfo.startDate]
                        );
                    }
                    if (record[this.archInfo.endDate]) {
                        data[this.archInfo.endDate] = this.toLocalDate(
                            record[this.archInfo.endDate]
                        );
                    }
                    if (record[this.defaultGroup]) {
                        data[this.defaultGroup] = record[this.defaultGroup];
                    }
                }
                callback(item);
            } else {
                await this.orm.write(this.modelName, [Number(item.id)], {
                    [this.archInfo.startDate]: this.formatDateToString(item.start),
                    [this.archInfo.endDate]: this.formatDateToString(item.end),
                });
                callback(item);
            }
        };

        // Remove a task when clicking its delete button.
        this.options.onRemove = async (item, callback) => {
            await this.orm.unlink(this.modelName, [Number(item.id)]);
            this.records = this.records.filter((record) => record.id !== item.id);
            this.allRecords = this.allRecords.filter(
                (record) => record.id !== item.id
            );
            if (!this.archInfo.showAllData) {
                this.createGroups(this.records);
                this.timeline.setData({ groups: this.groups });
            }
            callback(item);
        };
    }

    /**
     * Updates the item values while dragging the item.
     *
     * @param {Object} item
     * @param {string} group
     * @returns {Promise<Object>}
     */
    async updateItemOnDrag(item, group) {
        const currentRecord = this.records.find((record) => record.id === item.id);
        const startField = this.archInfo.startDate;
        const endField = this.archInfo.endDate;
        const startDate = this.parseLocalDate(currentRecord[startField]);
        const endDate = this.parseLocalDate(currentRecord[endField]);
        const data = {};
        if (
            item.start &&
            (!startDate || item.start.getTime() !== startDate.toJSDate().getTime())
        ) {
            data[startField] = this.formatDateToString(item.start);
        }
        if (
            item.end &&
            (!endDate || item.end.getTime() !== endDate.toJSDate().getTime())
        ) {
            data[endField] = this.formatDateToString(item.end);
        }
        const currentGroupId = this.getGroupId(currentRecord[group]);
        if (item.group === "x") {
            if (currentGroupId !== null) {
                data[group] = false;
            }
        } else if (typeof currentGroupId === "string") {
            if (item.group !== currentGroupId) {
                data[group] = item.group;
            }
        } else if (currentGroupId === null || Number(item.group) !== currentGroupId) {
            data[group] = Number(item.group);
        }
        if (!Object.keys(data).length) {
            return currentRecord;
        }
        await this.orm.write(this.modelName, [Number(item.id)], data);
        const fields = ["name", ...(group ? [group] : [])];
        const records = await this.orm.searchRead(
            this.modelName,
            [["id", "=", item.id]],
            fields
        );
        return { ...data, ...records[0] };
    }

    /**
     * Fills the tasks displayed in the timeline.
     *
     * @param {Object[]} records
     */
    createTasks(records) {
        this.tasks = [];
        for (const vals of records) {
            const groupField =
                (this.defaultGroup && vals[this.defaultGroup]) ||
                (this.archInfo.showAllData ? [vals.id, vals.name, vals.image] : null);
            let group = "x";
            if (this.defaultGroup && groupField) {
                group =
                    typeof groupField === "string"
                        ? groupField
                        : this.getGroupId(groupField) ?? "x";
            }
            const colorValue = vals[this.archInfo.color];
            const color =
                typeof colorValue === "number"
                    ? COLORS[colorValue]
                    : colorValue || "#4368FA";
            const style =
                "background: repeating-linear-gradient(45deg, " +
                color +
                "80 10px," +
                color +
                " 20px); min-height: 50px; display: flex; align-items: center;";
            const startDate = vals[this.archInfo.startDate];
            const endDate = vals[this.archInfo.endDate];
            const start = startDate ? this.formatDateTime(startDate) : null;
            const end = endDate ? this.formatDateTime(endDate) : null;
            const found = this.tasks.some((task) => task.id === vals.id);
            const task = {
                style,
                content: vals.name || vals.display_name || `#${vals.id}`,
                id: vals.id,
                start,
                group,
            };
            if (start && !found) {
                endDate ? (task.end = end) : (task.editable = false);
                this.tasks.push(task);
            }
        }
    }

    /**
     * Fills the groups displayed in the timeline.
     *
     * @param {Object[]} records
     */
    createGroups(records) {
        this.groups = [];
        for (const vals of records) {
            let groupField = null;
            if (this.defaultGroup && vals[this.defaultGroup]) {
                groupField = vals[this.defaultGroup];
            } else if (this.archInfo.showAllData) {
                groupField = [vals.id, vals.name, vals.image];
            }
            this.processGroup(groupField);
        }
    }

    /**
     * @param {*} groupField
     */
    processGroup(groupField) {
        let group = null;
        if (typeof groupField === "string") {
            group = { id: groupField, content: groupField };
        } else if (Array.isArray(groupField) && typeof groupField[1] === "string") {
            group = {
                id: groupField[0] ?? groupField[1],
                content: groupField[1],
                image: groupField[2] ?? null,
            };
        } else if (groupField && typeof groupField === "object") {
            const content = groupField.display_name ?? groupField.displayName;
            if (typeof content === "string") {
                group = {
                    id: groupField.id ?? groupField.resId,
                    content,
                    image: groupField.image ?? null,
                };
            }
        }
        if (group && !group.image) {
            // groups built from task values carry no image: reuse the one
            // loaded for the related record
            group.image =
                this.relatedRecords.find((item) => item.id === group.id)?.image ?? null;
        }
        if (!group) {
            return;
        }
        const found = this.groups.some(
            (item) => item.id === group.id && item.content === group.content
        );
        if (!found) {
            group.style =
                "min-width:200px; width:auto; justify-content:center; " +
                "display:flex; min-height:60px !important;";
            this.groups.push(group);
        }
    }

    /**
     * Formats a date value into a string representation in the format
     * 'YYYY-MM-DDTHH:mm:ss'.
     *
     * @param {string|Object} value
     * @returns {string}
     */
    formatDateTime(value) {
        if (typeof value === "string") {
            const [date, time = "00:00:00"] = value.split(" ");
            return `${date}T${time}`;
        }
        if (value?.toFormat) {
            return value.toFormat("yyyy-MM-dd'T'HH:mm:ss");
        }
        if (value instanceof Date) {
            return DateTime.fromJSDate(value).toFormat("yyyy-MM-dd'T'HH:mm:ss");
        }
        return value;
    }

    /**
     * @param {string} value
     * @returns {Object|null}
     */
    parseLocalDate(value) {
        if (value instanceof Date) {
            return DateTime.fromJSDate(value);
        }
        if (typeof value === "string") {
            return DateTime.fromFormat(value, DATE_FORMAT);
        }
        return null;
    }

    /**
     * Converts a UTC date string into a local date string.
     *
     * @param {string} value
     * @returns {string}
     */
    toLocalDate(value) {
        if (typeof value !== "string") {
            return value;
        }
        const utcDate = DateTime.fromFormat(value, DATE_FORMAT, { zone: "utc" });
        return utcDate.setZone(DateTime.now().zoneName).toFormat(DATE_FORMAT);
    }

    /**
     * Converts the UTC dates of a record to local time.
     *
     * @param {Object} data
     * @returns {Object}
     */
    convertToLocal(data) {
        for (const fieldName of [this.archInfo.startDate, this.archInfo.endDate]) {
            if (fieldName && data[fieldName]) {
                data[fieldName] = this.toLocalDate(data[fieldName]);
            }
        }
        return data;
    }

    /**
     * Converts a local date to the UTC format used to save it in the database.
     *
     * @param {Date} date
     * @returns {string}
     */
    formatDateToString(date) {
        return DateTime.fromJSDate(date, { zone: "utc" }).toFormat(DATE_FORMAT);
    }

    /**
     * Changes the timeline scale.
     *
     * @param {string} scale
     */
    setScale(scale) {
        this.updateViewMode(scale);
    }

    /**
     * Updates the timeline period when the scale changes.
     *
     * @param {string} mode
     * @param {Object} [date]
     */
    updateViewMode(mode, date = DateTime.now()) {
        const scale = mode || this.state.scale;
        const unit = scale.toLowerCase();
        const startDate = date.startOf(unit);
        const endDate = date.endOf(unit);
        const timeAxisConfig = {
            day: { scale: "hour", step: 1 },
            year: { scale: "month", step: 1 },
            default: { scale: "day", step: 1 },
        };
        this.state.scale = scale;
        this.state.weekNumber = startDate.weekNumber;
        this.currentWindow = { start: startDate.toISO(), end: endDate.toISO() };
        this.state.displayDate = this.formatDisplayDate(
            unit,
            startDate,
            endDate
        );
        if (!this.timeline) {
            return;
        }
        this.timeline.setOptions({
            timeAxis: timeAxisConfig[unit] || timeAxisConfig.default,
        });
        this.timeline.setWindow(this.currentWindow);
    }

    /**
     * Formats the current period header the same way the calendar view does.
     *
     * @param {string} unit
     * @param {Object} start
     * @param {Object} end
     * @returns {string}
     */
    formatDisplayDate(unit, start, end) {
        switch (unit) {
            case "day":
                return start.toFormat("d MMMM yyyy");
            case "month":
                return start.toFormat("MMMM yyyy");
            case "year":
                return start.toFormat("yyyy");
            default:
                return this.formatWindow(start, end);
        }
    }

    /**
     * Moves the timeline period to the previous or next period.
     *
     * @param {boolean} forward
     */
    updateDateRange(forward) {
        const mode = this.state.scale;
        const startDateTime = DateTime.fromISO(this.currentWindow.start);
        const unit = mode.toLowerCase();
        const nextDate = forward
            ? startDateTime.plus({ [unit]: 1 })
            : startDateTime.minus({ [unit]: 1 });
        this.updateViewMode(mode, nextDate);
    }

    /**
     * Formats the period range shown on the week scale.
     *
     * @param {Object} start
     * @param {Object} end
     * @returns {string}
     */
    formatWindow(start, end) {
        if (start.hasSame(end, "year")) {
            if (start.hasSame(end, "month")) {
                return start.toFormat("MMMM yyyy");
            }
            return `${start.toFormat("MMMM")} - ${end.toFormat(
                "MMMM"
            )} ${start.year}`;
        }
        return `${start.toFormat("MMMM yyyy")} - ${end.toFormat("MMMM yyyy")}`;
    }

    /**
     * Extracts the part of the search domain which can be applied on the
     * related model used to group the tasks.
     *
     * @param {Array} domain
     * @returns {Array|false}
     */
    splitAndCreateDomain(domain) {
        const newDomain = [];
        for (const item of domain || []) {
            if (Array.isArray(item)) {
                if (item[0] !== this.defaultGroup) {
                    // a condition on something else than the grouped record
                    // (e.g. the state): it cannot be applied on the related
                    // model, and dropping it would leave a dangling "|"/"&"
                    return false;
                }
                if (item[0] === this.defaultGroup) {
                    const clause = [...item];
                    clause[0] =
                        clause[1] === "ilike" || clause[1] === "not ilike"
                            ? "name"
                            : "id";
                    newDomain.push(clause);
                }
            } else {
                newDomain.push(item);
            }
        }
        if (newDomain.length === 2 && newDomain[0] === "|") {
            newDomain.shift();
        }
        return newDomain;
    }
}
