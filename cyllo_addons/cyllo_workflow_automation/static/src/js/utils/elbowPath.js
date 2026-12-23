/** @odoo-module */

/**
 * Structured (orthogonal) connections for the workflow canvas.
 *
 * A connection is a polyline of horizontal and vertical legs with rounded corners.
 * It leaves the output port to the right, and enters the input port from the left.
 * When the direct route would run under another node card, it detours through the
 * gap between the two cards, so a line never disappears behind a node and always
 * reads as coming from the port it belongs to.
 */

const STUB = 24; // horizontal stub out of an output / into an input (px)
const PAD = 2;   // clearance used when testing a leg against a node box (px)

/**
 * Rounded polyline through `points`: every corner is replaced by a quadratic curve of
 * at most `radius` px, never longer than half of either adjacent leg.
 */
export function roundedPolyline(points, radius = 12) {
    const pts = [];
    for (const p of points) {
        const last = pts[pts.length - 1];
        if (!last || last.x !== p.x || last.y !== p.y) {
            pts.push(p);
        }
    }
    if (pts.length < 2) {
        return "";
    }
    let d = `M ${pts[0].x} ${pts[0].y}`;
    for (let i = 1; i < pts.length - 1; i++) {
        const prev = pts[i - 1], vertex = pts[i], next = pts[i + 1];
        const lenIn = Math.hypot(vertex.x - prev.x, vertex.y - prev.y);
        const lenOut = Math.hypot(next.x - vertex.x, next.y - vertex.y);
        const r = Math.min(radius, lenIn / 2, lenOut / 2);
        if (r < 0.5) {
            d += ` L ${vertex.x} ${vertex.y}`;
            continue;
        }
        const a = { x: vertex.x - ((vertex.x - prev.x) / lenIn) * r, y: vertex.y - ((vertex.y - prev.y) / lenIn) * r };
        const b = { x: vertex.x + ((next.x - vertex.x) / lenOut) * r, y: vertex.y + ((next.y - vertex.y) / lenOut) * r };
        d += ` L ${a.x} ${a.y} Q ${vertex.x} ${vertex.y} ${b.x} ${b.y}`;
    }
    const end = pts[pts.length - 1];
    return `${d} L ${end.x} ${end.y}`;
}

/** Does the axis-aligned leg a→b pass through the box (with PAD clearance)? */
function legHitsBox(a, b, box) {
    const minX = Math.min(a.x, b.x), maxX = Math.max(a.x, b.x);
    const minY = Math.min(a.y, b.y), maxY = Math.max(a.y, b.y);
    return maxX > box.left - PAD && minX < box.right + PAD
        && maxY > box.top - PAD && minY < box.bottom + PAD;
}

/** The node whose port sits at (x, y): the output on its right edge, or the input on its left edge. */
function findBox(boxes, x, y, side) {
    return boxes.find((b) => {
        const edge = side === "right" ? b.right : b.left;
        return Math.abs(edge - x) <= 8 && y >= b.top - 2 && y <= b.bottom + 2;
    }) || null;
}

/**
 * Route points of a connection from (x1, y1) (output) to (x2, y2) (input).
 *
 * @param {number} x1
 * @param {number} y1
 * @param {number} x2
 * @param {number} y2
 * @param {Array<{left:number,top:number,right:number,bottom:number}>} boxes node boxes (canvas px)
 * @returns {Array<{x:number,y:number}>}
 */
export function routePoints(x1, y1, x2, y2, boxes = []) {
    const source = findBox(boxes, x1, y1, "right");
    const target = findBox(boxes, x2, y2, "left");
    const others = boxes.filter((b) => b !== source && b !== target);

    // 1. the direct elbow: horizontal, vertical at the middle, horizontal
    const midX = x1 + (x2 - x1) / 2;
    const elbow = [{ x: x1, y: y1 }, { x: midX, y: y1 }, { x: midX, y: y2 }, { x: x2, y: y2 }];
    const legs = (pts) => pts.slice(1).map((p, i) => [pts[i], p]);
    const direct = legs(elbow).every(([a, b]) => others.every((box) => !legHitsBox(a, b, box)));
    if (direct && x2 >= x1 + 2 * STUB) {
        return elbow;
    }

    // 2. detour: out to the right, across at a lane y, back in from the left.
    // Candidate lanes: the gap between the two cards, then just below / above every card.
    const detour = (yMid) => [
        { x: x1, y: y1 },
        { x: x1 + STUB, y: y1 },
        { x: x1 + STUB, y: yMid },
        { x: x2 - STUB, y: yMid },
        { x: x2 - STUB, y: y2 },
        { x: x2, y: y2 },
    ];
    const lanes = [];
    if (source && target) {
        if (target.top >= source.bottom) {
            lanes.push((source.bottom + target.top) / 2);
        } else if (source.top >= target.bottom) {
            lanes.push((target.bottom + source.top) / 2);
        }
    }
    if (boxes.length) {
        lanes.push(Math.max(...boxes.map((b) => b.bottom)) + STUB);
        lanes.push(Math.min(...boxes.map((b) => b.top)) - STUB);
    } else {
        lanes.push((y1 + y2) / 2);
    }
    const clear = (pts) => legs(pts).every(([a, b]) => others.every((box) => !legHitsBox(a, b, box)));
    const best = lanes.find((y) => clear(detour(y)));
    return detour(best !== undefined ? best : lanes[0]);
}

/** SVG path data of a connection (see routePoints). */
export function routeConnection(x1, y1, x2, y2, boxes = [], radius = 12) {
    return roundedPolyline(routePoints(x1, y1, x2, y2, boxes), radius);
}
