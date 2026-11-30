"""Turn a document's current (possibly edited) page text back into a downloadable file.

DOCX originals are patched in place, paragraph by paragraph, so unrelated formatting (fonts,
bullets, headings) survives an edit. Every other source type, and any DOCX edit whose shape
doesn't line up with the original paragraphs, falls back to a freshly built, cleanly formatted
DOCX — not a pixel copy of the original, but a readable, properly structured document.
"""

import io
from pathlib import Path

from docx import Document as DocxDocument

from .ingest import clean_text

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _set_paragraph_text(paragraph, text: str) -> None:
    runs = paragraph.runs
    if runs:
        runs[0].text = text
        for run in runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def patch_docx(path: Path, old_text: str, new_text: str) -> bytes | None:
    """Try to apply an edit to the live .docx in place. Returns the new file's bytes on success,
    or None if the document's structure no longer matches what we expect (different paragraph
    count), in which case the caller should fall back to `build_docx`."""
    try:
        doc = DocxDocument(path)
    except Exception:
        return None

    paragraphs = doc.paragraphs
    live_text = clean_text("\n".join(p.text for p in paragraphs))
    if live_text != old_text:
        return None

    old_lines = old_text.split("\n")
    new_lines = new_text.split("\n")
    if len(old_lines) != len(paragraphs) or len(new_lines) != len(paragraphs):
        return None

    for paragraph, line in zip(paragraphs, new_lines, strict=True):
        _set_paragraph_text(paragraph, line)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_docx(filename: str, pages: list[str]) -> bytes:
    """Build a brand-new, cleanly formatted .docx from a document's current page texts."""
    doc = DocxDocument()
    doc.add_heading(Path(filename).stem, level=1)
    multi_page = len(pages) > 1
    for i, text in enumerate(pages, start=1):
        if multi_page:
            doc.add_heading(f"Page {i}", level=2)
        for paragraph in text.split("\n"):
            paragraph = paragraph.strip()
            if paragraph:
                doc.add_paragraph(paragraph)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
