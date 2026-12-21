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
"""Type detection and text extraction.

Strategy (cheapest first): read the embedded text layer of every PDF page and
run OCR only on pages whose text layer is missing or too thin, so a 200-page
digital PDF never touches Tesseract and a scanned one only OCRs what needs it.
"""
import io
import logging
import os
from dataclasses import dataclass, field
from typing import List, Optional

_logger = logging.getLogger(__name__)

#: A page with fewer meaningful characters than this has no usable text layer.
MIN_TEXT_CHARS = 40
OCR_DPI = 200
#: Pages beyond this are not OCR'd in one run (protects the worker).
MAX_OCR_PAGES = 60
#: Spreadsheet rows kept per sheet in the extracted text.
MAX_SHEET_ROWS = 2000
MAX_FILE_BYTES = 50 * 1024 * 1024
#: Below this Tesseract mean word confidence (0-100) a page is flagged low.
LOW_OCR_CONFIDENCE = 70.0

IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp'}
EXCEL_EXTENSIONS = {'.xlsx', '.xlsm', '.xls'}


class ExtractionUnavailable(Exception):
    """A required optional library or binary is not installed."""


class ExtractionError(Exception):
    """The file could not be read (corrupt, encrypted, unsupported)."""


@dataclass
class PageResult:
    page_no: int
    text: str
    #: 'text' (embedded layer), 'ocr', 'table' (spreadsheet sheet)
    method: str = 'text'
    #: mean OCR word confidence 0-100; None for non-OCR pages
    confidence: Optional[float] = None
    label: str = ''


@dataclass
class ExtractionResult:
    doc_type: str
    pages: List[PageResult] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def ocr_pages(self):
        return sum(1 for p in self.pages if p.method == 'ocr')


def detect_kind(filename, head):
    """Coarse kind from magic bytes first, extension second:
    ``pdf | image | excel | csv | None``."""
    ext = os.path.splitext(filename or '')[1].lower()
    head = head or b''
    if head.startswith(b'%PDF'):
        return 'pdf'
    if head.startswith((b'\x89PNG', b'\xff\xd8\xff', b'II*\x00', b'MM\x00*', b'BM')) \
            or (head[:4] == b'RIFF' and head[8:12] == b'WEBP'):
        return 'image'
    if head.startswith(b'PK\x03\x04') and ext in EXCEL_EXTENSIONS:
        return 'excel'
    if head.startswith(b'\xd0\xcf\x11\xe0') and ext in EXCEL_EXTENSIONS:
        return 'excel'
    if ext == '.pdf':
        return 'pdf'
    if ext in IMAGE_EXTENSIONS:
        return 'image'
    if ext in EXCEL_EXTENSIONS:
        return 'excel'
    if ext in ('.csv', '.tsv', '.txt'):
        return 'csv'
    return None


