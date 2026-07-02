"""
HP Tandem / NonStop Parser — TAL & TACL Adaptive Chunking
TAL  (Transaction Application Language) — procedural, C-like
TACL (Tandem Advanced Command Language) — shell/macro scripting

Chunking strategy:
  TAL  → each PROC / SUBPROC / INT-block / LITERAL-block as a chunk
  TACL → each ?MACRO / ?ROUTINE / ?PROCEDURE / ?IF block as a chunk
"""

import re
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# ─── TAL patterns ─────────────────────────────────────────────────────────────

# PROC / SUBPROC declaration
TAL_PROC_PATTERN = re.compile(
    r'^(\s*(?:PROC|SUBPROC|FUNCTION)\s+(\w+).*?;)',
    re.IGNORECASE | re.MULTILINE
)

# Block begin/end
TAL_BEGIN = re.compile(r'\bBEGIN\b', re.IGNORECASE)
TAL_END   = re.compile(r'\bEND\b\s*;', re.IGNORECASE)

# DEFINE block
TAL_DEFINE = re.compile(r'^\s*DEFINE\s+(\w+)', re.IGNORECASE | re.MULTILINE)

# LITERAL section
TAL_LITERAL = re.compile(r'^\s*LITERAL\s+(\w+)', re.IGNORECASE | re.MULTILINE)

# ─── TACL patterns ────────────────────────────────────────────────────────────

TACL_BLOCK_START = re.compile(
    r'^\s*\?(\w+)\s+([\w\-]+)',   # ?keyword name
    re.IGNORECASE | re.MULTILINE
)
TACL_END_DEFINE = re.compile(r'^\s*#END\s+DEFINE', re.IGNORECASE | re.MULTILINE)
TACL_COMMENT    = re.compile(r'^\s*==.*$', re.MULTILINE)


# ─── Shared helpers ───────────────────────────────────────────────────────────

def _make_chunk(
    content: str,
    file_path: str,
    language: str,
    entity_type: str,
    entity_name: str,
    chunk_index: int
) -> Dict[str, Any]:
    return {
        'content': content,
        'file_path': file_path,
        'file_name': file_path.split('/')[-1].split('\\')[-1],
        'language': language,
        'category': 'backend',
        'chunk_index': chunk_index,
        'source_format': language,
        'metadata': {
            'file_path': file_path,
            'language': language,
            'category': 'backend',
            'entity_type': entity_type,
            'entity_name': entity_name,
            'source_format': language,
            'lines_of_code': content.count('\n') + 1,
            'size_bytes': len(content.encode('utf-8')),
        }
    }


def _fallback_chunks(
    source: str,
    file_path: str,
    language: str
) -> List[Dict[str, Any]]:
    """Character-based chunking when structure extraction yields nothing."""
    chunks = []
    step, overlap = 1500, 200
    for i, start in enumerate(range(0, len(source), step - overlap)):
        part = source[start:start + step]
        if len(part) >= 80:
            chunks.append(_make_chunk(
                part, file_path, language,
                f'{language.upper()}Block', f'BLOCK_{i}', i
            ))
    return chunks


# ─── TAL parser ───────────────────────────────────────────────────────────────

def _extract_tal_procedures(source: str) -> List[Dict[str, str]]:
    """
    Extract PROC/SUBPROC bodies from TAL source.
    Uses a BEGIN/END depth counter to find the matching END.
    """
    procs = []
    lines = source.splitlines()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        # Detect PROC/SUBPROC/FUNCTION header
        m = re.match(r'^\s*(PROC|SUBPROC|FUNCTION)\s+(\w+)', line, re.IGNORECASE)
        if m:
            proc_type = m.group(1).upper()
            proc_name = m.group(2).upper()
            proc_lines = [line]
            depth = 0
            i += 1
            # Scan forward for the matching END;
            while i < n:
                l = lines[i]
                proc_lines.append(l)
                depth += len(TAL_BEGIN.findall(l))
                if TAL_END.search(l):
                    if depth <= 1:
                        break
                    depth -= 1
                i += 1
            procs.append({
                'type': proc_type,
                'name': proc_name,
                'content': '\n'.join(proc_lines)
            })
        i += 1

    return procs


def _extract_tal_defines(source: str) -> List[Dict[str, str]]:
    """Extract DEFINE blocks."""
    defines = []
    for m in TAL_DEFINE.finditer(source):
        name = m.group(1).upper()
        start = m.start()
        # Find the semicolon that ends the DEFINE
        end = source.find(';', start)
        if end == -1:
            end = min(start + 500, len(source))
        defines.append({'name': name, 'content': source[start:end + 1]})
    return defines


