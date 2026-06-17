'''SQLite-backed keyword index for local Markdown and text notes.'''

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Sequence

TOKEN_RE = re.compile(r'[a-z0-9]+')
SUPPORTED_SUFFIXES = {'.md', '.markdown', '.txt'}
SCHEMA = '''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    length INTEGER NOT NULL,
    digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terms (
    term TEXT PRIMARY KEY,
    df INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS postings (
    term TEXT NOT NULL,
    doc_id INTEGER NOT NULL,
    tf INTEGER NOT NULL,
    PRIMARY KEY (term, doc_id),
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS postings_doc ON postings(doc_id);
'''

@dataclass(frozen=True)
class Document:
    path: str
    title: str
    body: str
    length: int
    digest: str

@dataclass(frozen=True)
class Hit:
    path: str
    title: str
    score: float
    snippet: str

def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())

def iter_notes(root: Path) -> Iterator[Path]:
    if root.is_file():
        if root.suffix.lower() in SUPPORTED_SUFFIXES:
            yield root
        return
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            yield path

def load_document(path: Path, base: Path) -> Document:
    raw = path.read_text(encoding='utf-8', errors='replace')
    title = path.stem
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith('#'):
            title = stripped.lstrip('#').strip() or title
            break
    try:
        rel = path.relative_to(base).as_posix()
    except ValueError:
        rel = path.name
    digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    return Document(path=rel, title=title, body=raw, length=max(1, len(tokenize(raw))), digest=digest)

def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()

def clear_db(conn: sqlite3.Connection) -> None:
    conn.executescript('DELETE FROM postings; DELETE FROM terms; DELETE FROM documents;')
    conn.commit()

def build_index(notes: Path, db_path: Path) -> int:
    base = notes if notes.is_dir() else notes.parent
    docs = [load_document(path, base) for path in iter_notes(notes)]
    conn = connect(db_path)
    try:
        init_db(conn)
        clear_db(conn)
        for doc in docs:
            cur = conn.execute(
                'INSERT INTO documents(path, title, body, length, digest) VALUES (?, ?, ?, ?, ?)',
                (doc.path, doc.title, doc.body, doc.length, doc.digest),
            )
            doc_id = int(cur.lastrowid)
            counts: dict[str, int] = {}
            for term in tokenize(doc.body):
                counts[term] = counts.get(term, 0) + 1
            for term, tf in counts.items():
                conn.execute('INSERT INTO postings(term, doc_id, tf) VALUES (?, ?, ?)', (term, doc_id, tf))
        conn.execute('INSERT INTO terms(term, df) SELECT term, COUNT(*) FROM postings GROUP BY term')
        conn.commit()
        return len(docs)
    finally:
        conn.close()

def _snippet(text: str, query_terms: Sequence[str], limit: int = 160) -> str:
    lower = text.lower()
    positions = [lower.find(term) for term in query_terms if term and lower.find(term) >= 0]
    start = max(0, (min(positions) if positions else 0) - 40)
    chunk = ' '.join(text[start : start + limit].split())
    return chunk or text[:limit].strip()

def search(db_path: Path, query: str, top_k: int = 5) -> list[Hit]:
    terms = sorted(set(tokenize(query)))
    if not terms or top_k <= 0:
        return []
    conn = connect(db_path)
    try:
        init_db(conn)
        placeholders = ','.join('?' for _ in terms)
        rows = conn.execute(f'SELECT term, df FROM terms WHERE term IN ({placeholders})', terms).fetchall()
        if not rows:
            return []
        df_map = {str(term): int(df) for term, df in rows}
        doc_count = int(conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0])
        if doc_count == 0:
            return []
        idf = {term: math.log((doc_count + 1) / (df + 0.5)) for term, df in df_map.items()}
        scores: dict[int, float] = {}
        postings = conn.execute(
            f'SELECT term, doc_id, tf FROM postings WHERE term IN ({placeholders})', terms
        ).fetchall()
        for term, doc_id, tf in postings:
            weight = (1.0 + math.log(int(tf))) * idf[str(term)]
            scores[int(doc_id)] = scores.get(int(doc_id), 0.0) + weight
        if not scores:
            return []
        doc_ids = list(scores)
        doc_placeholders = ','.join('?' for _ in doc_ids)
        docs = conn.execute(
            f'SELECT id, path, title, body, length FROM documents WHERE id IN ({doc_placeholders})', doc_ids
        ).fetchall()
        hits: list[Hit] = []
        for doc_id, path, title, body, length in docs:
            score = scores[int(doc_id)] / math.sqrt(max(1, int(length)))
            hits.append(Hit(path=str(path), title=str(title), score=round(score, 6), snippet=_snippet(str(body), terms)))
        hits.sort(key=lambda hit: (-hit.score, hit.path))
        return hits[:top_k]
    finally:
        conn.close()
