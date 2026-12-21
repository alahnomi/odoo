# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cyllo(<https://www.cyllo.com>)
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
"""Small Markdown -> HTML renderer for Discuss messages.

The chatbot answers in Markdown.  Discuss stores HTML, and Odoo does not ship
a Python Markdown implementation, so this module converts the common subset
used by the assistant (paragraphs, headings, lists, tables, code, links and
inline emphasis) and escapes everything else.  It is deliberately not a full
CommonMark parser: it only needs to produce safe, readable message bodies.

The renderer is also used by the chat widget's server-side Discuss bridge; the
browser keeps using the vendored marked.js for its richer rendering.
"""
import re

from markupsafe import Markup, escape

_FENCE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})\s*([\w+-]*)\s*$')
_HEADING_RE = re.compile(r'^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$')
_HR_RE = re.compile(r'^ {0,3}([-*_])(?:\s*\1){2,}\s*$')
_LIST_RE = re.compile(r'^\s{0,3}([-*+]|\d+[.)])\s+(.*)$')
_TABLE_SEP_CELL_RE = re.compile(r'^:?-{1,}:?$')
_INSTALL_RE = re.compile(r'\[\[install:([^|\]]+)\|([^\]]+)\]\]')
_INLINE_CODE_RE = re.compile(r'`([^`\n]+)`')
_IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)\)')
_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)\s]+)\)')
_MENTION_RE = re.compile(r'@\[([^\]]+)\]')
_EMPTY_PARAGRAPH_RE = re.compile(r'<p>\s*</p>')


def markdown_to_html(text):
    """Return *text* rendered as safe HTML (a :class:`markupsafe.Markup`)."""
    if not text:
        return Markup('')
    lines = str(text).replace('\r\n', '\n').replace('\r', '\n').split('\n')
    parts = []
    index = 0
    total = len(lines)

    while index < total:
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        fence = _FENCE_RE.match(line)
        if fence:
            index, block = _render_fence(lines, index, fence)
            parts.append(block)
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            parts.append(f'<h{level}>{_inline(heading.group(2))}</h{level}>')
            index += 1
            continue

        if _HR_RE.match(line):
            parts.append('<hr/>')
            index += 1
            continue

        if stripped.startswith('>'):
            index, block = _render_blockquote(lines, index)
            parts.append(block)
            continue

        if '|' in line and index + 1 < total and _is_table_separator(lines[index + 1]):
            index, block = _render_table(lines, index)
            parts.append(block)
            continue

        if _LIST_RE.match(line):
            index, block = _render_list(lines, index)
            parts.append(block)
            continue

        index, block = _render_paragraph(lines, index)
        parts.append(block)

    return Markup(_EMPTY_PARAGRAPH_RE.sub('', ''.join(parts)))


def _render_fence(lines, index, fence):
    marker = fence.group(1)[0]
    language = fence.group(2)
    index += 1
    code_lines = []
    closing = re.compile(r'^ {0,3}' + re.escape(marker) + r'{3,}\s*$')
    while index < len(lines) and not closing.match(lines[index]):
        code_lines.append(lines[index])
        index += 1
    if index < len(lines):
        index += 1
    css_class = f' class="language-{language}"' if language else ''
    code = escape('\n'.join(code_lines))
    return index, f'<pre><code{css_class}>{code}</code></pre>'


def _render_blockquote(lines, index):
    quote_lines = []
    while index < len(lines) and lines[index].strip().startswith('>'):
        quote_lines.append(re.sub(r'^\s*>\s?', '', lines[index]))
        index += 1
    inner = markdown_to_html('\n'.join(quote_lines))
    # Not a <blockquote>: Odoo treats every blockquote in a message body as a
    # quoted reply and collapses it behind an ellipsis.  The assistant's
    # blockquotes are part of the answer, so use a plain styled container.
    return index, f'<div class="cy_ai_quote">{inner}</div>'


def _render_list(lines, index):
    first = _LIST_RE.match(lines[index])
    ordered = first.group(1)[0].isdigit()
    tag = 'ol' if ordered else 'ul'
    items = []
    while index < len(lines):
        match = _LIST_RE.match(lines[index])
        if not match:
            if lines[index].strip() and lines[index][:1] in (' ', '\t'):
                if items:
                    items[-1] += '\n' + lines[index].strip()
                index += 1
                continue
            break
        items.append(match.group(2))
        index += 1
        # Continuation lines of the same item (indented, not a new bullet).
        while (
            index < len(lines)
            and lines[index].strip()
            and lines[index][:1] in (' ', '\t')
            and not _LIST_RE.match(lines[index])
        ):
            items[-1] += '\n' + lines[index].strip()
            index += 1
    if not items:
        return index, ''
    html_items = ''.join(
        f'<li>{_inline(item).replace(chr(10), "<br/>")}</li>' for item in items
    )
    return index, f'<{tag}>{html_items}</{tag}>'


def _render_paragraph(lines, index):
    paragraph = [lines[index].strip()]
    index += 1
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            break
        if (
            _HEADING_RE.match(line)
            or _FENCE_RE.match(line)
            or _HR_RE.match(line)
            or stripped.startswith('>')
            or _LIST_RE.match(line)
            or (
                '|' in line
                and index + 1 < len(lines)
                and _is_table_separator(lines[index + 1])
            )
        ):
            break
        paragraph.append(stripped)
        index += 1
    body = '<br/>'.join(_inline(part) for part in paragraph)
    return index, f'<p>{body}</p>'


