"""
Document Pre-processor — cleans raw document bytes before chunking.

Removes:
  - Word (.docx): headers, footers, TOC paragraphs, page number fields
  - PDF: repeated header/footer lines (detected across pages), TOC-only pages
  - All formats: copyright/confidential boilerplate, near-duplicate repeated lines
"""
from __future__ import annotations

import io
import logging
import re
from collections import Counter
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

# ── Boilerplate patterns (all formats) ────────────────────────────────────────

_BOILERPLATE_PATTERNS = [
    re.compile(r'^\s*confidential\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'^\s*proprietary\s*(and\s*confidential)?\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'^\s*internal\s*use\s*only\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'^\s*do\s+not\s+distribute\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'copyright\s+©?\s*\d{4}.*?all\s+rights\s+reserved', re.IGNORECASE),
    re.compile(r'©\s*\d{4}', re.IGNORECASE),
    re.compile(r'^\s*page\s+\d+\s+of\s+\d+\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'^\s*\d+\s*$', re.MULTILINE),   # lone page numbers
    re.compile(r'^\s*-\s*\d+\s*-\s*$', re.MULTILINE),  # "- 12 -" page numbers
    re.compile(r'^\s*\[page\s+\d+\]\s*$', re.IGNORECASE | re.MULTILINE),
    re.compile(r'this\s+document\s+is\s+(strictly\s+)?confidential', re.IGNORECASE),
    re.compile(r'unauthorized\s+(use|disclosure|reproduction)', re.IGNORECASE),
]

_TOC_LINE = re.compile(r'\.{4,}|\s{4,}\d+\s*$')   # "Section name ........... 12"


def _strip_boilerplate(text: str) -> str:
    """Remove common boilerplate patterns from extracted text."""
    lines = text.splitlines()
    cleaned = []
    for line in lines:
        skip = False
        for pat in _BOILERPLATE_PATTERNS:
            if pat.search(line):
                skip = True
                break
        if not skip:
            cleaned.append(line)
    return '\n'.join(cleaned)


def _remove_repeated_lines(text: str, threshold: int = 3) -> str:
    """
    Remove lines that appear identically more than `threshold` times —
    these are likely repeated headers/footers printed on every page.
    """
    lines = text.splitlines()
    counts = Counter(line.strip() for line in lines if line.strip())
    removed = {line for line, cnt in counts.items() if cnt >= threshold and len(line.strip()) < 120}
    cleaned = [ln for ln in lines if ln.strip() not in removed]
    return '\n'.join(cleaned)


# ── Word (.docx) pre-processing ───────────────────────────────────────────────

_TOC_STYLES = {
    'toc heading', 'toc 1', 'toc 2', 'toc 3', 'toc 4', 'toc 5',
    'toc 6', 'toc 7', 'toc 8', 'toc 9', 'contents heading',
    'table of contents',
}


def preprocess_docx(content: bytes, filename: str) -> bytes:
    """
    Remove headers, footers, TOC paragraphs, and page number fields from a .docx file.
    Returns cleaned bytes that can be re-parsed by document_parser._parse_docx().
    """
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from copy import deepcopy
        import lxml.etree as etree
    except ImportError:
        logger.warning("python-docx not installed; skipping docx pre-processing")
        return content

    try:
        doc = Document(io.BytesIO(content))
    except Exception as e:
        logger.warning(f"Cannot pre-process docx {filename}: {e}")
        return content

    removed_para = 0

    # Remove header and footer sections from all sections
    for section in doc.sections:
        for header in (section.header, section.first_page_header, section.even_page_header):
            if header:
                try:
                    for para in list(header.paragraphs):
                        p = para._element
                        p.getparent().remove(p)
                except Exception:
                    pass
        for footer in (section.footer, section.first_page_footer, section.even_page_footer):
            if footer:
                try:
                    for para in list(footer.paragraphs):
                        p = para._element
                        p.getparent().remove(p)
                except Exception:
                    pass

    # Remove TOC paragraphs and page number fields from body
    body_paras = list(doc.paragraphs)
    for para in body_paras:
        style_name = (para.style.name or '').lower().strip()

        # Skip TOC-styled paragraphs
        if style_name in _TOC_STYLES:
            try:
                p = para._element
                p.getparent().remove(p)
                removed_para += 1
                continue
            except Exception:
                pass

        # Skip TOC lines (dot-leaders like "Section ......... 12")
        text = para.text.strip()
        if _TOC_LINE.search(text) and len(text) < 150:
            try:
                p = para._element
                p.getparent().remove(p)
                removed_para += 1
                continue
            except Exception:
                pass

        # Strip page number fields (fldChar PAGE / NUMPAGES)
        try:
            for fld in para._element.findall('.//' + qn('w:instrText')):
                instr = (fld.text or '').strip().upper()
                if 'PAGE' in instr or 'NUMPAGES' in instr:
                    # Remove the entire run containing this field
                    run_el = fld.getparent()
                    while run_el is not None and run_el.tag != qn('w:r'):
                        run_el = run_el.getparent()
                    if run_el is not None and run_el.getparent() is not None:
                        run_el.getparent().remove(run_el)
        except Exception:
            pass

    # Save cleaned document back to bytes
    out = io.BytesIO()
    try:
        doc.save(out)
        cleaned = out.getvalue()
        logger.info(f"docx pre-process: removed {removed_para} TOC/header paras from {filename}")
        return cleaned
    except Exception as e:
        logger.warning(f"docx save failed after pre-processing {filename}: {e}")
        return content


# ── PDF pre-processing ────────────────────────────────────────────────────────

def _is_toc_page(page_text: str) -> bool:
    """Return True if this page looks like a Table of Contents."""
    lines = [l for l in page_text.splitlines() if l.strip()]
    if not lines:
        return False
    toc_lines = sum(1 for l in lines if _TOC_LINE.search(l))
    return toc_lines / max(len(lines), 1) > 0.5


def preprocess_pdf_text(pages_text: List[str]) -> List[str]:
    """
    Given per-page text (list of strings), remove:
    - TOC-only pages
    - Repeated header/footer lines (text that appears on >60% of pages)
    Returns cleaned per-page text list.
    """
    if not pages_text:
        return pages_text

    total_pages = len(pages_text)
    if total_pages == 0:
        return pages_text

    # Identify headers/footers: lines appearing on > 60% of pages
    all_first_lines: Counter = Counter()
    all_last_lines: Counter = Counter()
    for page in pages_text:
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        if lines:
            all_first_lines[lines[0]] += 1
            if len(lines) > 1:
                all_last_lines[lines[-1]] += 1

    threshold = max(2, int(total_pages * 0.6))
    header_footers = {
        line for line, cnt in {**all_first_lines, **all_last_lines}.items()
        if cnt >= threshold and len(line) < 200
    }

    cleaned_pages = []
    for page in pages_text:
        # Skip TOC pages
        if _is_toc_page(page):
            logger.debug("PDF pre-process: skipping TOC page")
            continue

        # Remove header/footer lines
        lines = page.splitlines()
        cleaned_lines = [l for l in lines if l.strip() not in header_footers]
        cleaned_pages.append('\n'.join(cleaned_lines))

    logger.info(f"PDF pre-process: {total_pages}→{len(cleaned_pages)} pages, {len(header_footers)} header/footer patterns removed")
    return cleaned_pages


# ── Universal text post-processing ────────────────────────────────────────────

def postprocess_extracted_text(text: str) -> str:
    """
    Final cleanup applied to all extracted text before chunking:
    - Remove boilerplate patterns
    - Remove repeated lines (headers/footers missed by format-specific cleaners)
    - Collapse excessive blank lines
    """
    text = _strip_boilerplate(text)
    text = _remove_repeated_lines(text, threshold=4)
    # Collapse 3+ blank lines to 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


# ── Entry point ───────────────────────────────────────────────────────────────

def preprocess_file(content: bytes, filename: str) -> bytes:
    """
    Pre-process file bytes before parsing. Returns cleaned bytes.
    For non-binary formats (txt, code), returns content unchanged
    (text-level cleaning happens in postprocess_extracted_text).
    """
    ext = Path(filename).suffix.lower()
    if ext in ('.docx', '.doc'):
        return preprocess_docx(content, filename)
    # PDF text cleaning is done at the text-extraction level in document_parser
    # Other formats: no byte-level pre-processing needed
    return content