def parse_tal(file_path: str) -> List[Dict[str, Any]]:
    """Parse a TAL source file into adaptive chunks."""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            source = f.read()
    except Exception as e:
        logger.error(f"Cannot read TAL file {file_path}: {e}")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0

    # Procedures
    for proc in _extract_tal_procedures(source):
        if len(proc['content']) >= 40:
            chunks.append(_make_chunk(
                proc['content'], file_path, 'tal',
                proc['type'], proc['name'], idx
            ))
            idx += 1

    # DEFINE blocks
    for defn in _extract_tal_defines(source):
        chunks.append(_make_chunk(
            defn['content'], file_path, 'tal',
            'Define', defn['name'], idx
        ))
        idx += 1

    if not chunks:
        chunks = _fallback_chunks(source, file_path, 'tal')

    logger.info(f"TAL parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── TACL parser ─────────────────────────────────────────────────────────────

def _extract_tacl_blocks(source: str) -> List[Dict[str, str]]:
    """
    Extract ?MACRO, ?ROUTINE, ?PROCEDURE, ?IF, ?WHILE blocks from TACL source.
    A block ends at the next ?keyword at the same or lower level, or #END DEFINE.
    """
    blocks = []
    lines  = source.splitlines()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        m = re.match(r'^\s*\?(\w+)\s*([\w\-]*)', line, re.IGNORECASE)
        if m:
            kw   = m.group(1).upper()
            name = m.group(2).upper() or kw
            block_lines = [line]
            i += 1
            while i < n:
                l = lines[i]
                # End at next top-level ? keyword or #END DEFINE
                if re.match(r'^\s*\?(\w+)', l, re.IGNORECASE) or TACL_END_DEFINE.match(l):
                    block_lines.append(l)
                    break
                block_lines.append(l)
                i += 1
            blocks.append({
                'keyword': kw,
                'name': name,
                'content': '\n'.join(block_lines)
            })
        else:
            i += 1

    return blocks


def parse_tacl(file_path: str) -> List[Dict[str, Any]]:
    """Parse a TACL script file into adaptive chunks."""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            source = f.read()
    except Exception as e:
        logger.error(f"Cannot read TACL file {file_path}: {e}")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0

    for block in _extract_tacl_blocks(source):
        if len(block['content']) >= 30:
            chunks.append(_make_chunk(
                block['content'], file_path, 'tacl',
                block['keyword'], block['name'], idx
            ))
            idx += 1

    if not chunks:
        chunks = _fallback_chunks(source, file_path, 'tacl')

    logger.info(f"TACL parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── DDL parser (HP Tandem SQL/MX DDL) ───────────────────────────────────────

def parse_tandem_ddl(file_path: str) -> List[Dict[str, Any]]:
    """
    Parse Tandem DDL (table/index/view definitions).
    Each CREATE statement becomes one chunk.
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            source = f.read()
    except Exception as e:
        logger.error(f"Cannot read DDL file {file_path}: {e}")
        return []

    chunks: List[Dict[str, Any]] = []
    idx = 0
    # Split on CREATE statements
    parts = re.split(r'(?=\bCREATE\b)', source, flags=re.IGNORECASE)
    for part in parts:
        part = part.strip()
        if len(part) >= 30:
            name_m = re.search(r'CREATE\s+(?:TABLE|INDEX|VIEW|CATALOG|SCHEMA)\s+(\S+)', part, re.IGNORECASE)
            name = name_m.group(1).upper() if name_m else f'DDL_{idx}'
            etype_m = re.search(r'CREATE\s+(\w+)', part, re.IGNORECASE)
            etype = etype_m.group(1).upper() if etype_m else 'DDLStatement'
            chunks.append(_make_chunk(part, file_path, 'ddl', etype, name, idx))
            idx += 1

    if not chunks:
        chunks = _fallback_chunks(source, file_path, 'ddl')

    logger.info(f"DDL parser: {file_path} → {len(chunks)} chunks")
    return chunks


# ─── Public dispatcher ────────────────────────────────────────────────────────

def parse_tandem(file_path: str) -> List[Dict[str, Any]]:
    """
    Dispatch to the correct Tandem parser based on file extension.
    """
    ext = file_path.rsplit('.', 1)[-1].lower() if '.' in file_path else ''
    if ext in ('tal', 'talkig', 'g'):
        return parse_tal(file_path)
    elif ext in ('tacl', 'macro'):
        return parse_tacl(file_path)
    elif ext == 'ddl':
        return parse_tandem_ddl(file_path)
    else:
        # Unknown — try TAL first, fallback to text chunks
        chunks = parse_tal(file_path)
        if not chunks:
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    source = f.read()
                chunks = _fallback_chunks(source, file_path, 'tandem')
            except Exception as e:
                logger.error(f"Fallback parse failed for {file_path}: {e}")
        return chunks


def parse_tandem_bytes(content: bytes, filename: str) -> List[Dict[str, Any]]:
    """Parse Tandem source from in-memory bytes."""
    import tempfile, os
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'tal'
    tmp = tempfile.NamedTemporaryFile(suffix=f'.{ext}', delete=False)
    try:
        tmp.write(content)
        tmp.close()
        chunks = parse_tandem(tmp.name)
        # Fix file_path back to original filename
        for c in chunks:
            c['file_path'] = filename
            c['metadata']['file_path'] = filename
        return chunks
    finally:
        os.unlink(tmp.name)
