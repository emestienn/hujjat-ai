"""Wires the store, embedder, retriever and LLM provider together for the API."""

from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .db import Store
from .embeddings import Embedder
from .export import DOCX_MEDIA_TYPE, build_docx, patch_docx
from .ingest import chunk_pages, parse_file
from .llm import Provider, get_provider
from .retrieval import Retriever
from .schemas import Source

DOCX_EXT = ".docx"


@dataclass
class Services:
    settings: Settings
    store: Store
    embedder: Embedder
    retriever: Retriever
    provider: Provider

    @classmethod
    def create(cls, settings: Settings) -> "Services":
        store = Store(settings.db_path)
        embedder = Embedder(settings)
        return cls(settings, store, embedder, Retriever(store, embedder), get_provider(settings))

    def _docx_path(self, doc_id: str) -> Path:
        return self.settings.files_dir / f"{doc_id}{DOCX_EXT}"

    def ingest(self, filename: str, data: bytes) -> str:
        parsed = parse_file(filename, data)
        chunks = chunk_pages(parsed.pages, self.settings.chunk_size, self.settings.chunk_overlap)
        embeddings = self.embedder.embed_documents([text for _, text in chunks])
        doc_id = self.store.add_document(filename, parsed.pages, len(data), chunks, embeddings)

        # Keep the original .docx bytes so a later edit can be patched in place (preserving
        # formatting) instead of only rewriting the search index. Other formats don't need
        # this: their downloads are always freshly built from the current page text.
        if Path(filename).suffix.lower() == DOCX_EXT:
            self.settings.files_dir.mkdir(parents=True, exist_ok=True)
            self._docx_path(doc_id).write_bytes(data)
        return doc_id

    def delete_document(self, doc_id: str) -> bool:
        deleted = self.store.delete_document(doc_id)
        if deleted:
            self._docx_path(doc_id).unlink(missing_ok=True)
        return deleted

    def apply_edit(self, document_id: str, page: int, new_text: str) -> bool:
        """Persist an AI-suggested rewrite of one page: updates the authoritative page text,
        re-chunks and re-embeds that page for search, and keeps a patchable .docx in sync."""
        old_page = self.store.get_page(document_id, page)
        if old_page is None:
            return False

        self.store.update_page_text(document_id, page, new_text)
        new_chunks = [text for _, text in chunk_pages([new_text], self.settings.chunk_size, self.settings.chunk_overlap)]
        embeddings = self.embedder.embed_documents(new_chunks)
        self.store.replace_page_chunks(document_id, page, new_chunks, embeddings)

        docx_path = self._docx_path(document_id)
        if docx_path.exists():
            patched = patch_docx(docx_path, old_page["text"], new_text)
            if patched is not None:
                docx_path.write_bytes(patched)
            else:
                # The edit doesn't map cleanly onto the original paragraphs (e.g. a line was
                # added or removed): give up on format fidelity for this document from now on,
                # rather than risk saving a patch that silently drops or duplicates content.
                docx_path.unlink(missing_ok=True)
        return True

    def export_document(self, doc_id: str) -> tuple[bytes, str, str] | None:
        """Returns (file_bytes, filename, media_type) for downloading the document's current
        (possibly edited) content, or None if the document doesn't exist."""
        doc = self.store.get_document(doc_id)
        if doc is None:
            return None
        stem = Path(doc["filename"]).stem

        docx_path = self._docx_path(doc_id)
        if docx_path.exists():
            return docx_path.read_bytes(), f"{stem} (edited).docx", DOCX_MEDIA_TYPE

        pages = [p["text"] for p in self.store.get_pages(doc_id)]
        return build_docx(doc["filename"], pages), f"{stem} (edited).docx", DOCX_MEDIA_TYPE

    def find_sources(self, question: str, document_ids: list[str] | None) -> list[Source]:
        hits = self.retriever.search(question, self.settings.top_k, document_ids)
        return [
            Source(
                index=i,
                document_id=h.chunk.document_id,
                filename=h.chunk.filename,
                page=h.chunk.page,
                text=h.chunk.text,
                score=h.score,
            )
            for i, h in enumerate(hits, start=1)
        ]
