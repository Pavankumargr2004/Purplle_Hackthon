from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.models import StoreEvent
from app.storage import connect, datastore, insert_pos

router = APIRouter()


class PosLoadRequest(BaseModel):
    path: str


def _event_payload(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict) and isinstance(raw.get("events"), list):
        return raw["events"]
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="payload must be a JSON array or an object with an events array",
    )


@router.post("/events/ingest", status_code=status.HTTP_200_OK)
async def ingest_events_batch(request: Request, response: Response):
    raw = await request.json()
    events = _event_payload(raw)
    if len(events) > 500:
        raise HTTPException(status_code=400, detail="batch limit exceeded: max 500 events")

    accepted = duplicate = rejected = 0
    errors: list[dict[str, Any]] = []

    for idx, item in enumerate(events):
        event_id = item.get("event_id") if isinstance(item, dict) else None
        try:
            event = StoreEvent.model_validate(item)
            saved = datastore.add_event_if_idempotent(event.model_dump(mode="json"))
            if saved:
                accepted += 1
            else:
                duplicate += 1
        except Exception as exc:
            rejected += 1
            errors.append({"index": idx, "event_id": str(event_id) if event_id else None, "error": str(exc)})

    response.headers["X-Ingested-Count"] = str(accepted)
    return {
        "accepted": accepted,
        "duplicate": duplicate,
        "rejected": rejected,
        "errors": errors,
        "status": "success" if rejected == 0 else "partial_success",
        "processed_records": accepted + duplicate,
        "failed_records": rejected,
    }


@router.post("/pos/load")
async def load_pos_transactions(payload: PosLoadRequest):
    path = Path(payload.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"POS file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with connect() as conn:
        inserted = insert_pos(conn, rows)
    return {"loaded": inserted, "seen": len(rows)}
