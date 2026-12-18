# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cyllo(<https://www.cyllo.com>)
#    Author: Cyllo(<https://www.cyllo.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Arch-level data model for Studio ribbons (stable identity).

Why this module exists
----------------------
Ribbons used to be anonymous ``<div class="ribbon ribbon-top-right">`` nodes
carrying hardcoded ``position: absolute !important`` inline styles, and they were
located for update/delete by the positional xpath that
``ir_ui_view._cyllo_prepare_arch`` stamps into ``cy-xpath``
(``arch_tree.getpath(element)``, e.g. ``/form/sheet/div[2]``).

That had two consequences:

* every ribbon pinned itself to the same corner with the same inline style, so a
  second ribbon stacked exactly on top of the first;
* any add/delete shifted the ``[N]`` of its siblings, so saving ribbon #1 and
  then ribbon #2 wrote the second change onto the wrong node. The old code was
  aware of this and worked around it only for deletes, by sorting on
  ``extract_index()`` and replaying in reverse.

Here every ribbon instead carries a stable ``cy-ribbon-id`` and is addressed by
``//*[@cy-ribbon-id='...']``. Ids never shift, so order of operations stops
mattering.

Rendering
---------
Form and kanban both emit the native Odoo widget::

    <widget name="web_ribbon" cy-ribbon-id="rb_a1b2c3d4"
            title="Archived" bg_color="text-bg-danger" invisible="active"/>

which is the exact shape 134 core views already use (see
``addons/account/views/account_payment_view.xml``). ``<widget>`` has no
``_validate_tag_widget`` in ``ir_ui_view``, so the extra ``cy-ribbon-id``
attribute passes view validation untouched. The ``.rng`` files under
``odoo/addons/base/rng/`` do list a narrower attribute set for ``widget`` but
nothing loads them in 19 - they are vestigial.

