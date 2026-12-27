"""Authenticated streaming Genie chat and explicit order confirmation routes."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import commerce, orders
from .agent import MAX_HISTORY_MESSAGES, open_user_mcp_session, run_agent_turn, structured_result
from .agent_schemas import ChatTurnInput
from .db import get_db_session, make_engine
from .models import GenieConversation, User, UserAllergen, UserProfile
from .rate_limit import allow_attempt
from .security import get_current_user, utc_now

router = APIRouter(prefix="/api/chat", tags=["Genie"])
logger = logging.getLogger(__name__)
LEASE_SECONDS = 900


def _conversation_for_user(db: Session, conversation_id: UUID, user_id: UUID, *, lock: bool = False) -> GenieConversation:
    query = select(GenieConversation).where(
        GenieConversation.id == conversation_id,
        GenieConversation.user_id == user_id,
    )
    if lock:
        query = query.with_for_update()
    conversation = db.scalar(query)
    if conversation is None:
        raise HTTPException(status_code=404, detail={"code": "conversation_unavailable", "message": "Conversation is unavailable"})
    return conversation


def _claim_turn(db: Session, user: User, payload: ChatTurnInput) -> tuple[GenieConversation, UUID, list[dict]]:
    now = utc_now()
    if payload.conversation_id is None:
        conversation = GenieConversation(user_id=user.id, messages=[])
        db.add(conversation)
        db.flush()
    else:
        conversation = _conversation_for_user(db, payload.conversation_id, user.id, lock=True)
    if conversation.active_request_id is not None and conversation.lease_expires_at and conversation.lease_expires_at > now:
        raise HTTPException(status_code=409, detail={"code": "conversation_busy", "message": "This conversation is processing another message"})
    request_id = uuid4()
    history = list(conversation.messages or [])
    conversation.active_request_id = request_id
    conversation.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    # A new user turn invalidates a displayed preview. The user must request a fresh preview.
    conversation.pending_preview = None
    conversation.revision += 1
    conversation.updated_at = now
    db.commit()
    return conversation, request_id, history


def _finish_turn(conversation_id: UUID, user_id: UUID, request_id: UUID, messages: list[dict], pending_preview: dict | None) -> bool:
    with Session(make_engine()) as db:
        conversation = _conversation_for_user(db, conversation_id, user_id, lock=True)
        if conversation.active_request_id != request_id:
            db.rollback()
            return False
        conversation.messages = messages[-MAX_HISTORY_MESSAGES:]
        conversation.pending_preview = pending_preview
        conversation.active_request_id = None
        conversation.lease_expires_at = None
        conversation.revision += 1
        conversation.updated_at = utc_now()
        db.commit()
        return True


def _release_turn(conversation_id: UUID, user_id: UUID, request_id: UUID, user_text: str) -> None:
    with Session(make_engine()) as db:
        conversation = db.scalar(
            select(GenieConversation)
            .where(GenieConversation.id == conversation_id, GenieConversation.user_id == user_id)
            .with_for_update()
        )
        if conversation is None or conversation.active_request_id != request_id:
            return
        history = list(conversation.messages or [])
        if not history or history[-1].get("content") != user_text or history[-1].get("role") != "user":
            history.append({"role": "user", "content": user_text})
        conversation.messages = history[-MAX_HISTORY_MESSAGES:]
        conversation.active_request_id = None
        conversation.lease_expires_at = None
        conversation.revision += 1
        conversation.updated_at = utc_now()
        db.commit()


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n".encode("utf-8")


@router.post("/stream")
def stream_chat(
    payload: ChatTurnInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    if not allow_attempt(f"genie:{user.id}", limit=12, window_seconds=60):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "Please wait before sending another message"})
    conversation, request_id, history = _claim_turn(db, user, payload)
    conversation_id = conversation.id
    user_id = user.id
    blocked_allergens = frozenset(
        db.scalars(select(UserAllergen.allergen).where(UserAllergen.user_id == user.id)).all()
    )
    profile = db.get(UserProfile, user.id)

    async def stream():
        queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()
        pending_preview: dict | None = None

        async def emit(name: str, data: dict) -> None:
            await queue.put((name, data))

        async def on_preview(value: dict) -> None:
            nonlocal pending_preview
            display = {
                key: value.get(key)
                for key in ("restaurant", "items", "subtotal", "total", "eta_minutes", "additional_confirmation_required")
            }
            pending_preview = {"confirmation_id": value["confirmation_id"], "display": display, "high_value_confirmation_id": None}

        async def produce() -> None:
            try:
                async with open_user_mcp_session(user) as mcp_session:
                    messages = await run_agent_turn(
                        mcp_session,
                        history,
                        payload.message,
                        emit,
                        on_preview,
                        blocked_allergens=blocked_allergens,
                        diet=profile.diet if profile else "veg",
                    )
                await asyncio.to_thread(_finish_turn, conversation_id, user_id, request_id, messages, pending_preview)
                await queue.put(("done", {"conversation_id": str(conversation_id)}))
            except asyncio.CancelledError:
                await asyncio.to_thread(_release_turn, conversation_id, user_id, request_id, payload.message)
                raise
            except Exception as exc:
                logger.exception("Genie turn failed (%s)", type(exc).__name__)
                await asyncio.to_thread(_release_turn, conversation_id, user_id, request_id, payload.message)
                await queue.put(("error", {"code": "genie_unavailable", "message": "Genie could not complete this turn. Please try again."}))
                await queue.put(("done", {"conversation_id": str(conversation_id)}))
            finally:
                await queue.put(None)

        yield _sse("conversation", {"conversation_id": str(conversation_id)})
        task = asyncio.create_task(produce())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                name, data = item
                yield _sse(name, data)
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{conversation_id}")
def get_conversation(conversation_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    conversation = _conversation_for_user(db, conversation_id, user.id)
    transcript = [
        {"role": message.get("role"), "content": message.get("content", "")}
        for message in conversation.messages or []
        if message.get("role") in {"user", "assistant"} and message.get("content")
    ]
    pending = conversation.pending_preview or None
    return {
        "conversation_id": str(conversation.id),
        "messages": transcript,
        "pending_preview": pending.get("display") if pending else None,
        "requires_second_confirmation": bool(pending and pending.get("high_value_confirmation_id")),
    }


async def _place_via_mcp(user: User, confirmation_id: str, high_value_confirmation_id: str | None):
    async with open_user_mcp_session(user) as mcp_session:
        result = await mcp_session.call_tool(
            "place_order",
            {"confirmation_id": confirmation_id, "high_value_confirmation_id": high_value_confirmation_id},
        )
    if getattr(result, "is_error", False):
        content = " ".join(block.text for block in (result.content or []) if getattr(block, "text", None))
        raise HTTPException(status_code=409, detail={"code": "order_confirmation_failed", "message": content[:240] or "The order confirmation is no longer valid"})
    return structured_result(result)


@router.post("/{conversation_id}/confirm")
async def confirm_preview(conversation_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    conversation = _conversation_for_user(db, conversation_id, user.id, lock=True)
    if conversation.active_request_id is not None and conversation.lease_expires_at and conversation.lease_expires_at > utc_now():
        raise HTTPException(status_code=409, detail={"code": "conversation_busy", "message": "Wait for the current reply to finish"})
    pending = dict(conversation.pending_preview or {})
    if not pending.get("confirmation_id"):
        raise HTTPException(status_code=409, detail={"code": "preview_required", "message": "Request a new order preview before confirming"})
    display = pending.get("display") or {}
    if display.get("additional_confirmation_required"):
        if pending.get("high_value_confirmation_id"):
            return {"status": "additional_confirmation_required", "total": display.get("total")}
        request_id = uuid4()
        conversation.active_request_id = request_id
        conversation.lease_expires_at = utc_now() + timedelta(seconds=60)
        db.commit()
        try:
            high_value = orders.confirm_high_value(db, user, pending["confirmation_id"])
            pending["high_value_confirmation_id"] = high_value["high_value_confirmation_id"]
            conversation = _conversation_for_user(db, conversation_id, user.id, lock=True)
            if conversation.active_request_id != request_id:
                raise HTTPException(status_code=409, detail={"code": "conversation_changed", "message": "Conversation changed during confirmation"})
            conversation.pending_preview = pending
            conversation.active_request_id = None
            conversation.lease_expires_at = None
            conversation.revision += 1
            conversation.updated_at = utc_now()
            db.commit()
            return {"status": "additional_confirmation_required", "total": display.get("total")}
        except commerce.CommerceError as exc:
            db.rollback()
            conversation = db.scalar(select(GenieConversation).where(GenieConversation.id == conversation_id, GenieConversation.user_id == user.id))
            if conversation is not None and conversation.active_request_id == request_id:
                conversation.active_request_id = None
                conversation.lease_expires_at = None
                db.commit()
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
        except Exception:
            db.rollback()
            conversation = db.scalar(select(GenieConversation).where(GenieConversation.id == conversation_id, GenieConversation.user_id == user.id))
            if conversation is not None and conversation.active_request_id == request_id:
                conversation.active_request_id = None
                conversation.lease_expires_at = None
                db.commit()
            raise

    request_id = uuid4()
    conversation.active_request_id = request_id
    conversation.lease_expires_at = utc_now() + timedelta(seconds=300)
    db.commit()
    try:
        order = await _place_via_mcp(user, pending["confirmation_id"], None)
        conversation = _conversation_for_user(db, conversation_id, user.id, lock=True)
        if conversation.active_request_id == request_id:
            conversation.pending_preview = None
            conversation.active_request_id = None
            conversation.lease_expires_at = None
            conversation.revision += 1
            conversation.updated_at = utc_now()
            db.commit()
        return {"status": "placed", "order": order}
    except Exception:
        db.rollback()
        conversation = db.scalar(select(GenieConversation).where(GenieConversation.id == conversation_id, GenieConversation.user_id == user.id))
        if conversation is not None and conversation.active_request_id == request_id:
            conversation.active_request_id = None
            conversation.lease_expires_at = None
            db.commit()
        raise


@router.post("/{conversation_id}/confirm-high-value")
async def confirm_high_value_preview(conversation_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db_session)):
    conversation = _conversation_for_user(db, conversation_id, user.id, lock=True)
    pending = dict(conversation.pending_preview or {})
    high_value_id = pending.get("high_value_confirmation_id")
    if not pending.get("confirmation_id") or not high_value_id:
        raise HTTPException(status_code=409, detail={"code": "additional_confirmation_required", "message": "First confirm the displayed high-value order preview"})
    if conversation.active_request_id is not None and conversation.lease_expires_at and conversation.lease_expires_at > utc_now():
        raise HTTPException(status_code=409, detail={"code": "conversation_busy", "message": "This confirmation is already processing"})
    request_id = uuid4()
    conversation.active_request_id = request_id
    conversation.lease_expires_at = utc_now() + timedelta(seconds=300)
    db.commit()
    try:
        order = await _place_via_mcp(user, pending["confirmation_id"], high_value_id)
        conversation = _conversation_for_user(db, conversation_id, user.id, lock=True)
        if conversation.active_request_id == request_id:
            conversation.pending_preview = None
            conversation.active_request_id = None
            conversation.lease_expires_at = None
            conversation.revision += 1
            conversation.updated_at = utc_now()
            db.commit()
        return {"status": "placed", "order": order}
    except Exception:
        db.rollback()
        conversation = db.scalar(select(GenieConversation).where(GenieConversation.id == conversation_id, GenieConversation.user_id == user.id))
        if conversation is not None and conversation.active_request_id == request_id:
            conversation.active_request_id = None
            conversation.lease_expires_at = None
            db.commit()
        raise