def _render_table(lines, index):
    header = _split_row(lines[index])
    alignments = _table_alignments(lines[index + 1])
    index += 2
    rows = []
    while index < len(lines) and lines[index].strip() and '|' in lines[index]:
        rows.append(_split_row(lines[index]))
        index += 1

    def cell(tag, value, column):
        alignment = alignments[column] if column < len(alignments) else ''
        style = f' style="text-align: {alignment}"' if alignment else ''
        return f'<{tag}{style}>{_inline(value)}</{tag}>'

    rendered = [
        # The AI chat screen wraps every table in this scroll container and
        # styles the table itself through `.cy_ai_discuss_message`.  Reuse the
        # same markup so Discuss and the chat screen look identical.
        '<div class="cy_ai_table_scroll">',
        '<table>',
        '<thead><tr>',
        ''.join(cell('th', value, column) for column, value in enumerate(header)),
        '</tr></thead>',
    ]
    if rows:
        rendered.append('<tbody>')
        for row in rows:
            rendered.append('<tr>')
            rendered.extend(
                cell('td', row[column] if column < len(row) else '', column)
                for column in range(len(header))
            )
            rendered.append('</tr>')
        rendered.append('</tbody>')
    rendered.append('</table></div>')
    return index, ''.join(rendered)


def _is_table_separator(line):
    if '-' not in line:
        return False
    cells = _split_row(line)
    return bool(cells) and all(_TABLE_SEP_CELL_RE.match(cell) for cell in cells)


def _table_alignments(line):
    alignments = []
    for cell in _split_row(line):
        left = cell.startswith(':')
        right = cell.endswith(':')
        if left and right:
            alignments.append('center')
        elif right:
            alignments.append('right')
        elif left:
            alignments.append('left')
        else:
            alignments.append('')
    return alignments


def _split_row(line):
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|'):
        line = line[:-1]
    cells = re.split(r'(?<!\\)\|', line)
    return [cell.strip().replace('\\|', '|') for cell in cells]


def _inline(text):
    """Render inline Markdown, escaping all HTML from the model first."""
    text = str(escape(text))

    # Inline code is protected before emphasis/link replacements so that its
    # content is never interpreted as markup.
    code_spans = []

    def _save_code(match):
        code_spans.append(match.group(1))
        return f'\x00{len(code_spans) - 1}\x00'

    text = _INLINE_CODE_RE.sub(_save_code, text)

    # Images are reduced to their alt text: Discuss has no place to render an
    # arbitrary remote picture from an LLM answer.
    text = _IMAGE_RE.sub(r'\1', text)
    text = _LINK_RE.sub(_render_link, text)

    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'__(.+?)__', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)', r'<em>\1</em>', text)
    text = re.sub(r'(?<!_)_(?!\s)(.+?)(?<!\s)_(?!_)', r'<em>\1</em>', text)
    text = re.sub(r'~~(.+?)~~', r'<del>\1</del>', text)

    # Chat-only markers from the assistant prompt: charts have no renderer in
    # Discuss.  Install markers become the same call-to-action the chat screen
    # renders; the click is handled by the Discuss message patch.
    text = text.replace('[[chart]]', '')
    text = _INSTALL_RE.sub(_render_install_marker, text)
    text = _MENTION_RE.sub(_render_mention_pill, text)

    for position, code in enumerate(code_spans):
        text = text.replace(f'\x00{position}\x00', f'<code>{code}</code>')
    return text


def _install_button(label, search):
    """The chat screen's Install button, as an anchor Discuss can store.

    ``mail.message.body`` sanitizes ``<button>`` tags away, so the button is an
    anchor styled with Bootstrap's button classes.  Its value attribute keeps
    the app search term for the click handler; the visible label stays human
    readable.
    """
    return (
        '<a href="#" value="' + search + '" '
        'class="btn btn-primary btn-sm cy_ai_install_btn">'
        '<i class="ri-download-2-line me-1"></i>Install ' + label + '</a>'
    )


def _render_install_marker(match):
    return _install_button(match.group(1).strip(), match.group(2).strip())


def _render_mention_pill(match):
    """Render the assistant's "@[Name → Record]" mention like the chat screen."""
    name, _, record = match.group(1).partition(' → ')
    pill = (
        '<span class="cy_ai_inline_mention_pill">'
        '<i class="ri-at-line"></i>'
        f'{name.strip()}'
    )
    if record.strip():
        pill += (
            '<i class="cy_ai_chip_sep ri-arrow-right-line"></i>'
            f'{record.strip()}'
        )
    return pill + '</span>'


def _render_link(match):
    label, url = match.group(1), match.group(2)
    # The assistant sometimes emits the install CTA as a plain link.  The chat
    # screen upgrades those links to buttons as well.
    if url.startswith('#') and label.strip().lower().startswith('install '):
        return _install_button(
            label.strip()[len('install '):].strip(),
            label.strip()[len('install '):].strip(),
        )
    # Only schemes that are safe in a message body.  The URL is already
    # HTML-escaped by markupsafe, so it cannot break out of the attribute.
    if not re.match(r'^(https?://|mailto:|/odoo\b|#)', url, re.IGNORECASE):
        return label
    return (
        f'<a href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>'
    )
