"""Names for the open topic of the Freeform thread (PLAN 4.18), written by the model as it goes.

The user asked (2026-10-20) for topics to be named by the AI itself: first from the opening
exchange, then renamed as the conversation moves on, and finally from the summary. The last step
is the thread keeper's record (title + summary, written when the episode closes); this module does
the first two, in the background right after a reply:

* **after the topic's first reply** -- a name from the first exchange;
* **every ``RETITLE_EVERY`` user turns after that** -- a name for the whole topic so far.

The request keeps the turn's prompt prefix and appends the answer and a naming question. It shares
the chat's model slot, so it waits for a quiet window and yields when a chat request arrives.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

logger = logging.getLogger("jarvis.memory.thread_titles")

RETITLE_EVERY = 4     # user turns between renames of the open topic
TITLE_MAX_CHARS = 60
MIN_WORDS_TO_NAME = 4  # what the user has said in the topic before it gets a first name
TITLE_IDLE_SECONDS = 5.0

TITLE_ASK = (
    "(A note from the app, not the user: don't answer it as a message.) In 3-6 words, name what this "
    "topic of our conversation is about, e.g. 'GPU temps and Game mode'. Reply with the name only -- "
    "no quotes, no full stop, no tools."
)

_pending: dict[tuple[str, int], asyncio.Task] = {}
_running: set[asyncio.Task] = set()
_foreground_turns = 0
_last_turn_ended = 0.0


@asynccontextmanager
async def foreground_turn():
    global _foreground_turns, _last_turn_ended
    _foreground_turns += 1
    for request in tuple(_running):
        request.cancel()
    try:
        yield
    finally:
        _foreground_turns -= 1
        _last_turn_ended = time.monotonic()


def due(store: Any, session_id: str, episode_id: int) -> Optional[int]:
    """The message id a new name would reach to, when the open episode is due one; else None."""
    episode = next((e for e in store.list_episodes(session_id, limit=3) if e["id"] == episode_id), None)
    if episode is None or episode["record_status"] != "open":
        return None
    rows = store.get_message_rows(session_id, after_id=episode["start_after_message_id"])
    if not rows or not any(r["role"] == "assistant" and (r.get("content") or "").strip() for r in rows):
        return None
    last_id = rows[-1]["id"]
    if not episode.get("title"):
        # "hey jarvis" alone has nothing to name (Ornith called it "Good evening, sir" on the live
        # probe, 2026-10-20): wait for a real request.
        said = sum(len((r.get("content") or "").split()) for r in rows if r["role"] == "user")
        return last_id if said >= MIN_WORDS_TO_NAME else None
    since = episode.get("title_upto_message_id") or episode["start_after_message_id"]
    turns = sum(1 for r in rows if r["role"] == "user" and r["id"] > since)
    return last_id if turns >= RETITLE_EVERY else None


def clean_title(text: str) -> Optional[str]:
    """The model's reply as a title, or None when it isn't one (a sentence, an answer, empty)."""
    line = next((l for l in (text or "").strip().splitlines() if l.strip()), "")
    line = re.sub(r"^(?:title|name|topic)\s*:\s*", "", line.strip(), flags=re.IGNORECASE)
    line = line.strip(" \"'`*_#").rstrip(".!?;:,").strip()
    words = line.split()
    if not 1 <= len(words) <= 8 or len(line) > TITLE_MAX_CHARS:
        return None
    # Named after the app rather than the talk: "Freeform conversation, no project" (device 2026-10-20).
    if {w.strip(",.-:;").lower() for w in words} <= _GENERIC:
        return None
    return line[0].upper() + line[1:]


_GENERIC = {"freeform", "conversation", "chat", "topic", "new", "general", "no", "project", "discussion",
            "misc", "miscellaneous", "various", "casual", "talk", "and", "a", "the", "with", "jarvis",
            "assistant", "user", "greeting", "greetings", "small", "random", "day", "to", "daily", ""}


async def name_topic(provider: Any, model: str, messages: list[dict[str, Any]], answer: str,
                     tools: Optional[list[Any]], store: Any, session_id: str, episode_id: int,
                     upto_id: int) -> Optional[str]:
    """Asks for the name and stores it; returns it (None when the reply wasn't usable)."""
    try:
        response = await provider.chat(
            messages=messages + [{"role": "assistant", "content": answer}, {"role": "user", "content": TITLE_ASK}],
            model=model, tools=tools or None, temperature=0.2, thinking=False, timeout=60)
    except Exception as e:
        logger.info("Topic name request failed: %s", e)
        return None
    message = response.get("message") or {}
    if message.get("tool_calls"):
        return None
    title = clean_title(message.get("content") or "")
    if title is None:
        logger.info("Topic name unusable: %r", (message.get("content") or "")[:80])
        return None
    episode = next((e for e in store.list_episodes(session_id, limit=3) if e["id"] == episode_id), None)
    if episode is None or episode["record_status"] != "open":
        return None  # closed (its record names it now) or forgotten meanwhile
    store.update_episode(episode_id, title=title, title_upto_message_id=upto_id)
    logger.info("Thread topic %s named: %s", episode_id, title)
    return title


async def _name_when_idle(provider: Any, model: str, messages: list[dict[str, Any]], answer: str,
                         tools: Optional[list[Any]], store: Any, session_id: str, episode_id: int,
                         upto_id: int, can_use_model: Callable[[], bool]) -> None:
    queued_at = time.monotonic()
    while True:
        remaining = TITLE_IDLE_SECONDS - (time.monotonic() - max(queued_at, _last_turn_ended))
        if _foreground_turns or remaining > 0:
            await asyncio.sleep(0.25 if _foreground_turns else remaining)
            continue
        if not can_use_model() or due(store, session_id, episode_id) is None:
            return
        request = asyncio.create_task(name_topic(provider, model, messages, answer, tools, store, session_id,
                                                 episode_id, upto_id))
        _running.add(request)
        try:
            await request
            return
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            # The foreground turn canceled the model request. Keep the title queued.
        finally:
            _running.discard(request)


def schedule(provider: Any, model: str, messages: list[dict[str, Any]], answer: str,
             tools: Optional[list[Any]], store: Any, session_id: str, episode_id: int, *,
             can_use_model: Callable[[], bool]) -> bool:
    """Queue the newest context for naming the open episode after chat goes quiet."""
    upto = due(store, session_id, episode_id)
    if upto is None or not (answer or "").strip():
        return False
    key = (session_id, episode_id)
    if previous := _pending.get(key):
        previous.cancel()
    task = asyncio.create_task(_name_when_idle(provider, model, list(messages), answer, tools, store, session_id,
                                               episode_id, upto, can_use_model))
    _pending[key] = task

    def clear_pending(completed: asyncio.Task) -> None:
        if _pending.get(key) is completed:
            del _pending[key]

    task.add_done_callback(clear_pending)
    return True
