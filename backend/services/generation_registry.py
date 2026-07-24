"""In-memory pub/sub buffer decoupling generation from any one SSE connection.

A generation runs as a detached asyncio.Task (started by the route handler,
never awaited there -- see chat.py's POST /api/chat) that calls publish() as
it produces (event_name, data) pairs, the same shape rag_service.stream_answer
used to yield directly to an HTTP response. Any number of SSE connections --
the original, or a later reconnect after a page reload/tab close -- can
subscribe(): each replays everything published so far, then keeps receiving
new events live until the generation finishes.

Process-lifetime only: this registry (and the detached tasks it keeps alive
via a strong reference -- asyncio.Task without one can be GC'd mid-run) is
lost on a backend restart. Final content is always persisted to the DB
regardless of whether anyone was subscribed, so nothing is lost on the
client side; surviving an actual backend crash/restart mid-generation is out
of scope, on purpose -- that would need a persistent job queue, out of
proportion to this project.
"""
import asyncio
from dataclasses import dataclass, field
from typing import AsyncIterator

# How long a finished session's replay buffer stays available for a late reconnect
# before being dropped -- bounds memory without cutting off a realistic reconnect window.
CLEANUP_DELAY_SECONDS = 300


@dataclass
class GenerationSession:
    message_id: str
    chunks: list[tuple[str, str]] = field(default_factory=list)
    done: bool = False
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    task: "asyncio.Task | None" = None


_sessions: dict[str, GenerationSession] = {}


def create_session(message_id: str) -> GenerationSession:
    session = GenerationSession(message_id=message_id)
    _sessions[message_id] = session
    return session


def set_task(message_id: str, task: "asyncio.Task") -> None:
    session = _sessions.get(message_id)
    if session is not None:
        session.task = task


def cancel(message_id: str) -> bool:
    """Requests cancellation of a still-running generation. The task's own
    finally block (see rag_service.run_generation) persists whatever content
    had been generated so far and calls mark_done(), which is what actually
    unblocks any subscriber -- this function just requests it."""
    session = _sessions.get(message_id)
    if session is None or session.task is None or session.task.done():
        return False
    session.task.cancel()
    return True


def publish(message_id: str, event_name: str, data: str) -> None:
    session = _sessions.get(message_id)
    if session is None:
        return
    session.chunks.append((event_name, data))
    for queue in session.subscribers:
        queue.put_nowait((event_name, data))


async def _drop_session_later(message_id: str) -> None:
    await asyncio.sleep(CLEANUP_DELAY_SECONDS)
    _sessions.pop(message_id, None)


def mark_done(message_id: str) -> None:
    session = _sessions.get(message_id)
    if session is None:
        return
    session.done = True
    for queue in session.subscribers:
        queue.put_nowait(None)  # sentinel: wakes up any subscriber still waiting
    asyncio.create_task(_drop_session_later(message_id))


async def subscribe(message_id: str) -> AsyncIterator[tuple[str, str]]:
    """None if there's no in-memory session at all (never started this process,
    or already cleaned up) -- caller falls back to whatever's persisted in the DB."""
    session = _sessions.get(message_id)
    if session is None:
        return

    for chunk in session.chunks:
        yield chunk
    if session.done:
        return

    queue: asyncio.Queue = asyncio.Queue()
    session.subscribers.append(queue)
    try:
        while True:
            item = await queue.get()
            if item is None:  # sentinel from mark_done
                break
            yield item
    finally:
        session.subscribers.remove(queue)


def has_session(message_id: str) -> bool:
    return message_id in _sessions
