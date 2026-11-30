from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status

from ..deps import get_services
from ..ingest import EmptyDocumentError, UnsupportedFileError
from ..schemas import DocumentOut, PageOut
from ..services import Services

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _content_disposition(filename: str) -> str:
    """RFC 5987-encoded Content-Disposition: plain HTTP headers are latin-1 only, and
    uploaded filenames here are often Cyrillic/Uzbek, so a raw filename can break the header."""
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii").strip() or "document.docx"
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.get("", response_model=list[DocumentOut])
def list_documents(svc: Services = Depends(get_services)):
    """List every uploaded document, newest first."""
    return svc.store.list_documents()


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(file: UploadFile, svc: Services = Depends(get_services)):
    """Upload a PDF, DOCX, TXT, Markdown or image file. It is parsed, chunked and indexed for search."""
    max_bytes = svc.settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"File is larger than {svc.settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    try:
        doc_id = svc.ingest(file.filename or "document.txt", data)
    except UnsupportedFileError as e:
        raise HTTPException(415, str(e)) from e
    except EmptyDocumentError as e:
        raise HTTPException(422, str(e)) from e
    return svc.store.get_document(doc_id)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: str, svc: Services = Depends(get_services)):
    """Delete a document and all of its indexed chunks."""
    if not svc.delete_document(doc_id):
        raise HTTPException(404, "Document not found")


@router.get("/{doc_id}/pages", response_model=list[PageOut])
def get_document_pages(doc_id: str, svc: Services = Depends(get_services)):
    """The document's full text, page by page (used to preview a document while editing it)."""
    if not svc.store.get_document(doc_id):
        raise HTTPException(404, "Document not found")
    return svc.store.get_pages(doc_id)


@router.get("/{doc_id}/export")
def export_document(doc_id: str, svc: Services = Depends(get_services)):
    """Download the document's current content (including any applied edits) as a .docx file."""
    result = svc.export_document(doc_id)
    if result is None:
        raise HTTPException(404, "Document not found")
    data, filename, media_type = result
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": _content_disposition(filename)},
    )
