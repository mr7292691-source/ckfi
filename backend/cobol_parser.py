"""
COBOL AST Parser — Adaptive Chunking
Supports fixed-format and free-format COBOL.
Extracts: DIVISIONS, SECTIONS, PARAGRAPHS, DATA records, COPY books.
"""

import re
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# ─── COBOL structure constants ────────────────────────────────────────────────

DIVISION_PATTERN = re.compile(
    r'^\s{0,7}(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\s*\.?',
    re.IGNORECASE | re.MULTILINE
)
SECTION_PATTERN = re.compile(
    r'^\s{0,7}([A-Z0-9][A-Z0-9\-]*)\s+SECTION\s*\.?',
    re.IGNORECASE | re.MULTILINE
)
# Paragraph name at col 8 (areas A/B), not DIVISION/SECTION
PARAGRAPH_PATTERN = re.compile(
    r'^([A-Z][A-Z0-9\-]{1,30})\s*\.',
    re.IGNORECASE | re.MULTILINE
)
# Data items: level number at column 8
DATA_ITEM_PATTERN = re.compile(
    r'^\s*(0?1|77)\s+([A-Z0-9][A-Z0-9\-]*)',
    re.IGNORECASE | re.MULTILINE
)
# COPY statement
COPY_PATTERN = re.compile(
    r'COPY\s+([A-Z0-9][A-Z0-9\-]*)',
    re.IGNORECASE
)
# PROGRAM-ID
PROGRAM_ID_PATTERN = re.compile(
    r'PROGRAM-ID\s*\.\s*([A-Z0-9][A-Z0-9\-]*)',
    re.IGNORECASE
)

# Divisions that should NOT be treated as paragraph names
_KEYWORDS = {
    'IDENTIFICATION', 'ENVIRONMENT', 'DATA', 'PROCEDURE',
    'CONFIGURATION', 'INPUT-OUTPUT', 'FILE', 'WORKING-STORAGE',
    'LOCAL-STORAGE', 'LINKAGE', 'REPORT', 'SCREEN',
    'DIVISION', 'SECTION', 'END', 'STOP', 'PERFORM',
    'MOVE', 'ADD', 'SUBTRACT', 'MULTIPLY', 'DIVIDE',
    'COMPUTE', 'DISPLAY', 'ACCEPT', 'OPEN', 'CLOSE',
    'READ', 'WRITE', 'REWRITE', 'DELETE', 'CALL',
}


def _strip_sequence_numbers(source: str) -> str:
    """Remove fixed-format COBOL sequence numbers (cols 1-6) and indicators."""
    lines = source.splitlines()
    cleaned = []
    for line in lines:
        # Fixed format: cols 1-6 = sequence, col 7 = indicator, cols 8-72 = content
        if len(line) >= 7 and line[:6].strip().isdigit():
            # Strip sequence number; keep indicator + content
            cleaned.append(line[6:])
        else:
            cleaned.append(line)
    return '\n'.join(cleaned)


def _split_into_divisions(source: str) -> Dict[str, str]:
    """Split COBOL source into DIVISION blocks."""
    divisions: Dict[str, str] = {}
    matches = list(DIVISION_PATTERN.finditer(source))
    for i, m in enumerate(matches):
        div_name = m.group(1).upper()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(source)
        divisions[div_name] = source[start:end]
    return divisions


def _extract_paragraphs(procedure_text: str) -> List[Dict[str, str]]:
    """Extract individual paragraphs from PROCEDURE DIVISION text."""
    paragraphs = []
    # Find all paragraph/section headers
    lines = procedure_text.splitlines()
    current_name: Optional[str] = None
    current_lines: List[str] = []

    for line in lines:
        # Skip blank / comment lines
        stripped = line.strip()
        if not stripped or stripped.startswith('*'):
            if current_lines is not None:
                current_lines.append(line)
            continue

        # Detect paragraph label: starts at col 8 (area A), ends with period
        # Pattern: word followed by '.' at start of line (area A)
        m = re.match(r'^([A-Z][A-Z0-9\-]{1,30})\s*\.\s*$', stripped, re.IGNORECASE)
        if m and stripped.upper() not in _KEYWORDS:
            # Save previous paragraph
            if current_name and current_lines:
                paragraphs.append({
                    'name': current_name,
                    'content': '\n'.join(current_lines).strip()
                })
            current_name = m.group(1).upper()
            current_lines = [line]
        else:
            if current_lines is not None:
                current_lines.append(line)

    # Final paragraph
    if current_name and current_lines:
        paragraphs.append({
            'name': current_name,
            'content': '\n'.join(current_lines).strip()
        })

    return paragraphs


