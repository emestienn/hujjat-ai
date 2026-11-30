"""A small SQLite store for documents/chunks and chat conversations/messages."""

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,
    filename    TEXT NOT NULL,
    pages       INTEGER NOT NULL,
    size_bytes  INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page         INTEGER NOT NULL,
    position     INTEGER NOT NULL,
    text         TEXT NOT NULL,
    embedding    BLOB
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id);
CREATE TABLE IF NOT EXISTS pages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page         INTEGER NOT NULL,
    text         TEXT NOT NULL,
    UNIQUE(document_id, page)
);
CREATE TABLE IF NOT EXISTS conversations (
    id          TEXT PRIMARY KEY,
    title       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id  TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL,
    content          TEXT NOT NULL,
    sources          TEXT,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
"""


@dataclass
class Chunk:
    id: int
    document_id: str
    filename: str
    page: int
    text: str
    embedding: np.ndarray | None


class Store:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._version = 0  # bumped on every write so caches know when to rebuild

    @property
    def version(self) -> int:
        return self._version

    @contextmanager
    def _tx(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
                self._version += 1
            except Exception:
                self._conn.rollback()
                raise

    def add_document(
        self,
        filename: str,
        page_texts: list[str],
        size_bytes: int,
        chunks: list[tuple[int, str]],
        embeddings: list[list[float]] | None = None,
    ) -> str:
        doc_id = uuid.uuid4().hex[:12]
        now = datetime.now(UTC).isoformat()
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO documents (id, filename, pages, size_bytes, created_at) VALUES (?,?,?,?,?)",
                (doc_id, filename, len(page_texts), size_bytes, now),
            )
            conn.executemany(
                "INSERT INTO pages (document_id, page, text) VALUES (?,?,?)",
                [(doc_id, i, text) for i, text in enumerate(page_texts, start=1)],
            )
            rows = []
            position_in_page: dict[int, int] = {}
            for page, text in chunks:
                pos = position_in_page.get(page, 0)
                position_in_page[page] = pos + 1
                emb = None
                if embeddings is not None:
                    emb = np.asarray(embeddings[len(rows)], dtype=np.float32).tobytes()
                rows.append((doc_id, page, pos, text, emb))
            conn.executemany(
                "INSERT INTO chunks (document_id, page, position, text, embedding) VALUES (?,?,?,?,?)",
                rows,
            )
        return doc_id

    def list_documents(self) -> list[dict]:
        cur = self._conn.execute(
            """SELECT d.*, COUNT(c.id) AS chunks FROM documents d
               LEFT JOIN chunks c ON c.document_id = d.id
               GROUP BY d.id ORDER BY d.created_at DESC"""
        )
        return [dict(r) for r in cur.fetchall()]

    def get_document(self, doc_id: str) -> dict | None:
        docs = [d for d in self.list_documents() if d["id"] == doc_id]
        return docs[0] if docs else None

    def delete_document(self, doc_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return cur.rowcount > 0

    # -- conversations -----------------------------------------------------

    def create_conversation(self, title: str | None = None) -> str:
        conv_id = uuid.uuid4().hex[:12]
        now = datetime.now(UTC).isoformat()
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?,?,?,?)",
                (conv_id, title, now, now),
            )
        return conv_id

    @staticmethod
    def _conv_row(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["title"] = d["title"] or "New chat"
        return d

    def list_conversations(self) -> list[dict]:
        cur = self._conn.execute(
            """SELECT c.*, COUNT(m.id) AS message_count FROM conversations c
               LEFT JOIN messages m ON m.conversation_id = c.id
               GROUP BY c.id ORDER BY c.updated_at DESC"""
        )
        return [self._conv_row(r) for r in cur.fetchall()]

    def get_conversation(self, conv_id: str) -> dict | None:
        cur = self._conn.execute(
            """SELECT c.*, COUNT(m.id) AS message_count FROM conversations c
               LEFT JOIN messages m ON m.conversation_id = c.id
               WHERE c.id = ? GROUP BY c.id""",
            (conv_id,),
        )
        row = cur.fetchone()
        return self._conv_row(row) if row else None

    def rename_conversation(self, conv_id: str, title: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, datetime.now(UTC).isoformat(), conv_id),
            )
            return cur.rowcount > 0

    def delete_conversation(self, conv_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            return cur.rowcount > 0

    def add_message(
        self, conversation_id: str, role: str, content: str, sources: list[dict] | None = None
    ) -> int:
        now = datetime.now(UTC).isoformat()
        with self._tx() as conn:
            cur = conn.execute(
                "INSERT INTO messages (conversation_id, role, content, sources, created_at) VALUES (?,?,?,?,?)",
                (conversation_id, role, content, json.dumps(sources) if sources else None, now),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id)
            )
            return cur.lastrowid

    def list_messages(self, conversation_id: str) -> list[dict]:
        cur = self._conn.execute(
            "SELECT id, role, content, sources, created_at FROM messages "
            "WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        )
        out = []
        for r in cur.fetchall():
            d = dict(r)
            d["sources"] = json.loads(d["sources"]) if d["sources"] else []
            out.append(d)
        return out

    # -- pages (authoritative full text, used for export and whole-document edits) ----

    def get_pages(self, document_id: str) -> list[dict]:
        cur = self._conn.execute(
            "SELECT page, text FROM pages WHERE document_id = ? ORDER BY page", (document_id,)
        )
        return [dict(r) for r in cur.fetchall()]

    def get_page(self, document_id: str, page: int) -> dict | None:
        cur = self._conn.execute(
            "SELECT page, text FROM pages WHERE document_id = ? AND page = ?", (document_id, page)
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def update_page_text(self, document_id: str, page: int, text: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE pages SET text = ? WHERE document_id = ? AND page = ?", (text, document_id, page)
            )
            return cur.rowcount > 0

    def replace_page_chunks(
        self, document_id: str, page: int, texts: list[str], embeddings: list[list[float]] | None
    ) -> None:
        """Swap out every search chunk for one page (used after an edit changes that page's text)."""
        with self._tx() as conn:
            conn.execute("DELETE FROM chunks WHERE document_id = ? AND page = ?", (document_id, page))
            rows = []
            for i, text in enumerate(texts):
                emb = None
                if embeddings is not None:
                    emb = np.asarray(embeddings[i], dtype=np.float32).tobytes()
                rows.append((document_id, page, i, text, emb))
            conn.executemany(
                "INSERT INTO chunks (document_id, page, position, text, embedding) VALUES (?,?,?,?,?)",
                rows,
            )

    def all_chunks(self) -> list[Chunk]:
        cur = self._conn.execute(
            """SELECT c.id, c.document_id, d.filename, c.page, c.text, c.embedding
               FROM chunks c JOIN documents d ON d.id = c.document_id
               ORDER BY c.document_id, c.page, c.position"""
        )
        out = []
        for r in cur.fetchall():
            emb = np.frombuffer(r["embedding"], dtype=np.float32) if r["embedding"] else None
            out.append(Chunk(r["id"], r["document_id"], r["filename"], r["page"], r["text"], emb))
        return out