Corner
------
``web_ribbon``'s template is a fixed ``<div class="ribbon ribbon-top-right">``
(``addons/web/static/src/views/widgets/ribbon/ribbon.xml``) with no corner prop,
and its stylesheet is scoped to ``.o_form_sheet:has(> .o_widget_web_ribbon)``.
Top-right is therefore the only corner the native widget can render, which is
what Cyllo wants. ``corner`` is still accepted on the wire so the payload shape
stays stable, but anything other than ``tr`` is rejected rather than silently
coerced.
"""
import random
import re
import string

from lxml import etree

from odoo import _
from odoo.exceptions import UserError

#: Attribute holding a ribbon's stable identity inside the arch.
RIBBON_ID_ATTR = "cy-ribbon-id"

#: Attribute marking a ribbon the master toggle switched off.
#:
#: The toggle used to delete every ribbon and re-create a blank one on the way
#: back, so switching it off and on lost the labels, colours and conditions the
#: user had set. A disabled ribbon stays in the arch instead, carrying
#: ``invisible="1"`` so end users never see it, with its real condition parked
#: in :data:`RIBBON_STASH_ATTR` until the toggle restores it. Same trick as
#: ``cy-studio-hidden`` in the form compiler: keep the node, hide it.
RIBBON_OFF_ATTR = "cy-ribbon-off"

#: Attribute holding a disabled ribbon's real ``invisible`` expression.
RIBBON_STASH_ATTR = "cy-ribbon-invisible"
RIBBON_ID_PREFIX = "rb_"
RIBBON_ID_CHARS = string.ascii_lowercase + string.digits
RIBBON_ID_LENGTH = 8
RIBBON_ID_RE = re.compile(r"^rb_[a-z0-9]{%d}$" % RIBBON_ID_LENGTH)

#: Name of the core view widget used to render a ribbon.
RIBBON_WIDGET_NAME = "web_ribbon"

#: Allowed ``bg_color`` values. Mirrors the Bootstrap text-bg-* helpers that
#: ``RibbonWidget`` documents; anything else is refused instead of being written
#: into the arch verbatim.
RIBBON_COLORS = (
    "text-bg-primary",
    "text-bg-secondary",
    "text-bg-success",
    "text-bg-danger",
    "text-bg-warning",
    "text-bg-info",
    "text-bg-light",
    "text-bg-dark",
)
DEFAULT_RIBBON_COLOR = "text-bg-danger"

#: Only corner ``web_ribbon`` can render (see module docstring).
RIBBON_CORNERS = ("tr",)
DEFAULT_RIBBON_CORNER = "tr"

#: A ribbon that is always shown. Deliberately NOT ``"False"``: an empty
#: expression means "no condition", which is what the panel's master toggle
#: creates, and it keeps ``invisible`` off the node entirely.
ALWAYS_VISIBLE = ""

#: Editor-only chrome that must never reach a saved arch. ``cy-xpath`` /
#: ``cy-template`` are stamped in by the editor's arch preparation, the ``t-*``
#: handlers are compiled in by the Studio compilers, and ``data-*`` mirrors are
#: written by the kanban ribbon branch of ``ir_ui_view``.
EDITOR_ONLY_ATTRS = (
    "cy-xpath",
    "cy-template",
    "data-ribbon",
    "data-selected",
    "data-drag",
    "data-restrict",
    "t-on-click",
    "t-att-class",
    "t-att-style",
    "t-ref",
)

#: Editor-only classes stripped from any label we round-trip.
EDITOR_ONLY_CLASSES = (
    "cy-studio-striped",
    "cy-studio-selected",
    "cy-ribbon-ghost",
    "sortable-ghost-source",
    "ui-sortable-handle",
)


def new_ribbon_id(existing=()):
    """Return a fresh ``rb_xxxxxxxx`` id not present in ``existing``.

    :param collection existing: ids already used in the view.
    :return: a new ribbon id.
    :rtype: str
    """
    existing = set(existing or ())
    while True:
        candidate = RIBBON_ID_PREFIX + "".join(
            random.choices(RIBBON_ID_CHARS, k=RIBBON_ID_LENGTH)
        )
        if candidate not in existing:
            return candidate


def is_ribbon_id(value):
    """Tell whether ``value`` looks like an id this module produced.

    :param str value: candidate id.
    :rtype: bool
    """
    return bool(value) and bool(RIBBON_ID_RE.match(value))


def ribbon_xpath(ribbon_id):
    """Return the xpath addressing one ribbon by its stable id.

    Deliberately id-based and never positional: see the module docstring for the
    index-drift this replaces.

    :param str ribbon_id: a ``rb_xxxxxxxx`` id.
    :return: an xpath expression selecting exactly that ribbon.
    :rtype: str
    :raise UserError: if ``ribbon_id`` is not a well-formed ribbon id.
    """
    if not is_ribbon_id(ribbon_id):
        raise UserError(_("Invalid ribbon identifier: %s", ribbon_id))
    # Single quotes are safe: the id charset is [a-z0-9_] only.
    return "//*[@%s='%s']" % (RIBBON_ID_ATTR, ribbon_id)


def normalise_color(color):
    """Clamp ``color`` to the ``text-bg-*`` allow-list.

    :param str color: requested background class.
    :return: a safe class name.
    :rtype: str
    :raise UserError: if a non-empty colour is outside the allow-list.
    """
    if not color:
        return DEFAULT_RIBBON_COLOR
    color = color.strip()
    if color not in RIBBON_COLORS:
        raise UserError(
            _("Unsupported ribbon colour %(color)s. Allowed: %(allowed)s",
              color=color, allowed=", ".join(RIBBON_COLORS))
        )
    return color


def normalise_corner(corner):
    """Validate ``corner`` against what ``web_ribbon`` can actually render.

    :param str corner: requested corner.
    :return: a supported corner.
    :rtype: str
    :raise UserError: for any corner the native widget cannot render.
    """
    if not corner:
        return DEFAULT_RIBBON_CORNER
    corner = corner.strip()
    if corner not in RIBBON_CORNERS:
        raise UserError(
            _("Ribbons can only be placed top-right in Cyllo (requested: %s).",
              corner)
        )
    return corner


def normalise_invisible(expression):
    """Normalise a ribbon condition to either an expression or ``ALWAYS_VISIBLE``.

    The JS side sends ``""``/``None``/``"null"``/``"undefined"``/``"False"`` for
    "no condition"; they all collapse to ``ALWAYS_VISIBLE`` so the attribute is
    dropped from the node rather than written as a constant.

    :param str expression: raw condition.
    :return: the condition, or ``""`` when the ribbon is always visible.
    :rtype: str
    """
    if expression is None:
        return ALWAYS_VISIBLE
    expression = str(expression).strip()
    if expression in ("", "null", "undefined", "False", "false", "0"):
        return ALWAYS_VISIBLE
    return expression


def normalise_label(label):
    """Return a non-empty, whitespace-collapsed ribbon label.

    No manual escaping here on purpose: the node is built with lxml and the
    value is set through ``Element.set()``, which escapes on serialisation.
    Hand-rolled f-string XML (what the previous implementation did) is what made
    escaping a per-call responsibility in the first place.

    :param str label: raw label.
    :rtype: str
    """
    label = re.sub(r"\s+", " ", (label or "")).strip()
    return label or _("Ribbon")


def strip_editor_attrs(node):
    """Remove editor-only attributes and classes from ``node`` in place.

    Keeps the OWL directives and Studio chrome the editor injects out of the
    saved arch - the same leak class as the footer bug.

    :param node: an lxml element.
    :return: the same node, cleaned.
    """
    for attr in EDITOR_ONLY_ATTRS:
        node.attrib.pop(attr, None)
    classes = (node.get("class") or "").split()
    if classes:
        kept = [c for c in classes if c not in EDITOR_ONLY_CLASSES]
        if kept:
            node.set("class", " ".join(kept))
        else:
            node.attrib.pop("class", None)
    for child in node.iterdescendants():
        for attr in EDITOR_ONLY_ATTRS:
            child.attrib.pop(attr, None)
    return node


def build_ribbon_node(ribbon):
    """Build the arch node for one ribbon.

    Both form and kanban emit the same native widget; only where the node is
    grafted differs, which is the caller's business.

    :param dict ribbon: ``{id, string, color, invisible, corner}``. ``id`` may be
        absent/``None``, in which case a fresh one is generated.
    :return: an lxml ``<widget name="web_ribbon">`` element.
    """
    ribbon_id = ribbon.get("id")
    if not is_ribbon_id(ribbon_id):
        ribbon_id = new_ribbon_id()
    node = etree.Element("widget")
    node.set("name", RIBBON_WIDGET_NAME)
    node.set(RIBBON_ID_ATTR, ribbon_id)
    node.set("title", normalise_label(ribbon.get("string")))
    node.set("bg_color", normalise_color(ribbon.get("color")))
    # corner is validated for the error message even though tr is implicit in
    # the widget's own template.
    normalise_corner(ribbon.get("corner"))
    invisible = normalise_invisible(ribbon.get("invisible"))
    if ribbon.get("disabled"):
        # Park the real condition and render the node inert: invisible="1" is
        # dropped outright by the core compiler, so end users see nothing.
        node.set(RIBBON_OFF_ATTR, "1")
        if invisible:
            node.set(RIBBON_STASH_ATTR, invisible)
        node.set("invisible", "1")
    elif invisible:
        node.set("invisible", invisible)
    return node


def is_ribbon_node(node):
    """Tell whether ``node`` is a ribbon, new-style or legacy.

    Legacy ribbons are the pre-``cy-ribbon-id`` ``<div class="ribbon ...">``
    nodes still present in views saved by earlier Studio versions; they are
    recognised so they can be listed and adopted rather than orphaned.

    :param node: an lxml element.
    :rtype: bool
    """
    if not isinstance(getattr(node, "tag", None), str):
        return False
    if node.tag == "widget" and node.get("name") == RIBBON_WIDGET_NAME:
        return True
    if node.tag == "div" and "ribbon" in (node.get("class") or "").split():
        return True
    return False


def read_ribbon_node(node, order=0, readonly=False):
    """Read one ribbon node into the dict shape the panel and routes exchange.

    Handles both the native widget and the legacy div, so a view can be listed
    before it has ever been re-saved through the new endpoint.

    :param node: an lxml element for which :func:`is_ribbon_node` is True.
    :param int order: position of the ribbon within the view.
    :param bool readonly: True when the node comes from a non-studio view.
    :rtype: dict
    """
    legacy = node.tag == "div"
    if legacy:
        span = next((c for c in node.iter("span")), None)
        label = (span.text if span is not None else node.text) or ""
        colour = (span.get("class") if span is not None else "") or ""
        colour = next(
            (c for c in colour.split() if c in RIBBON_COLORS),
            DEFAULT_RIBBON_COLOR,
        )
    else:
        label = node.get("title") or node.get("text") or ""
        colour = node.get("bg_color") or DEFAULT_RIBBON_COLOR
        if colour not in RIBBON_COLORS:
            colour = DEFAULT_RIBBON_COLOR
    disabled = bool(node.get(RIBBON_OFF_ATTR))
    if disabled:
        # invisible is the inert "1" we wrote; the real condition was parked.
        invisible = node.get(RIBBON_STASH_ATTR)
    else:
        # The kanban branch of ir_ui_view moves `invisible` to `data-invisible`,
        # so accept either when reading back a prepared arch.
        invisible = node.get("invisible")
        if invisible is None:
            invisible = node.get("data-invisible")
    return {
        "id": node.get(RIBBON_ID_ATTR) or None,
        "string": normalise_label(label),
        "color": colour,
        "invisible": normalise_invisible(invisible),
        "corner": DEFAULT_RIBBON_CORNER,
        "order": order,
        "legacy": legacy,
        "readonly": readonly,
        "disabled": disabled,
    }


def find_ribbon_nodes(root):
    """Return every ribbon node under ``root`` in document order.

    :param root: an lxml element (an arch, or a ``<data>`` studio arch).
    :rtype: list
    """
    if root is None:
        return []
    return [node for node in root.iter() if is_ribbon_node(node)]


def find_ribbon_by_id(root, ribbon_id):
    """Return the ribbon node carrying ``ribbon_id``, or ``None``.

    :param root: an lxml element to search.
    :param str ribbon_id: a ``rb_xxxxxxxx`` id.
    :rtype: lxml element or None
    """
    if root is None or not is_ribbon_id(ribbon_id):
        return None
    matches = root.xpath(".%s" % ribbon_xpath(ribbon_id))
    return matches[0] if matches else None


def validate_ribbons(ribbons):
    """Refuse ribbon sets the canvas cannot render unambiguously.

    ``web_ribbon`` only renders top-right, so any two ribbons that can be on
    screen at once sit in exactly the same place. A second unconditioned ribbon
    is therefore always a mistake and is rejected rather than silently stacked.

    :param list ribbons: dicts as sent by the panel, in display order.
    :raise UserError: on a duplicate unconditioned ribbon or a duplicate id.
    """
    seen_ids = set()
    unconditioned = 0
    for ribbon in ribbons:
        ribbon_id = ribbon.get("id")
        if ribbon_id:
            if ribbon_id in seen_ids:
                raise UserError(
                    _("Duplicate ribbon identifier %s.", ribbon_id)
                )
            seen_ids.add(ribbon_id)
        normalise_corner(ribbon.get("corner"))
        if ribbon.get("disabled"):
            # Switched off: it occupies no corner, so it cannot clash.
            continue
        if not normalise_invisible(ribbon.get("invisible")):
            unconditioned += 1
            if unconditioned > 1:
                raise UserError(_(
                    "Only one ribbon can be shown unconditionally: ribbons are "
                    "always placed top-right, so a second ribbon without a "
                    "'Visible if' condition would sit on top of the first. Add "
                    "a condition to %s, or remove it.",
                    normalise_label(ribbon.get("string")),
                ))


def overlapping_ribbons(ribbons):
    """Return the ribbons that may be visible at the same time as another.

    Advisory only - the panel renders these as warnings. ``validate_ribbons``
    is what actually refuses a save.

    :param list ribbons: dicts as sent by the panel, in display order.
    :return: list of ids that share the corner with an earlier ribbon and whose
        condition does not obviously exclude it.
    :rtype: list
    """
    warned = []
    conditions = []
    for ribbon in ribbons:
        if ribbon.get("disabled"):
            continue
        invisible = normalise_invisible(ribbon.get("invisible"))
        # No condition, and something already occupies the corner.
        if conditions and not invisible:
            warned.append(ribbon.get("id"))
        # Identical conditions are necessarily simultaneously true/false.
        elif invisible and invisible in conditions:
            warned.append(ribbon.get("id"))
        conditions.append(invisible)
    return [rid for rid in warned if rid]


#: Candidate graft points per view type, most specific first. Form ribbons live
#: inside ``<sheet>`` (112 of ~140 core ``web_ribbon`` uses); kanban ribbons live
#: inside the card template, which this build spells ``t-name="card"`` (164 uses,
#: zero ``kanban-box``) - see ``addons/hr_recruitment/views/hr_applicant_views.xml``
#: for a shipped kanban ``web_ribbon``.
RIBBON_ANCHORS = {
    "form": ("//sheet", "//form"),
    "kanban": ("//t[@t-name='card']", "//t[@t-name='kanban-box']", "//kanban"),
}


def ribbon_anchor(view_type, base_arch):
    """Return where ribbons should be grafted for this view.

    Falls back through :data:`RIBBON_ANCHORS` so a sheet-less form or an
    older kanban template still gets a valid anchor.

    Kanban ribbons go *before* the card's first child rather than at the end of
    it. Every core kanban that ships a ribbon writes it as the first node of
    ``<t t-name="card">`` (hr_recruitment, product.document, crm.team.member,
    ...), and core's own stylesheet relies on that order::

        .ribbon:not(.o_invisible_modifier) ~ .oe_title { margin-right: 100px; }

    Appending instead left the ribbon trailing the card content, where it was
    laid out as the last flex item of ``.o_kanban_record`` and ended up under
    the card rather than across its corner.

    :param str view_type: ``form`` or ``kanban``.
    :param base_arch: lxml root of the *base* (inherited) view arch.
    :return: ``(xpath expression, position)`` for the inheriting block.
    :rtype: tuple
    :raise UserError: if the view type is unsupported or no anchor matches.
    """
    candidates = RIBBON_ANCHORS.get(view_type)
    if not candidates:
        raise UserError(
            _("Ribbons are only supported on form and kanban views (got %s).",
              view_type)
        )
    for candidate in candidates:
        if base_arch is None or not base_arch.xpath(candidate):
            continue
        if view_type == "kanban" and base_arch.xpath("%s/*" % candidate):
            return "%s/*[1]" % candidate, "before"
        return candidate, "inside"
    raise UserError(
        _("Could not find a place to put the ribbon in this %s view.",
          view_type)
    )


def remove_ribbon_nodes(studio_root):
    """Drop every ribbon node from a Studio arch, pruning emptied xpath blocks.

    Sync rewrites the whole ribbon set in one go, so the previous nodes are
    cleared first. Only the Studio view's own arch is touched - ribbons coming
    from the base view or other modules are never editable and never removed.

    :param studio_root: lxml root of the Studio view ``arch_base`` (a ``<data>``).
    :return: number of ribbon nodes removed.
    :rtype: int
    """
    removed = 0
    for node in find_ribbon_nodes(studio_root):
        parent = node.getparent()
        if parent is None:
            continue
        parent.remove(node)
        removed += 1
    # An <xpath> block that only ever held ribbons is now empty: drop it so the
    # arch does not accumulate inert blocks on every save.
    for block in list(studio_root.xpath("//xpath")):
        if len(block) == 0 and not (block.text or "").strip():
            block.getparent().remove(block)
    return removed


def build_ribbon_block(view_type, base_arch, ribbons):
    """Build the single ``<xpath>`` block carrying every ribbon, in order.

    One block for the whole set is what makes add/update/delete/reorder a single
    write with no positional addressing anywhere.

    :param str view_type: ``form`` or ``kanban``.
    :param base_arch: lxml root of the base view arch, used to pick the anchor.
    :param list ribbons: ordered ribbon dicts to emit.
    :return: an ``<xpath>`` element, or ``None`` when there is nothing to emit.
    """
    if not ribbons:
        return None
    expr, position = ribbon_anchor(view_type, base_arch)
    block = etree.Element("xpath")
    block.set("expr", expr)
    block.set("position", position)
    for ribbon in ribbons:
        block.append(build_ribbon_node(ribbon))
    return block
