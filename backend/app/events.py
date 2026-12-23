"""Lightweight in-process Server-Sent Events (SSE) broadcaster for real-time portal updates.

Broadcasts ONLY non-sensitive invalidation signals (event name, grievance_id, department_id).
Clients immediately re-fetch their own strictly RBAC-scoped API endpoints.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api/events", tags=["realtime"])

_subscribers_lock = threading.Lock()
_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []


def emit_realtime_event(event_type: str, payload: dict[str, Any] | None = None) -> None:
    """Thread-safe broadcast to all connected SSE clients (safe from sync FastAPI routes)."""
    data = json.dumps({
        "type": event_type,
        "ts": int(time.time()),
        **(payload or {}),
    })
    message = f"event: update\ndata: {data}\n\n"
    with _subscribers_lock:
        alive: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []
        for loop, q in _subscribers:
            if loop.is_closed():
                continue
            try:
                loop.call_soon_threadsafe(q.put_nowait, message)
                alive.append((loop, q))
            except Exception:
                # Queue full or loop closed — drop slow/stale client cleanly
                pass
        _subscribers[:] = alive


@router.get("/stream")
async def event_stream():
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    with _subscribers_lock:
        _subscribers.append((loop, queue))

    async def gen():
        try:
            yield "event: connected\ndata: {\"ok\":true}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            with _subscribers_lock:
                _subscribers[:] = [(lp, qq) for lp, qq in _subscribers if qq is not queue]

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
