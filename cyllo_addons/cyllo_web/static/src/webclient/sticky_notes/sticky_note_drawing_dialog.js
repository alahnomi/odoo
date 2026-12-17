/** @odoo-module **/
import { Component, onMounted, onWillUnmount, proxy, signal, t, useProps, Portal } from "@odoo/owl";

const SHAPE_TOOLS = ["line", "arrow", "rectangle", "ellipse", "diamond"];

const MIN_DIALOG_WIDTH = 380;
const MIN_DIALOG_HEIGHT = 420;

const DEFAULT_DIALOG_WIDTH = 720;
const DEFAULT_DIALOG_HEIGHT = 680;

const HIT_TOLERANCE = 8;
const SELECT_PADDING = 6;

function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
}

let _uid = 0;
function nextId() {
    return "obj_" + Date.now() + "_" + (_uid++);
}

export class StickyNoteDrawingDialog extends Component {
    static components = { Portal };
    props = useProps({
        drawing: t.any().optional(),
        onSave: t.function().optional(),
        close: t.function().optional(),
    });

    setup() {
        super.setup(...arguments);
        this.canvasRef = signal.ref();
        this.cardRef = signal.ref();
        this.canvasWrapRef = signal.ref();
        this.textBoxInputRef = signal.ref();

        const initW = Math.min(DEFAULT_DIALOG_WIDTH, window.innerWidth - 40);
        const initH = Math.min(DEFAULT_DIALOG_HEIGHT, window.innerHeight - 40);

        this.state = proxy({
            color: "#1a1a1a",
            lineWidth: 4,
            textSize: 20,
            tool: "pen",
            canUndo: false,
            canRedo: false,
            selectedId: null,
            dialogRect: {
                top: Math.max(10, (window.innerHeight - initH) / 2),
                left: Math.max(10, (window.innerWidth - initW) / 2),
                width: initW,
                height: initH,
            },
            textBox: null,
        });

        this.ctx = null;
        this.isPointerActive = false;

        this.objects = [];
        this.undoStack = [];
        this.redoStack = [];

        this._bgImage = null;
        this._activeObj = null;
        this._dragObjState = null;

        this._resizeState = null;
        this._onResizeMove = null;
        this._onResizeEnd = null;

        this._dragState = null;
        this._onDragMove = null;
        this._onDragEnd = null;

        this._onKeyDown = (ev) => this._handleKeyDown(ev);

        onMounted(() => {
            this._initCanvas();
            window.addEventListener("keydown", this._onKeyDown);
        });
        onWillUnmount(() => {
            window.removeEventListener("keydown", this._onKeyDown);
            if (this._onResizeMove) window.removeEventListener("pointermove", this._onResizeMove);
            if (this._onDragMove) window.removeEventListener("pointermove", this._onDragMove);
        });
    }

    _initCanvas() {
        const canvas = this.canvasRef();
        if (!canvas) return;

        const rect = canvas.getBoundingClientRect();
        canvas.width = rect.width || 620;
        canvas.height = rect.height || 460;
        this.ctx = canvas.getContext("2d");

        const src = this._normalizeSrc(this.props.drawing);
        if (src) {
            const img = new Image();
            img.onload = () => {
                this._bgImage = img;
                this._setBaseline();
            };
            img.onerror = () => this._setBaseline();
            img.src = src;
        } else {
            this._setBaseline();
        }
    }

    _normalizeSrc(drawing) {
        if (!drawing || typeof drawing !== "string") return null;
        return drawing.startsWith("data:") ? drawing : "data:image/png;base64," + drawing;
    }


    _render() {
        const canvas = this.canvasRef();
        if (!canvas || !this.ctx) return;
        const ctx = this.ctx;

        ctx.save();
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        if (this._bgImage) {
            ctx.drawImage(this._bgImage, 0, 0, canvas.width, canvas.height);
        }
        ctx.restore();

        for (const obj of this.objects) {
            this._drawObject(obj);
        }
        if (this._activeObj) {
            this._drawObject(this._activeObj);
        }

        if (this.state.selectedId) {
            const sel = this._selectedObject();
            if (sel) this._drawSelectionBox(sel);
        }
    }

