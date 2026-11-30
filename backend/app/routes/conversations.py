from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import get_services
from ..schemas import ConversationCreate, ConversationDetail, ConversationOut, ConversationRename
from ..services import Services

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(svc: Services = Depends(get_services)):
    """List every chat, most recently active first."""
    return svc.store.list_conversations()


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(req: ConversationCreate, svc: Services = Depends(get_services)):
    """Start a new, empty chat. A chat is also created automatically on the first question."""
    conv_id = svc.store.create_conversation(req.title)
    return svc.store.get_conversation(conv_id)


@router.get("/{conv_id}", response_model=ConversationDetail)
def get_conversation(conv_id: str, svc: Services = Depends(get_services)):
    """Get a chat's messages, in order."""
    conv = svc.store.get_conversation(conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return {**conv, "messages": svc.store.list_messages(conv_id)}


@router.patch("/{conv_id}", response_model=ConversationOut)
def rename_conversation(conv_id: str, req: ConversationRename, svc: Services = Depends(get_services)):
    if not svc.store.rename_conversation(conv_id, req.title):
        raise HTTPException(404, "Conversation not found")
    return svc.store.get_conversation(conv_id)


@router.delete("/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conv_id: str, svc: Services = Depends(get_services)):
    if not svc.store.delete_conversation(conv_id):
        raise HTTPException(404, "Conversation not found")
