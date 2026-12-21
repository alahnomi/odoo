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
"""Page-aware chunking: every chunk keeps its page number and nearest heading
so a retrieved excerpt can always be cited as "document, page N"."""
import re

CHUNK_CHARS = 1200
MIN_CHUNK_CHARS = 30
_HEADING = re.compile(r'^\s{0,3}#{1,6}\s+(.*\S)\s*$')


def chunk_pages(pages, size=CHUNK_CHARS):
    """``pages``: iterable of objects with ``page_no`` and ``text``.
    Returns ``[{page_no, heading, text}]``. Splits on blank lines, packing
    paragraphs up to ``size``; an oversized paragraph is cut on line, then
    hard, boundaries. Table rows stay on whole lines."""
    out = []
    for page in pages:
        heading, buf = '', ''

        def flush():
            nonlocal buf
            text = buf.strip()
            if len(text) >= MIN_CHUNK_CHARS:
                out.append({'page_no': page.page_no, 'heading': heading, 'text': text})
            buf = ''

        for para in re.split(r'\n\s*\n', page.text or ''):
            para = para.strip()
            if not para:
                continue
            match = _HEADING.match(para.splitlines()[0])
            if match:
                flush()
                heading = match.group(1)[:200]
            for piece in _split_long(para, size):
                if len(buf) + len(piece) + 2 > size:
                    flush()
                buf += piece + '\n\n'
        flush()
    return out


def _split_long(text, size):
    if len(text) <= size:
        return [text]
    pieces, cur = [], ''
    for line in text.splitlines():
        while len(line) > size:
            if cur:
                pieces.append(cur)
                cur = ''
            pieces.append(line[:size])
            line = line[size:]
        if len(cur) + len(line) + 1 > size:
            pieces.append(cur)
            cur = ''
        cur += line + '\n'
    if cur.strip():
        pieces.append(cur)
    return [p.strip() for p in pieces if p.strip()]
