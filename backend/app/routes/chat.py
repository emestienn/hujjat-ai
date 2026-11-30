import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ..deps import get_services
from ..llm import NO_SOURCES_ANSWER, detect_language
from ..schemas import ChatRequest, ChatResponse
from ..services import Services

router = APIRouter(prefix="/api/chat", tags=["chat"])
log = logging.getLogger(__name__)


def _ensure_conversation(svc: Services, conversation_id: str | None, question: str) -> str:
    """Resolve the chat a message belongs to, creating one (titled from the question) if needed."""
    if conversation_id:
        if not svc.store.get_conversation(conversation_id):
            raise HTTPException(404, "Conversation not found")
        return conversation_id
    title = question.strip()[:60] or None
    return svc.store.create_conversation(title)


def _answer_tokens(svc: Services, req: ChatRequest, sources) -> Iterator[str]:
    if not sources:
        yield NO_SOURCES_ANSWER[detect_language(req.question)]
        return
    yield from svc.provider.stream(req.question, sources, req.history)


@router.post("", response_model=ChatResponse)
def chat(req: ChatRequest, svc: Services = Depends(get_services)):
    """Ask a question and get the full answer with its sources in one response."""
    conv_id = _ensure_conversation(svc, req.conversation_id, req.question)
    svc.store.add_message(conv_id, "user", req.question)
    sources = svc.find_sources(req.question, req.document_ids)
    try:
        answer = "".join(_answer_tokens(svc, req, sources)).strip()
    except Exception as e:  # bad key, quota, or a transient outage at the provider
        log.exception("LLM provider failed")
        raise HTTPException(502, f"The AI provider returned an error: {e}") from e
    svc.store.add_message(conv_id, "assistant", answer, [s.model_dump() for s in sources])
    return ChatResponse(answer=answer, sources=sources, provider=svc.provider.name, conversation_id=conv_id)


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/stream")
def chat_stream(req: ChatRequest, svc: Services = Depends(get_services)):
    """Same as POST /api/chat but streams Server-Sent Events:
    `meta` (the conversation id), `sources` (once), many `token` events, then `done` (or `error`)."""
    conv_id = _ensure_conversation(svc, req.conversation_id, req.question)
    svc.store.add_message(conv_id, "user", req.question)
    sources = svc.find_sources(req.question, req.document_ids)

    def events():
        yield _sse("meta", {"conversation_id": conv_id})
        yield _sse("sources", [s.model_dump() for s in sources])
        chunks: list[str] = []
        try:
            for token in _answer_tokens(svc, req, sources):
                chunks.append(token)
                yield _sse("token", token)
            answer = "".join(chunks).strip()
            svc.store.add_message(conv_id, "assistant", answer, [s.model_dump() for s in sources])
            yield _sse("done", {"provider": svc.provider.name, "conversation_id": conv_id})
        except Exception as e:  # surface provider errors (bad key, quota) to the UI
            log.exception("LLM provider failed")
            yield _sse("error", {"message": f"The AI provider returned an error: {e}"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