    _drawObject(obj) {
        const ctx = this.ctx;
        if (!ctx) return;
        ctx.save();
        ctx.strokeStyle = obj.color;
        ctx.fillStyle = obj.color;
        ctx.lineWidth = obj.lineWidth;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";

        switch (obj.type) {
            case "pen": {
                if (obj.points.length < 2) {
                    ctx.beginPath();
                    ctx.arc(obj.points[0].x, obj.points[0].y, obj.lineWidth / 2, 0, Math.PI * 2);
                    ctx.fill();
                    break;
                }
                ctx.beginPath();
                ctx.moveTo(obj.points[0].x, obj.points[0].y);
                for (let i = 1; i < obj.points.length; i++) {
                    ctx.lineTo(obj.points[i].x, obj.points[i].y);
                }
                ctx.stroke();
                break;
            }
            case "line":
                ctx.beginPath();
                ctx.moveTo(obj.x0, obj.y0);
                ctx.lineTo(obj.x1, obj.y1);
                ctx.stroke();
                break;
            case "arrow":
                this._drawArrow(obj.x0, obj.y0, obj.x1, obj.y1, obj.lineWidth);
                break;
            case "rectangle":
                ctx.strokeRect(
                    Math.min(obj.x0, obj.x1), Math.min(obj.y0, obj.y1),
                    Math.abs(obj.x1 - obj.x0), Math.abs(obj.y1 - obj.y0)
                );
                break;
            case "ellipse": {
                const cx = (obj.x0 + obj.x1) / 2, cy = (obj.y0 + obj.y1) / 2;
                const rx = Math.max(Math.abs(obj.x1 - obj.x0) / 2, 0.01);
                const ry = Math.max(Math.abs(obj.y1 - obj.y0) / 2, 0.01);
                ctx.beginPath();
                ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
                ctx.stroke();
                break;
            }
            case "diamond": {
                const x0 = obj.x0, y0 = obj.y0, x1 = obj.x1, y1 = obj.y1;
                const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
                ctx.beginPath();
                ctx.moveTo(cx, Math.min(y0, y1));
                ctx.lineTo(Math.max(x0, x1), cy);
                ctx.lineTo(cx, Math.max(y0, y1));
                ctx.lineTo(Math.min(x0, x1), cy);
                ctx.closePath();
                ctx.stroke();
                break;
            }
            case "text": {
                ctx.font = obj.fontSize + "px Arial, Helvetica, sans-serif";
                ctx.textBaseline = "top";
                const lineHeight = obj.fontSize * 1.25;
                obj.text.split("\n").forEach((line, i) => {
                    ctx.fillText(line, obj.x, obj.y + i * lineHeight);
                });
                break;
            }
        }
        ctx.restore();
    }

    _drawArrow(x0, y0, x1, y1, lineWidth) {
        const ctx = this.ctx;
        const headLen = Math.max(10, lineWidth * 3);
        const angle = Math.atan2(y1 - y0, x1 - x0);

        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(
            x1 - headLen * Math.cos(angle - Math.PI / 6),
            y1 - headLen * Math.sin(angle - Math.PI / 6)
        );
        ctx.lineTo(
            x1 - headLen * Math.cos(angle + Math.PI / 6),
            y1 - headLen * Math.sin(angle + Math.PI / 6)
        );
        ctx.closePath();
        ctx.fill();
    }

    _drawSelectionBox(obj) {
        const ctx = this.ctx;
        const b = this._boundingBox(obj);
        if (!b) return;
        ctx.save();
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = "#7c7bad";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(
            b.minX - SELECT_PADDING, b.minY - SELECT_PADDING,
            (b.maxX - b.minX) + SELECT_PADDING * 2, (b.maxY - b.minY) + SELECT_PADDING * 2
        );
        ctx.restore();
    }


