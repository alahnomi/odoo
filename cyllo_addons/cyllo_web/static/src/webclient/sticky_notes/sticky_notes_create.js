/** @odoo-module **/
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillUpdateProps, proxy, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { StickyNoteDrawingDialog } from "./sticky_note_drawing_dialog";
import { StickyNoteImageViewer } from "./sticky_note_image_viewer";
import { NOTE_COLOR_PALETTE, DEFAULT_NOTE_COLOR, normalizeColor } from "./sticky_notes_add";

export class StickyNoteCreate extends Component {
    props = useProps({
        title: t.string().optional(),
        description: t.string().optional(),
        colour: t.string().optional(),
        startWithChecklist: t.boolean().optional(),
        startWithDrawing: t.boolean().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notificationService = useService("notification");
        this.title = signal.ref();
        this.description = signal.ref();
        this.pallet = signal.ref();
        this.imageInput = signal.ref();
        this.checklistRef = signal.ref();
        this.state = proxy({
            note_color: DEFAULT_NOTE_COLOR,
            showChecklist: this.props.startWithChecklist || false,
            checklistItems: this.props.startWithChecklist ? [{ text: '', done: false }] : [],
            drawing: null,
            showDrawingDialog: this.props.startWithDrawing || false,
            images: [],
            showImageViewer: false,
            viewerIndex: 0,
        });
        this.onSaveDrawing = this.onSaveDrawing.bind(this);
        this.closeDrawingDialog = this.closeDrawingDialog.bind(this);
        this.closeImageViewer = this.closeImageViewer.bind(this);
        super.setup(...arguments);
        onMounted(() => {
            if (this.title()) this.title().value = this.props.title || '';
            if (this.description()) this.description().value = this.props.description || '';
            this.state.note_color = this.props.colour || this.state.note_color;
        });

        onWillUpdateProps(async (nextProps) => {
            if (this.title()) this.title().value = nextProps.title || '';
            if (this.description()) this.description().value = nextProps.description || '';
            this.state.note_color = nextProps.colour || this.state.note_color;
        });
    }

    get paletteColours() {
        return NOTE_COLOR_PALETTE;
    }

    isColourSelected(colour) {
        return normalizeColor(colour) === normalizeColor(this.state.note_color);
    }

    click_pallet(ev) {
        this.state.note_color = ev.currentTarget.style.backgroundColor;
    }

    _toggleChecklist() {
        this.state.showChecklist = !this.state.showChecklist;
        if (this.state.showChecklist && this.state.checklistItems.length === 0) {
            this.state.checklistItems.push({ text: '', done: false });
        }
    }

    _addCheckItem() {
        this.state.checklistItems.push({ text: '', done: false });
    }

    _toggleCheckItem(index, checked) {
        this.state.checklistItems[index].done = checked;
    }

    _updateCheckItem(index, value) {
        this.state.checklistItems[index].text = value;
    }

    _removeCheckItem(index) {
        this.state.checklistItems.splice(index, 1);
    }

    _checklistKeydown(ev, index) {
        if (ev.key === 'Enter') {
            ev.preventDefault();
            this.state.checklistItems.splice(index + 1, 0, { text: '', done: false });
            setTimeout(() => {
                const rows = this.checklistRef()?.querySelectorAll('.cy_sticky_notes_checklist_input');
                if (rows && rows[index + 1]) rows[index + 1].focus();
            }, 50);
        } else if (ev.key === 'Backspace' && this.state.checklistItems[index].text === '' && this.state.checklistItems.length > 1) {
            ev.preventDefault();
            this.state.checklistItems.splice(index, 1);
        }
    }

    openDrawingDialog() {
        this.state.showDrawingDialog = true;
    }

    closeDrawingDialog() {
        this.state.showDrawingDialog = false;
    }

    onSaveDrawing(dataUrl) {
        this.state.drawing = dataUrl;
        this.state.showDrawingDialog = false;
    }

    removeDrawing() {
        this.state.drawing = null;
    }

    triggerImagePicker() {
        this.imageInput()?.click();
    }

    onImagesSelected(ev) {
        const files = [...(ev.target.files || [])];
        files.forEach((file) => {
            const reader = new FileReader();
            reader.onload = () => {
                this.state.images.push({ name: file.name, data: reader.result });
            };
            reader.readAsDataURL(file);
        });
        ev.target.value = "";
    }

    removeImage(index) {
        this.state.images.splice(index, 1);
    }

    openImageViewer(index) {
        this.state.viewerIndex = index;
        this.state.showImageViewer = true;
    }

    closeImageViewer() {
        this.state.showImageViewer = false;
    }

    async _note_save(ev) {
        var today = new Date();
        var userDate = today.getFullYear() + '-' + String(today.getMonth() + 1).padStart(2, '0') + '-' + String(today.getDate()).padStart(2, '0');
        var userTime = String(today.getHours()).padStart(2, '0') + ':' + String(today.getMinutes()).padStart(2, '0') + ':' + String(today.getSeconds()).padStart(2, '0');
        var userDateTimeFormatted = userDate + ' ' + userTime;
        const title = this.title() ? this.title().value : '';
        const description = this.description() ? this.description().value : '';
        const validChecklist = this.state.checklistItems.filter(i => i.text.trim() !== '');
        if (title.trim() === '' && description.trim() === '' && validChecklist.length === 0
            && !this.state.drawing && this.state.images.length === 0) {
            this._note_cancel();
            return;
        }
        var args = {
            title: title,
            description: description,
            colour: this.state.note_color,
            create_date: userDateTimeFormatted,
            checklist: validChecklist.length > 0 ? JSON.stringify(validChecklist) : false,
            drawing: this.state.drawing || false,
            images: this.state.images.length > 0 ? JSON.stringify(this.state.images) : false,
        }
        var datas = await this.orm.call("sticky.note", "create", [args]);
        args['id'] = datas;
        this.env.bus.trigger("note_updates", args);
    }

    async _note_cancel(ev) {
        this.env.bus.trigger("close_create");
    }

    onKeydown(ev) {
        if (ev.key === 'Enter') {
            this._note_save();
        }
    }
}
StickyNoteCreate.template = "cyllo_web.StickyNotesCreate";
StickyNoteCreate.components = { StickyNoteDrawingDialog, StickyNoteImageViewer };
