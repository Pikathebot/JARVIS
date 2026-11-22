"""
Pending confirmations: what Jarvis is waiting on an answer for, and the way to say no.

Approving is already a chat turn (``approved_action_ids``); denying used to be client-only,
so the backend kept waiting and would eventually announce a timeout for something the user
had already declined. ``POST .../deny`` closes that gap.
"""
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from app.agent import paused_turns, recent_objects
from app.agent.confirmations import get_confirmation_registry
from app.memory.thread import THREAD_SESSION_ID
from app.remote import is_remote_request

logger = logging.getLogger("jarvis.routers.confirmations")

router = APIRouter(prefix="/api/confirmations", tags=["confirmations"])


@router.get("", response_model=dict)
async def list_pending(request: Request, session_id: str | None = None) -> dict[str, Any]:
    """Everything asked and not yet answered, with how long each has left. A phone sees only the
    thread's asks: its chats run there, and other sessions' args can hold file content (audit F-015)."""
    if is_remote_request(request):
        session_id = THREAD_SESSION_ID
    registry = get_confirmation_registry()
    return {
        "timeout_seconds": registry.timeout_seconds,
        "pending": [p.to_dict() for p in registry.pending(session_id)],
    }


@router.post("/{action_id}/deny", response_model=dict)
async def deny(action_id: str, request: Request) -> dict[str, Any]:
    """The user declined: drop the ask so no timeout is announced for it, and the turn it paused."""
    registry = get_confirmation_registry()
    if is_remote_request(request):
        asked = registry.get(action_id)
        if asked is None or asked.session_id != THREAD_SESSION_ID:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail=f"No pending confirmation with id {action_id}.")
    paused_turns.drop_action(action_id)
    entry = registry.deny(action_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No pending confirmation with id {action_id}.",
        )
    recent_objects.record_declined(entry.session_id, entry.tool, entry.args)
    return {"denied": entry.to_dict()}