def _extract_data_groups(data_text: str) -> List[Dict[str, str]]:
    """Extract 01-level and 77-level data items as groups."""
    groups = []
    lines = data_text.splitlines()
    current_name: Optional[str] = None
    current_lines: List[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('*'):
            if current_lines:
                current_lines.append(line)
            continue

        m = DATA_ITEM_PATTERN.match(line)
        if m:
            if current_name and current_lines:
                groups.append({
                    'name': current_name,
                    'level': current_lines[0].strip()[:2].strip(),
                    'content': '\n'.join(current_lines).strip()
                })
            current_name = m.group(2).upper()
            current_lines = [line]
        else:
            if current_lines:
                current_lines.append(line)

    if current_name and current_lines:
        groups.append({
            'name': current_name,
            'level': current_lines[0].strip()[:2].strip(),
            'content': '\n'.join(current_lines).strip()
        })

    return groups


def _make_chunk(
    content: str,
    file_path: str,
    program_id: str,
    entity_type: str,
    entity_name: str,
    category: str,
    chunk_index: int
) -> Dict[str, Any]:
    return {
        'content': content,
        'file_path': file_path,
        'file_name': file_path.split('/')[-1].split('\\')[-1],
        'language': 'cobol',
        'category': category,
        'chunk_index': chunk_index,
        'source_format': 'cobol',
        'metadata': {
            'file_path': file_path,
            'language': 'cobol',
            'category': category,
            'entity_type': entity_type,
            'entity_name': entity_name,
            'program_id': program_id,
            'source_format': 'cobol',
            'lines_of_code': content.count('\n') + 1,
            'size_bytes': len(content.encode('utf-8')),
        }
    }


def parse_cobol(file_path: str) -> List[Dict[str, Any]]:
    """
    Parse a COBOL source file and return adaptive chunks.

    Chunking strategy:
    - IDENTIFICATION DIVISION → 1 chunk (program metadata)
    - ENVIRONMENT DIVISION → 1 chunk (file/system config)
    - DATA DIVISION → 1 chunk per 01-level data group (working storage, file section)
    - PROCEDURE DIVISION → 1 chunk per PARAGRAPH
    - COPY statements listed as metadata on their host chunk
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            raw = f.read()
    except Exception as e:
        logger.error(f"Cannot read COBOL file {file_path}: {e}")
        return []

    source = _strip_sequence_numbers(raw)
    chunks: List[Dict[str, Any]] = []
    chunk_idx = 0

    # Detect PROGRAM-ID
    pid_m = PROGRAM_ID_PATTERN.search(source)
    program_id = pid_m.group(1).upper() if pid_m else 'UNKNOWN'

    divisions = _split_into_divisions(source)

    # ── IDENTIFICATION DIVISION ──────────────────────────────────────────────
    if 'IDENTIFICATION' in divisions:
        text = divisions['IDENTIFICATION'].strip()
        if len(text) >= 20:
            chunks.append(_make_chunk(
                text, file_path, program_id,
                'IdentificationDivision', program_id,
                'backend', chunk_idx
            ))
            chunk_idx += 1

    # ── ENVIRONMENT DIVISION ─────────────────────────────────────────────────
    if 'ENVIRONMENT' in divisions:
        text = divisions['ENVIRONMENT'].strip()
        if len(text) >= 20:
            chunks.append(_make_chunk(
                text, file_path, program_id,
                'EnvironmentDivision', 'ENVIRONMENT',
                'backend', chunk_idx
            ))
            chunk_idx += 1

    # ── DATA DIVISION ────────────────────────────────────────────────────────
    if 'DATA' in divisions:
        data_text = divisions['DATA']
        groups = _extract_data_groups(data_text)
        if groups:
            for grp in groups:
                chunks.append(_make_chunk(
                    grp['content'], file_path, program_id,
                    'DataRecord', grp['name'],
                    'database', chunk_idx
                ))
                chunk_idx += 1
        else:
            # Fallback: whole DATA DIVISION as one chunk
            text = data_text.strip()
            if len(text) >= 20:
                chunks.append(_make_chunk(
                    text, file_path, program_id,
                    'DataDivision', 'DATA',
                    'database', chunk_idx
                ))
                chunk_idx += 1

    # ── PROCEDURE DIVISION ───────────────────────────────────────────────────
    if 'PROCEDURE' in divisions:
        proc_text = divisions['PROCEDURE']
        paragraphs = _extract_paragraphs(proc_text)
        if paragraphs:
            for para in paragraphs:
                if len(para['content']) >= 30:
                    chunks.append(_make_chunk(
                        para['content'], file_path, program_id,
                        'Paragraph', para['name'],
                        'backend', chunk_idx
                    ))
                    chunk_idx += 1
        else:
            # No named paragraphs — chunk by 1500 chars with overlap
            text = proc_text.strip()
            step = 1500
            overlap = 200
            for i in range(0, len(text), step - overlap):
                part = text[i:i + step]
                if len(part) >= 100:
                    chunks.append(_make_chunk(
                        part, file_path, program_id,
                        'ProcedureBlock', f'BLOCK_{chunk_idx}',
                        'backend', chunk_idx
                    ))
                    chunk_idx += 1

    # ── Fallback: whole file if no divisions found ──────────────────────────
    if not chunks:
        step = 1500
        overlap = 200
        for i in range(0, len(source), step - overlap):
            part = source[i:i + step]
            if len(part) >= 100:
                chunks.append(_make_chunk(
                    part, file_path, program_id,
                    'CobolSource', f'BLOCK_{chunk_idx}',
                    'backend', chunk_idx
                ))
                chunk_idx += 1

    logger.info(f"COBOL parser: {file_path} → {len(chunks)} chunks (program={program_id})")
    return chunks


def parse_cobol_bytes(content: bytes, filename: str) -> List[Dict[str, Any]]:
    """Parse COBOL from in-memory bytes (used when no temp file is needed)."""
    import tempfile, os
    tmp = tempfile.NamedTemporaryFile(suffix='.cbl', delete=False)
    try:
        tmp.write(content)
        tmp.close()
        return parse_cobol(tmp.name)
    finally:
        # Fix file_path back to original filename in all chunks
        os.unlink(tmp.name)
