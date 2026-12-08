"""Transactional outbox: eventos são gravados na MESMA transação da mudança de estado."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DiningTable, OutboxEvent

STAFF = "staff"
SESSION = "session"
CUSTOMERS = "customers"

def policy_of(t: DiningTable) -> dict[str, Any]:
    """Quem da equipe pode receber eventos desta mesa (ADR-0010)."""
    return {"mode": t.notify_mode.value,
            "attendant_id": str(t.notify_attendant_id) if t.notify_attendant_id else None}

def emit(
    db: AsyncSession,
    establishment_id: uuid.UUID,
    type_: str,
    data: dict[str, Any],
    *,
    session_id: uuid.UUID | None = None,
    audience: tuple[str, ...] = (STAFF,),
    policy: dict[str, Any] | None = None,
) -> None:
    db.add(
        OutboxEvent(
            establishment_id=establishment_id,
            session_id=session_id,
            type=type_,
            payload={"audience": list(audience), "data": data, "policy": policy},
        )
    )
