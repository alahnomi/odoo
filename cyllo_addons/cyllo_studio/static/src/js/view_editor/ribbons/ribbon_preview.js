/** @odoo-module **/

/**
 * Which ribbon the Studio canvas draws.
 *
 * Every ribbon is top-right, so a view carrying several of them piles them all
 * into the same corner. The canvas therefore shows exactly one at a time and
 * the Ribbons panel picks which.
 *
 * The choice lives in sessionStorage rather than in the panel's own state
 * because the panel is not always mounted: leaving Edit View unmounts it, and
 * the form is still rendered by the Studio compilers. Keeping the choice here
 * means the same ribbon is on screen before and after clicking Edit View,
 * instead of the preview falling back to "whichever condition happens to be
 * true" and the editor to "the first one".
 *
 * None of this reaches the arch, and none of it exists outside a Studio
 * session: the compilers that consume it ship in cyllo_studio.assets_backend,
 * which is stripped from the webclient bundle elsewhere.
 */

/** sessionStorage key holding the chosen ribbon id. */
export const RIBBON_SOLO_KEY = "cy-ribbon-solo";

/** CSS class taking a ribbon off the canvas without moving its siblings. */
export const RIBBON_HIDDEN_CLASS = "cy-ribbon-hidden-preview";

/** CSS selector matching a ribbon in an arch: native widget or legacy div. */
const RIBBON_SELECTOR = 'widget[name="web_ribbon"], div.ribbon';

/**
 * Read the chosen ribbon id.
 *
 * @returns {string|null}
 */
export function getSoloRibbonId() {
    try {
        return sessionStorage.getItem(RIBBON_SOLO_KEY) || null;
    } catch {
        // Private browsing and friends: fall back to "first ribbon wins".
        return null;
    }
}

/**
 * Remember which ribbon the canvas should draw.
 *
 * @param {string|null} ribbonId
 */
export function setSoloRibbonId(ribbonId) {
    try {
        if (ribbonId) {
            sessionStorage.setItem(RIBBON_SOLO_KEY, ribbonId);
        } else {
            sessionStorage.removeItem(RIBBON_SOLO_KEY);
        }
    } catch {
        // Nothing to do: the panel still toggles the classes live.
    }
}

/**
 * Tell whether this ribbon node must be kept off the canvas.
 *
 * Falls back to "the first ribbon of the arch wins" when no choice has been
 * made yet, or when the stored id belongs to another view - ids are unique, so
 * a stale one simply matches nothing and corrects itself.
 *
 * @param {Element} node - Arch node of a ribbon.
 * @returns {boolean}
 */
export function isRibbonPreviewHidden(node) {
    const chosen = getSoloRibbonId();
    const id = node.getAttribute("cy-ribbon-id");
    const siblings = ribbonsOf(node);
    if (chosen && siblings.some((ribbon) => ribbon.getAttribute("cy-ribbon-id") === chosen)) {
        return id !== chosen;
    }
    return siblings.length > 1 && siblings[0] !== node;
}

/**
 * Every ribbon of the arch subtree this node belongs to, in document order.
 *
 * Climbs to the node's own root rather than querying `ownerDocument`: the
 * compilers work on a `cloneNode(true)` of the arch, so the document still
 * holds the originals and identity comparisons against them would never match.
 *
 * @param {Element} node
 * @returns {Element[]}
 */
function ribbonsOf(node) {
    let root = node;
    while (root.parentNode) {
        root = root.parentNode;
    }
    if (!root.querySelectorAll) {
        return [node];
    }
    return [...root.querySelectorAll(RIBBON_SELECTOR)].filter(
        (ribbon) => !ribbon.getAttribute("cy-ribbon-off")
    );
}
