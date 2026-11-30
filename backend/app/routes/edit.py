import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ..deps import get_services
from ..schemas import EditApplyRequest, EditRequest, EditTarget
from ..services import Services

router = APIRouter(prefix="/api/edit", tags=["edit"])
log = logging.getLogger(__name__)


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/stream")
def edit_stream(req: EditRequest, svc: Services = Depends(get_services)):
    """Locate the page an instruction refers to, then stream the AI's rewrite of that whole
    page as SSE: `target` (the page found), many `token` events, then `done` (or `error`)."""
    doc = svc.store.get_document(req.document_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    hits = svc.retriever.search(req.instruction, k=1, document_ids=[req.document_id])
    if not hits:
        raise HTTPException(422, "Couldn't find a passage to edit in this document. Try being more specific.")
    page = svc.store.get_page(req.document_id, hits[0].chunk.page)
    if page is None:  # pragma: no cover - a chunk always has a matching page
        raise HTTPException(404, "Page not found")

    target = EditTarget(
        document_id=req.document_id, filename=doc["filename"], page=page["page"], original_text=page["text"]
    )

    def events():
        yield _sse("target", target.model_dump())
        revised: list[str] = []
        try:
            for token in svc.provider.edit(req.instruction, target.original_text):
                revised.append(token)
                yield _sse("token", token)
            yield _sse("done", {"text": "".join(revised).strip()})
        except Exception as e:  # bad key, quota, or a transient outage at the provider
            log.exception("LLM provider failed during edit")
            yield _sse("error", {"message": f"The AI provider returned an error: {e}"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/apply")
def apply_edit(req: EditApplyRequest, svc: Services = Depends(get_services)):
    """Persist an edited page: updates its text, re-indexes it for search, and keeps a
    patchable .docx in sync when possible."""
    if not svc.apply_edit(req.document_id, req.page, req.text):
        raise HTTPException(404, "Page not found")
    return {"status": "ok"}