    _boundingBox(obj) {
        switch (obj.type) {
            case "pen": {
                const xs = obj.points.map((p) => p.x);
                const ys = obj.points.map((p) => p.y);
                return { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) };
            }
            case "line": case "arrow": case "rectangle": case "ellipse": case "diamond":
                return {
                    minX: Math.min(obj.x0, obj.x1), maxX: Math.max(obj.x0, obj.x1),
                    minY: Math.min(obj.y0, obj.y1), maxY: Math.max(obj.y0, obj.y1),
                };
            case "text": {
                const w = obj.width || 40;
                const h = obj.height || obj.fontSize * 1.25;
                return { minX: obj.x, maxX: obj.x + w, minY: obj.y, maxY: obj.y + h };
            }
        }
        return null;
    }

    _distToSegment(p, a, b) {
        const dx = b.x - a.x, dy = b.y - a.y;
        const lenSq = dx * dx + dy * dy;
        let t = lenSq ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq : 0;
        t = clamp(t, 0, 1);
        const projX = a.x + t * dx, projY = a.y + t * dy;
        return Math.hypot(p.x - projX, p.y - projY);
    }

    _hitTestObject(obj, pos) {
        const tol = Math.max(HIT_TOLERANCE, (obj.lineWidth || 0) / 2 + 4);
        switch (obj.type) {
            case "pen": {
                if (obj.points.length === 1) {
                    return Math.hypot(pos.x - obj.points[0].x, pos.y - obj.points[0].y) <= tol;
                }
                for (let i = 0; i < obj.points.length - 1; i++) {
                    if (this._distToSegment(pos, obj.points[i], obj.points[i + 1]) <= tol) return true;
                }
                return false;
            }
            case "line": case "arrow":
                return this._distToSegment(pos, { x: obj.x0, y: obj.y0 }, { x: obj.x1, y: obj.y1 }) <= tol;
            case "rectangle": case "ellipse": case "diamond": case "text": {
                const b = this._boundingBox(obj);
                if (!b) return false;
                return pos.x >= b.minX - tol && pos.x <= b.maxX + tol &&
                       pos.y >= b.minY - tol && pos.y <= b.maxY + tol;
            }
        }
        return false;
    }

    _hitTest(pos) {
        for (let i = this.objects.length - 1; i >= 0; i--) {
            if (this._hitTestObject(this.objects[i], pos)) return this.objects[i];
        }
        return null;
    }

    _translateObject(obj, dx, dy) {
        switch (obj.type) {
            case "pen":
                obj.points = obj.points.map((p) => ({ x: p.x + dx, y: p.y + dy }));
                break;
            case "line": case "arrow": case "rectangle": case "ellipse": case "diamond":
                obj.x0 += dx; obj.y0 += dy; obj.x1 += dx; obj.y1 += dy;
                break;
            case "text":
                obj.x += dx; obj.y += dy;
                break;
        }
    }

    _selectedObject() {
        return this.objects.find((o) => o.id === this.state.selectedId) || null;
    }


    _setBaseline() {
        this.objects = [];
        this.undoStack = [];
        this.redoStack = [];
        this.state.selectedId = null;
        this._pushState();
        this._render();
    }

    _cloneObjects(list) {
        return list.map((o) => (o.type === "pen" ? { ...o, points: o.points.map((p) => ({ ...p })) } : { ...o }));
    }

    _pushState() {
        if (this.undoStack.length >= 30) {
            this.undoStack.shift();
        }
        this.undoStack.push(this._cloneObjects(this.objects));
        this._syncFlags();
    }

    _syncFlags() {
        this.state.canUndo = this.undoStack.length > 1;
        this.state.canRedo = this.redoStack.length > 0;
    }

    _getPos(ev) {
        const rect = this.canvasRef().getBoundingClientRect();
        const clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
        const clientY = ev.touches ? ev.touches[0].clientY : ev.clientY;
        return {
            x: (clientX - rect.left) * (this.canvasRef().width / rect.width),
            y: (clientY - rect.top) * (this.canvasRef().height / rect.height),
        };
    }

    _isShapeTool(tool) {
        return SHAPE_TOOLS.includes(tool);
    }


    onPointerDown(ev) {
        if (!this.ctx) return;
        const tool = this.state.tool;

        if (tool === "text") {
            this._placeTextBox(ev);
            return;
        }

        const pos = this._getPos(ev);

        if (tool === "select") {
            this._commitTextBox();
            const hit = this._hitTest(pos);
            this.state.selectedId = hit ? hit.id : null;
            if (hit) {
                this.isPointerActive = true;
                this._dragObjState = { obj: hit, lastPos: pos };
            }
            this._render();
            return;
        }

        this._commitTextBox();
        this.isPointerActive = true;
        this.redoStack = [];
        this._syncFlags();

        if (tool === "eraser") {
            this._eraseAt(pos);
            return;
        }

        if (this._isShapeTool(tool)) {
            this._activeObj = {
                id: nextId(), type: tool, color: this.state.color, lineWidth: this.state.lineWidth,
                x0: pos.x, y0: pos.y, x1: pos.x, y1: pos.y,
            };
            return;
        }

        this._activeObj = {
            id: nextId(), type: "pen", color: this.state.color, lineWidth: this.state.lineWidth,
            points: [pos],
        };
        this._render();
    }

    onPointerMove(ev) {
        if (!this.isPointerActive || !this.ctx) return;
        ev.preventDefault();
        let pos = this._getPos(ev);
        const tool = this.state.tool;

        if (tool === "select") {
            if (!this._dragObjState) return;
            const dx = pos.x - this._dragObjState.lastPos.x;
            const dy = pos.y - this._dragObjState.lastPos.y;
            this._translateObject(this._dragObjState.obj, dx, dy);
            this._dragObjState.lastPos = pos;
            this._render();
            return;
        }

        if (tool === "eraser") {
            this._eraseAt(pos);
            return;
        }

        if (!this._activeObj) return;

        if (this._isShapeTool(tool)) {
            if (ev.shiftKey) {
                pos = this._constrainShape(tool, { x: this._activeObj.x0, y: this._activeObj.y0 }, pos);
            }
            this._activeObj.x1 = pos.x;
            this._activeObj.y1 = pos.y;
            this._render();
            return;
        }

        this._activeObj.points.push(pos);
        this._render();
    }

    onPointerUp() {
        if (!this.isPointerActive) return;
        this.isPointerActive = false;
        const tool = this.state.tool;

        if (tool === "select") {
            if (this._dragObjState) this._pushState();
            this._dragObjState = null;
            return;
        }

        if (tool === "eraser") {
            this._pushState();
            return;
        }

        if (this._activeObj) {
            this.objects.push(this._activeObj);
            this._activeObj = null;
            this._pushState();
            this._render();
        }
    }

    _eraseAt(pos) {
        const hit = this._hitTest(pos);
        if (hit) {
            this.objects = this.objects.filter((o) => o !== hit);
            if (this.state.selectedId === hit.id) this.state.selectedId = null;
            this._render();
        }
    }

    _handleKeyDown(ev) {
        if ((ev.key === "Delete" || ev.key === "Backspace") && this.state.selectedId) {
            const active = document.activeElement;
            if (active && (active.tagName === "TEXTAREA" || active.tagName === "INPUT")) return;
            ev.preventDefault();
            this.deleteSelected();
        }
    }

    deleteSelected() {
        if (!this.state.selectedId) return;
        this.objects = this.objects.filter((o) => o.id !== this.state.selectedId);
        this.state.selectedId = null;
        this._pushState();
        this._render();
    }

    _constrainShape(tool, start, pos) {
        const dx = pos.x - start.x;
        const dy = pos.y - start.y;
        if (tool === "line" || tool === "arrow") {
            const angle = Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * (Math.PI / 4);
            const dist = Math.sqrt(dx * dx + dy * dy);
            return { x: start.x + Math.cos(angle) * dist, y: start.y + Math.sin(angle) * dist };
        }
        const size = Math.max(Math.abs(dx), Math.abs(dy));
        return {
            x: start.x + (dx < 0 ? -size : size),
            y: start.y + (dy < 0 ? -size : size),
        };
    }


    _placeTextBox(ev) {
        this._commitTextBox();

        const wrap = this.canvasWrapRef();
        if (!wrap) return;
        const wrapRect = wrap.getBoundingClientRect();
        const clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
        const clientY = ev.touches ? ev.touches[0].clientY : ev.clientY;
        const pos = this._getPos(ev);

        this.state.textBox = {
            bx: pos.x,
            by: pos.y,
            left: clientX - wrapRect.left,
            top: clientY - wrapRect.top,
            value: "",
        };

        requestAnimationFrame(() => {
            this.textBoxInputRef()?.focus();
        });
    }

    onTextBoxKeydown(ev) {
        ev.stopPropagation();
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.textBox = null;
        } else if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            ev.preventDefault();
            this._commitTextBox();
        }
    }

    discardTextBox() {
        this.state.textBox = null;
    }

    _commitTextBox() {
        const box = this.state.textBox;
        if (!box) return;
        this.state.textBox = null;

        const text = (box.value || "").trim();
        if (!text || !this.ctx) return;

        const fontSize = this.state.textSize;
        const lineHeight = fontSize * 1.25;

        this.ctx.save();
        this.ctx.font = fontSize + "px Arial, Helvetica, sans-serif";
        const lines = text.split("\n");
        const width = Math.max(...lines.map((l) => this.ctx.measureText(l).width));
        this.ctx.restore();

        this.objects.push({
            id: nextId(), type: "text", color: this.state.color, fontSize,
            x: box.bx, y: box.by, text,
            width, height: lines.length * lineHeight,
        });

        this.redoStack = [];
        this._pushState();
        this._render();
    }


    selectPen() {
        this._commitTextBox();
        this.state.tool = "pen";
    }

    selectSelectTool() {
        this._commitTextBox();
        this.state.tool = "select";
    }

    selectColor(color) {
        this._commitTextBox();
        this.state.color = color;
        if (this.state.tool === "eraser") {
            this.state.tool = "pen";
        }
        this._restyleSelected({ color });
    }

    selectLineWidth(width) {
        this._commitTextBox();
        this.state.lineWidth = width;
        this._restyleSelected({ lineWidth: width });
    }

    selectTextSize(size) {
        this._commitTextBox();
        this.state.textSize = size;
        this._restyleSelected({ fontSize: size }, "text");
    }

    _restyleSelected(patch, onlyType) {
        const obj = this._selectedObject();
        if (!obj) return;
        if (onlyType && obj.type !== onlyType) return;
        Object.assign(obj, patch);
        this._pushState();
        this._render();
    }

    toggleEraser() {
        this._commitTextBox();
        this.state.tool = this.state.tool === "eraser" ? "pen" : "eraser";
    }

    selectShape(tool) {
        this._commitTextBox();
        this.state.tool = this.state.tool === tool ? "pen" : tool;
    }

    undo() {
        this._commitTextBox();
        if (this.undoStack.length <= 1) return;
        this.redoStack.push(this.undoStack.pop());
        this.objects = this._cloneObjects(this.undoStack[this.undoStack.length - 1]);
        this.state.selectedId = null;
        this._syncFlags();
        this._render();
    }

    redo() {
        this._commitTextBox();
        if (!this.redoStack.length) return;
        const next = this.redoStack.pop();
        this.undoStack.push(next);
        this.objects = this._cloneObjects(next);
        this.state.selectedId = null;
        this._syncFlags();
        this._render();
    }

    clearCanvas() {
        this._commitTextBox();
        if (!this.ctx || !this.canvasRef()) return;
        this.objects = [];
        this._bgImage = null;
        this.state.selectedId = null;
        this.redoStack = [];
        this._pushState();
        this._render();
    }

    save() {
        this._commitTextBox();
        if (!this.canvasRef()) return;
        const prevSelected = this.state.selectedId;
        this.state.selectedId = null;
        this._render();
        const dataUrl = this.canvasRef().toDataURL("image/png");
        this.state.selectedId = prevSelected;
        this._render();
        this.props.onSave?.(dataUrl);
        this.props.close?.();
    }

    removeDrawing() {
        this.state.textBox = null;
        this.props.onSave?.(null);
        this.props.close?.();
    }

    cancel() {
        this.state.textBox = null;
        this.props.close?.();
    }


    startResize(corner, ev) {
        if (ev.button !== undefined && ev.button !== 0) return;
        ev.preventDefault();
        ev.stopPropagation();
        const rect = this.state.dialogRect;
        if (!rect) return;

        this._resizeState = {
            corner,
            startX: ev.clientX,
            startY: ev.clientY,
            startRect: { ...rect },
        };

        this._onResizeMove = (e) => this._doResize(e);
        this._onResizeEnd = () => this._endResize();
        window.addEventListener("pointermove", this._onResizeMove);
        window.addEventListener("pointerup", this._onResizeEnd, { once: true });
    }

    _doResize(ev) {
        if (!this._resizeState) return;
        const { corner, startX, startY, startRect } = this._resizeState;
        const dx = ev.clientX - startX;
        const dy = ev.clientY - startY;
        const maxW = window.innerWidth - 20;
        const maxH = window.innerHeight - 20;

        let { top, left, width, height } = startRect;

        if (corner.includes("e")) {
            width = clamp(startRect.width + dx, MIN_DIALOG_WIDTH, maxW);
        }
        if (corner.includes("w")) {
            width = clamp(startRect.width - dx, MIN_DIALOG_WIDTH, maxW);
            left = startRect.left + (startRect.width - width);
        }
        if (corner.includes("s")) {
            height = clamp(startRect.height + dy, MIN_DIALOG_HEIGHT, maxH);
        }
        if (corner.includes("n")) {
            height = clamp(startRect.height - dy, MIN_DIALOG_HEIGHT, maxH);
            top = startRect.top + (startRect.height - height);
        }

        this.state.dialogRect = { top, left, width, height };
    }

    _endResize() {
        window.removeEventListener("pointermove", this._onResizeMove);
        this._resizeState = null;
        requestAnimationFrame(() => this._syncCanvasBufferToLayout());
    }

    _syncCanvasBufferToLayout() {
        const canvas = this.canvasRef();
        if (!canvas || !this.ctx) return;
        const rect = canvas.getBoundingClientRect();
        const newWidth = Math.max(1, Math.round(rect.width));
        const newHeight = Math.max(1, Math.round(rect.height));
        if (newWidth === canvas.width && newHeight === canvas.height) return;

        const scaleX = newWidth / canvas.width;
        const scaleY = newHeight / canvas.height;
        const scaleAvg = (scaleX + scaleY) / 2;

        this._scaleObjects(this.objects, scaleX, scaleY, scaleAvg);
        for (const snap of this.undoStack) this._scaleObjects(snap, scaleX, scaleY, scaleAvg);
        for (const snap of this.redoStack) this._scaleObjects(snap, scaleX, scaleY, scaleAvg);

        canvas.width = newWidth;
        canvas.height = newHeight;
        this._render();
    }

    _scaleObjects(list, sx, sy, sAvg) {
        for (const obj of list) {
            switch (obj.type) {
                case "pen":
                    obj.points.forEach((p) => { p.x *= sx; p.y *= sy; });
                    break;
                case "line": case "arrow": case "rectangle": case "ellipse": case "diamond":
                    obj.x0 *= sx; obj.x1 *= sx; obj.y0 *= sy; obj.y1 *= sy;
                    break;
                case "text":
                    obj.x *= sx; obj.y *= sy;
                    obj.fontSize *= sAvg;
                    obj.width = (obj.width || 0) * sx;
                    obj.height = (obj.height || 0) * sAvg;
                    break;
            }
            if (obj.lineWidth) obj.lineWidth *= sAvg;
        }
    }


    startDrag(ev) {
        if (ev.target.closest(".cy_sticky_notes_drawing_no_drag")) return;
        if (ev.button !== undefined && ev.button !== 0) return;
        ev.preventDefault();
        const rect = this.state.dialogRect;
        if (!rect) return;

        this._dragState = {
            startX: ev.clientX,
            startY: ev.clientY,
            startRect: { ...rect },
        };

        this._onDragMove = (e) => this._doDrag(e);
        this._onDragEnd = () => this._endDrag();
        window.addEventListener("pointermove", this._onDragMove);
        window.addEventListener("pointerup", this._onDragEnd, { once: true });
    }

    _doDrag(ev) {
        if (!this._dragState) return;
        const { startX, startY, startRect } = this._dragState;
        const dx = ev.clientX - startX;
        const dy = ev.clientY - startY;

        const top = clamp(startRect.top + dy, -startRect.height + 60, window.innerHeight - 40);
        const left = clamp(startRect.left + dx, -startRect.width + 60, window.innerWidth - 40);

        this.state.dialogRect = { ...this.state.dialogRect, top, left };
    }

    _endDrag() {
        window.removeEventListener("pointermove", this._onDragMove);
        this._dragState = null;
    }
}

StickyNoteDrawingDialog.template = "cyllo_web.StickyNoteDrawingDialog";