def extract(filename, data):
    """Extract page-level text from ``data`` (bytes). Returns an
    :class:`ExtractionResult`."""
    if len(data) > MAX_FILE_BYTES:
        raise ExtractionError("The file is larger than %d MB." % (MAX_FILE_BYTES // 1024 // 1024))
    kind = detect_kind(filename, data[:16])
    if kind == 'pdf':
        return extract_pdf(data)
    if kind == 'image':
        return extract_image(data)
    if kind == 'excel':
        return extract_table(filename, data, excel=True)
    if kind == 'csv':
        return extract_table(filename, data, excel=False)
    raise ExtractionError("Unsupported file type. Use PDF, image, Excel or CSV.")


# -- PDF ----------------------------------------------------------------------

def _import_fitz():
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24.3; `fitz` is the legacy import name
        return fitz
    except ImportError as exc:
        raise ExtractionUnavailable(
            "PyMuPDF is not installed (pip install pymupdf pymupdf4llm).") from exc


def _meaningful_chars(text):
    return sum(1 for ch in text if ch.isalnum())


def has_text_layer(text):
    return _meaningful_chars(text or '') >= MIN_TEXT_CHARS


def extract_pdf(data):
    fitz = _import_fitz()
    try:
        doc = fitz.open(stream=data, filetype='pdf')
    except Exception as exc:
        raise ExtractionError("The PDF could not be opened: %s" % exc) from exc
    if doc.needs_pass:
        raise ExtractionError("The PDF is password protected.")
    try:
        import pymupdf4llm
    except ImportError:
        pymupdf4llm = None

    meta = {k: v for k, v in (doc.metadata or {}).items() if v}
    meta['page_count'] = doc.page_count
    pages, ocr_budget = [], MAX_OCR_PAGES
    for index in range(doc.page_count):
        page = doc[index]
        raw = page.get_text('text') or ''
        if has_text_layer(raw):
            text = raw
            if pymupdf4llm is not None:
                try:   # headings + tables as Markdown, still one page at a time
                    text = pymupdf4llm.to_markdown(doc, pages=[index]) or raw
                except Exception:   # noqa: BLE001 - fall back to the raw layer
                    _logger.debug("pymupdf4llm failed on page %s", index + 1, exc_info=True)
            pages.append(PageResult(index + 1, text.strip(), 'text'))
        elif ocr_budget > 0:
            ocr_budget -= 1
            text, conf = _ocr_pixmap(page.get_pixmap(dpi=OCR_DPI))
            pages.append(PageResult(index + 1, text, 'ocr', conf))
        else:
            pages.append(PageResult(index + 1, '', 'ocr', 0.0))
    doc.close()
    kinds = {p.method for p in pages}
    if kinds == {'ocr'}:
        doc_type = 'pdf_scanned'
    elif 'ocr' in kinds:
        doc_type = 'pdf_mixed'
    else:
        doc_type = 'pdf_text'
    return ExtractionResult(doc_type, pages, meta)


def _import_ocr():
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise ExtractionUnavailable(
            "OCR needs pytesseract and Pillow (pip install pytesseract pillow).") from exc
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:   # noqa: BLE001 - binary missing
        raise ExtractionUnavailable(
            "The Tesseract binary is not installed (apt install tesseract-ocr).") from exc
    return pytesseract, Image


def _ocr_pixmap(pix):
    _, Image = _import_ocr()
    image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    return _ocr_image(image)


def _ocr_image(image):
    """OCR a PIL image → ``(text, mean_confidence)``."""
    pytesseract, _ = _import_ocr()
    image = image.convert('L')
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    words, confs, lines, current = [], [], [], None
    for i, word in enumerate(data['text']):
        word = (word or '').strip()
        if not word:
            continue
        try:
            conf = float(data['conf'][i])
        except (TypeError, ValueError):
            conf = -1
        if conf >= 0:
            confs.append(conf)
        key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
        if key != current:
            lines.append([])
            current = key
        lines[-1].append(word)
        words.append(word)
    text = '\n'.join(' '.join(line) for line in lines)
    return text, (sum(confs) / len(confs) if confs else 0.0)


# -- images -------------------------------------------------------------------

def extract_image(data):
    _, Image = _import_ocr()
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:
        raise ExtractionError("The image could not be read: %s" % exc) from exc
    pages = []
    frames = getattr(image, 'n_frames', 1)
    for frame in range(min(frames, MAX_OCR_PAGES)):
        if frames > 1:
            image.seek(frame)
        text, conf = _ocr_image(image.copy())
        pages.append(PageResult(frame + 1, text, 'ocr', conf))
    return ExtractionResult('image', pages, {'page_count': len(pages),
                                             'size': '%dx%d' % image.size})


# -- Excel / CSV --------------------------------------------------------------

def _frame_to_text(df):
    """Compact pipe-delimited table; capped at MAX_SHEET_ROWS."""
    df = df.dropna(how='all').dropna(axis=1, how='all')
    total = len(df)
    df = df.head(MAX_SHEET_ROWS).fillna('')
    header = ' | '.join(str(c) for c in df.columns)
    lines = [header, ' | '.join('---' for _ in df.columns)]
    for row in df.itertuples(index=False):
        lines.append(' | '.join(str(v).replace('\n', ' ') for v in row))
    if total > MAX_SHEET_ROWS:
        lines.append('[truncated: %d of %d rows shown]' % (MAX_SHEET_ROWS, total))
    return '\n'.join(lines), total, len(df.columns)


def extract_table(filename, data, excel):
    try:
        import pandas as pd
    except ImportError as exc:
        raise ExtractionUnavailable("pandas is not installed.") from exc
    try:
        if excel:
            sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=object)
        else:
            sep = '\t' if (filename or '').lower().endswith('.tsv') else None
            frame = None
            for encoding in ('utf-8-sig', 'latin-1'):
                try:
                    frame = pd.read_csv(io.BytesIO(data), sep=sep, engine='python',
                                        dtype=object, encoding=encoding)
                    break
                except UnicodeDecodeError:
                    continue
            if frame is None:
                raise ExtractionError("The CSV encoding is not supported.")
            sheets = {'Data': frame}
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("The spreadsheet could not be read: %s" % exc) from exc
    pages, shape = [], {}
    for number, (name, df) in enumerate(sheets.items(), 1):
        text, rows, cols = _frame_to_text(df)
        shape[str(name)] = {'rows': rows, 'columns': cols}
        pages.append(PageResult(number, text, 'table', None, label=str(name)))
    return ExtractionResult('excel' if excel else 'csv', pages,
                            {'page_count': len(pages), 'sheets': shape})
