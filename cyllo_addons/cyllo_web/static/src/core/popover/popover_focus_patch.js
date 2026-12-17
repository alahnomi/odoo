/** @odoo-module **/

/**
 * Keep the page in place when a popover takes and gives back the focus.
 *
 * Popovers are mounted at the end of the web client and moved next to their
 * target only after they are rendered. The popover service activates the first
 * tabbable element of the new popover. At that moment the popover is still at
 * its temporary off-screen position, so the browser scrolls the page (or the
 * visual viewport, when the page is zoomed in) to that position. The popover is
 * then positioned next to its target, but the view has already jumped.
 *
 * Closing a popover has the same problem in reverse: the focus is restored to
 * the element that was active before the popover opened, and focusing it again
 * scrolls the page, even though the user never left that part of the view.
 *
 * The focus calls live in web's `useActiveElement` hook, which cannot be
 * patched directly. Scrolling is therefore disabled only around those two
 * focus transitions:
 * - when an element of a popover is focused before the popover is positioned
 *   (`usePosition` sets top/left once the popover is in place); and
 * - when the element that was active before that popover opened gets its focus
 *   back once.
 * Any other focus keeps the normal scroll-into-view behaviour.
 */
const nativeFocus = HTMLElement.prototype.focus;
const restoreTargets = new WeakSet();

HTMLElement.prototype.focus = function (options = {}) {
    const popover = this.closest?.(".o_popover");
    if (popover && !popover.style.top) {
        const previousActiveElement = document.activeElement;
        if (
            previousActiveElement &&
            previousActiveElement !== this &&
            previousActiveElement !== document.body
        ) {
            restoreTargets.add(previousActiveElement);
        }
        options = { ...options, preventScroll: true };
    } else if (restoreTargets.has(this)) {
        restoreTargets.delete(this);
        options = { ...options, preventScroll: true };
    }
    return nativeFocus.call(this, options);
};
