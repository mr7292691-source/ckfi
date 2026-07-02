"""
Document Parser — Word, PDF, PowerPoint, RTF, TXT, Meeting Transcripts
Converts unstructured supporting documents into RAG-ready chunks.

Chunking strategy per document type:
  .docx / .doc  → chunk by heading sections; fallback = paragraph groups
  .pdf          → chunk by page + paragraph grouping
  .pptx         → chunk by slide (title + body)
  .rtf          → strip RTF markup, then paragraph-group chunking
  .txt / .log   → paragraph-group chunking; meeting transcript detection
"""

import re
import io
import logging
import os
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# ─── Constants ────────────────────────────────────────────────────────────────

TARGET_CHUNK_CHARS = 1200
OVERLAP_CHARS      = 150
MIN_CHUNK_CHARS    = 60

# Speaker patterns for meeting transcripts
SPEAKER_PATTERNS = [
    re.compile(r'^([A-Z][A-Za-z ]{1,30}):\s+(.+)', re.MULTILINE),          # "John Smith: ..."
    re.compile(r'^\[[\d:]+\]\s+([A-Z][A-Za-z ]{1,30}):\s+(.+)', re.MULTILINE),  # "[10:32] John: ..."
    re.compile(r'^Speaker\s+\d+\s*:\s*(.+)', re.IGNORECASE | re.MULTILINE), # "Speaker 1: ..."
]


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _is_meeting_transcript(text: str) -> bool:
    """Heuristic: >5 speaker turns in the first 3000 chars → transcript."""
    sample = text[:3000]
    hits = sum(len(p.findall(sample)) for p in SPEAKER_PATTERNS)
    return hits >= 5


def _make_chunk(
    content: str,
    file_path: str,
    doc_type: str,
    section_title: str,
    chunk_index: int,
    extra_meta: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {
        'file_path': file_path,
        'language': 'text',
        'category': 'documentation',
        'entity_type': doc_type,
        'entity_name': section_title,
        'source_format': doc_type,
        'lines_of_code': content.count('\n') + 1,
        'size_bytes': len(content.encode('utf-8')),
    }
    if extra_meta:
        meta.update(extra_meta)
    return {
        'content': content.strip(),
        'file_path': file_path,
        'file_name': os.path.basename(file_path),
        'language': 'text',
        'category': 'documentation',
        'chunk_index': chunk_index,
        'source_format': doc_type,
        'metadata': meta,
    }


def _paragraph_chunks(
    text: str,
    file_path: str,
    doc_type: str,
    section_title: str = 'Document',
    start_idx: int = 0
) -> List[Dict[str, Any]]:
    """Split text into target-sized chunks at paragraph boundaries."""
    paragraphs = [p.strip() for p in re.split(r'\n{2,}', text) if p.strip()]
    chunks: List[Dict[str, Any]] = []
    current_parts: List[str] = []
    current_len = 0
    idx = start_idx

    for para in paragraphs:
        if current_len + len(para) > TARGET_CHUNK_CHARS and current_parts:
            content = '\n\n'.join(current_parts)
            if len(content) >= MIN_CHUNK_CHARS:
                chunks.append(_make_chunk(content, file_path, doc_type, section_title, idx))
                idx += 1
            # Keep last paragraph as overlap seed
            current_parts = [para]
            current_len = len(para)
        else:
            current_parts.append(para)
            current_len += len(para)

    if current_parts:
        content = '\n\n'.join(current_parts)
        if len(content) >= MIN_CHUNK_CHARS:
            chunks.append(_make_chunk(content, file_path, doc_type, section_title, idx))

    return chunks


def _transcript_chunks(
    text: str,
    file_path: str,
    start_idx: int = 0
) -> List[Dict[str, Any]]:
    """
    Chunk meeting transcripts by grouping speaker turns into ~TARGET_CHUNK_CHARS blocks.
    Each chunk includes a 'speaker_turns' count in metadata.
    """
    # Split into lines and identify turns
    lines = text.splitlines()
    turns: List[Dict[str, str]] = []
    current_speaker = 'Unknown'
    current_parts: List[str] = []

    for line in lines:
        if not line.strip():
            continue
        # Detect new speaker
        matched = False
        for p in SPEAKER_PATTERNS:
            m = p.match(line)
            if m:
                if current_parts:
                    turns.append({'speaker': current_speaker, 'text': ' '.join(current_parts)})
                    current_parts = []
                current_speaker = m.group(1) if m.lastindex and m.lastindex >= 1 else 'Unknown'
                speech = m.group(2) if m.lastindex and m.lastindex >= 2 else line
                current_parts.append(speech.strip())
                matched = True
                break
        if not matched:
            current_parts.append(line.strip())

    if current_parts:
        turns.append({'speaker': current_speaker, 'text': ' '.join(current_parts)})

    # Now group turns into chunks
    chunks: List[Dict[str, Any]] = []
    idx = start_idx
    batch: List[Dict[str, str]] = []
    batch_len = 0

    for turn in turns:
        turn_text = f"{turn['speaker']}: {turn['text']}"
        if batch_len + len(turn_text) > TARGET_CHUNK_CHARS and batch:
            content = '\n'.join(f"{t['speaker']}: {t['text']}" for t in batch)
            c = _make_chunk(content, file_path, 'transcript', 'MeetingTranscript', idx,
                            {'speaker_turns': len(batch)})
            chunks.append(c)
            idx += 1
            batch = [turn]
            batch_len = len(turn_text)
        else:
            batch.append(turn)
            batch_len += len(turn_text)

    if batch:
        content = '\n'.join(f"{t['speaker']}: {t['text']}" for t in batch)
        if len(content) >= MIN_CHUNK_CHARS:
            c = _make_chunk(content, file_path, 'transcript', 'MeetingTranscript', idx,
                            {'speaker_turns': len(batch)})
            chunks.append(c)

    return chunks


# ─── Word (.docx) parser ─────────────────────────────────────────────────────

def _parse_docx(file_path: str) -> List[Dict[str, Any]]:
    try:
        from docx import Document  # python-docx
    except ImportError:
        logger.warning("python-docx not installed; cannot parse .docx")
        return []

    try:
        doc = Document(file_path)
    except Exception as e:
        logger.error(f"Cannot open .docx {file_path}: {e}")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0
    current_heading = 'Document'
    current_paras: List[str] = []

    for para in doc.paragraphs:
        style = para.style.name.lower() if para.style else ''
        text = para.text.strip()
        if not text:
            continue

        if 'heading' in style:
            # Flush current section
            if current_paras:
                section_text = '\n\n'.join(current_paras)
                sub_chunks = _paragraph_chunks(section_text, file_path, 'docx', current_heading, idx)
                chunks.extend(sub_chunks)
                idx += len(sub_chunks)
            current_heading = text
            current_paras = []
        else:
            current_paras.append(text)

    # Flush last section
    if current_paras:
        section_text = '\n\n'.join(current_paras)
        sub_chunks = _paragraph_chunks(section_text, file_path, 'docx', current_heading, idx)
        chunks.extend(sub_chunks)

    # Tables
    for tbl_idx, table in enumerate(doc.tables):
        rows = []
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                rows.append(' | '.join(cells))
        if rows:
            content = '\n'.join(rows)
            chunks.append(_make_chunk(
                content, file_path, 'docx_table',
                f'Table_{tbl_idx + 1}', idx,
                {'table_rows': len(rows)}
            ))
            idx += 1

    logger.info(f"DOCX parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── PDF parser ───────────────────────────────────────────────────────────────

def _parse_pdf(file_path: str) -> List[Dict[str, Any]]:
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer, LTPage
    except ImportError:
        logger.warning("pdfminer.six not installed; cannot parse .pdf")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0

    try:
        # First pass: collect all page texts for pre-processing
        raw_pages: List[tuple] = []
        for page_num, page_layout in enumerate(extract_pages(file_path), start=1):
            page_text_parts = []
            for element in page_layout:
                if isinstance(element, LTTextContainer):
                    page_text_parts.append(element.get_text())
            raw_pages.append((page_num, '\n'.join(page_text_parts).strip()))

        # Apply PDF-level pre-processing (remove TOC pages, repeated headers/footers)
        from document_preprocessor import preprocess_pdf_text, postprocess_extracted_text
        page_texts = [t for _, t in raw_pages]
        cleaned_texts = preprocess_pdf_text(page_texts)

        for i, page_text in enumerate(cleaned_texts):
            page_text = postprocess_extracted_text(page_text)
            if not page_text.strip():
                continue
            page_num = i + 1  # approximate; TOC pages may shift numbering
            if _is_meeting_transcript(page_text):
                sub = _transcript_chunks(page_text, file_path, idx)
            else:
                sub = _paragraph_chunks(page_text, file_path, 'pdf', f'Page_{page_num}', idx)
            chunks.extend(sub)
            idx += len(sub)

    except Exception as e:
        logger.error(f"PDF parsing error for {file_path}: {e}")

    logger.info(f"PDF parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── PowerPoint (.pptx) parser ────────────────────────────────────────────────

def _parse_pptx(file_path: str) -> List[Dict[str, Any]]:
    try:
        from pptx import Presentation
        from pptx.util import Pt
    except ImportError:
        logger.warning("python-pptx not installed; cannot parse .pptx")
        return []

    try:
        prs = Presentation(file_path)
    except Exception as e:
        logger.error(f"Cannot open .pptx {file_path}: {e}")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0

    for slide_num, slide in enumerate(prs.slides, start=1):
        title_text = ''
        body_parts = []

        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            text = shape.text_frame.text.strip()
            if not text:
                continue
            if shape.shape_type == 13:  # title
                title_text = text
            else:
                body_parts.append(text)

        slide_content = (f"Slide {slide_num}: {title_text}\n" if title_text else f"Slide {slide_num}\n")
        slide_content += '\n'.join(body_parts)

        if len(slide_content.strip()) >= MIN_CHUNK_CHARS:
            chunks.append(_make_chunk(
                slide_content, file_path, 'pptx',
                f'Slide_{slide_num}', idx,
                {'slide_number': slide_num, 'slide_title': title_text}
            ))
            idx += 1

    logger.info(f"PPTX parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── RTF parser ───────────────────────────────────────────────────────────────

def _parse_rtf(file_path: str) -> List[Dict[str, Any]]:
    try:
        from striprtf.striprtf import rtf_to_text
    except ImportError:
        logger.warning("striprtf not installed; falling back to raw RTF text")
        rtf_to_text = None

    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            raw = f.read()
    except Exception as e:
        logger.error(f"Cannot read RTF {file_path}: {e}")
        return []

    if rtf_to_text:
        text = rtf_to_text(raw)
    else:
        # Minimal RTF stripping
        text = re.sub(r'\{[^{}]*\}', '', raw)
        text = re.sub(r'\\[a-z]+\d* ?', '', text)
        text = re.sub(r'[{}\\]', '', text)

    is_transcript = _is_meeting_transcript(text)
    if is_transcript:
        chunks = _transcript_chunks(text, file_path)
    else:
        chunks = _paragraph_chunks(text, file_path, 'rtf')

    logger.info(f"RTF parser: {file_path} → {len(chunks)} chunks (transcript={is_transcript})")
    return chunks


# ─── Plain text / transcript parser ──────────────────────────────────────────

def _parse_txt(file_path: str) -> List[Dict[str, Any]]:
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            text = f.read()
    except Exception as e:
        logger.error(f"Cannot read TXT {file_path}: {e}")
        return []

    is_transcript = _is_meeting_transcript(text)
    if is_transcript:
        chunks = _transcript_chunks(text, file_path)
    else:
        chunks = _paragraph_chunks(text, file_path, 'txt')

    logger.info(f"TXT parser: {file_path} → {len(chunks)} chunks (transcript={is_transcript})")
    return chunks


# ─── Public dispatcher ────────────────────────────────────────────────────────

DOCUMENT_EXTENSIONS = {
    '.docx', '.doc',
    '.pdf',
    '.pptx', '.ppt',
    '.rtf',
    '.txt', '.log', '.transcript',
}


def is_document(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in DOCUMENT_EXTENSIONS


def parse_document(file_path: str) -> List[Dict[str, Any]]:
    """Dispatch to the correct document parser based on extension."""
    ext = os.path.splitext(file_path)[1].lower()

    if ext in ('.docx', '.doc'):
        return _parse_docx(file_path)
    elif ext == '.pdf':
        return _parse_pdf(file_path)
    elif ext in ('.pptx', '.ppt'):
        return _parse_pptx(file_path)
    elif ext == '.rtf':
        return _parse_rtf(file_path)
    else:
        # .txt, .log, .transcript, and anything text-like
        return _parse_txt(file_path)


def parse_document_bytes(content: bytes, filename: str) -> List[Dict[str, Any]]:
    """Parse a document from in-memory bytes, with pre-processing applied."""
    import tempfile
    from document_preprocessor import preprocess_file, postprocess_extracted_text

    ext = os.path.splitext(filename)[1].lower() or '.txt'

    # Apply byte-level pre-processing (removes headers/footers/TOC from docx)
    content = preprocess_file(content, filename)

    tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    try:
        tmp.write(content)
        tmp.close()
        chunks = parse_document(tmp.name)
        # Fix file_path back to original filename + post-process text
        for c in chunks:
            c['file_path'] = filename
            c['file_name'] = os.path.basename(filename)
            c['metadata']['file_path'] = filename
            # Apply universal text cleanup (boilerplate, repeated lines, etc.)
            if c.get('content'):
                c['content'] = postprocess_extracted_text(c['content'])
        # Filter out empty chunks produced by cleaning
        chunks = [c for c in chunks if len((c.get('content') or '').strip()) >= 40]
        return chunks
    finally:
        os.unlink(tmp.name)
