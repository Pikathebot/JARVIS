"""
The PROJECT.md safety net, the ``memory_capture`` pattern for ``project_state``. When a project
chat's message settles something ("we have decided...", "settled on", "the plan is") or orders the
work ("first X, next Y"), and the turn ended without a ``project_state`` call, one short side
request makes the model decide: ``project_state`` (one call per change) or ``nothing_to_record``,
with ``tool_choice=required``. If the turn updated work but missed an explicit decision,
only the decision can be added.

Why: on 2026-10-25 the user said "first we will look into orver's lore next we will look into the
battle system we have also decided that songs carry both the cutscene and the story". Ornith's
thinking planned "update the project state ... note the plan order", read the design document
first, and answered about the lore without ever coming back to it -- twice.

It sees the message and PROJECT.md as it is now, so it can tick an open Next item instead of
adding a twin; ``project_state`` refuses exact repeats itself.
"""
import asyncio
import logging
import re
from typing import Any, Optional

from app.agent.tools.project_state import project_state
from app.agent.tools.registry import execute_tool

logger = logging.getLogger("jarvis.agent.project_capture")

MAX_EDITS = 4

# Selects messages to ask about; the model still decides and words each line.
_DECISION_CUE_RE = re.compile(
    r"\b(?:(?:we|i)(?:'ve| have| had)?(?: also| now| just)? (?:decided|agreed|settled|chose|picked)|"
    r"decided (?:to|that|on)|settled on|let'?s go with|we(?:'ll| will)? go with)\b", re.IGNORECASE,
)
_PROJECT_CUE_RE = re.compile(
    r"\b(?:the plan is|first (?:we|i|let'?s)\b.{0,160}\b(?:then|next|after that|afterwards)|"
    r"(?:we|i)(?:'re| are| am|'m) (?:now )?(?:working on|moving on to|starting on)|"
    r"(?:we|i)(?:'ve| have)? (?:finished|completed|wrapped up)|(?:is|are) (?:done|finished) now)\b",
    re.IGNORECASE | re.DOTALL,
)

NOTHING_TO_RECORD = {
    "type": "function",
    "function": {
        "name": "nothing_to_record",
        "description": "The message changes nothing in the project's state.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

_SYSTEM = (
    "You keep this project's PROJECT.md current. Read the user's message below and record what it changes, "
    "one project_state call per change: add_decision for something settled (with the reason if given), "
    "add_next for each step of work they lined up, in their order, set_now for what they are working on now, "
    "tick when a listed Next step got done (quote it), add_done for finished work not in Next. Each text is "
    "one plain line that makes sense later. Skip what PROJECT.md already says. If the message changes "
    "nothing, call nothing_to_record."
)


_ORDERED_PLAN = re.compile(
    r"first[, ]+we(?: will|'ll) (?P<first>[^.!?;\n]{1,160}?)[,.;]?\s+"
    r"(?:then|next)[, ]+we(?: will|'ll) (?P<second>[^.!?;\n]{1,160}?)[,.;]?\s+"
    r"(?:and )?we(?: have|'ve)? (?:also )?decided that (?P<decision>[^.!?;\n]{1,190})\.?",
    re.I,
)


def ordered_plan(message: str) -> list[dict[str, str]]:
    """Only transcribe unambiguous, self-contained work plans. Leave discussion to the model."""
    match = _ORDERED_PLAN.fullmatch(message.strip())
    if not match or re.search(
        r"\b(?:if|unless|maybe|instead|might|could|please|don't|do not|forget|ignore|"
        r"hypothetically|example|but|without saving|no need to|never|can you)\b|[\"“”<>\x60]", message, re.I
    ):
        return []
    first, second, decision = (v.strip(" ,") for v in match.groups())
    if not first or not second or not decision or first.casefold() == second.casefold():
        return []
    return [{"action": "add_next", "text": first}, {"action": "add_next", "text": second},
            {"action": "add_decision", "text": decision}]


def project_cue(user_message: str, actions: set[str] | None = None) -> bool:
    """True when the message reads like it settles or orders the project's work."""
    if actions and "add_decision" in actions:
        return False
    return bool(_DECISION_CUE_RE.search(user_message or "") or
                (not actions and _PROJECT_CUE_RE.search(user_message or "")))


async def capture_project_state(
    provider: Any,
    model: str,
    user_message: str,
    tool_context: dict[str, Any],
    current_state: str = "",
    *, decision_only: bool = False,
) -> list[str]:
    """Ask the model to record or skip; returns the ``project_state`` results (empty when it
    skipped or anything failed -- a missed line is not worth an error)."""
    if not tool_context.get("project_id"):
        return []
    state = (current_state or "").strip() or "(empty)"
    messages = [
        {"role": "system", "content": (
            "Record only the user's explicit decision with project_state add_decision, even if mentioned "
            "in Next or Now. If already in Decisions or nothing was settled, call nothing_to_record."
            if decision_only else _SYSTEM)},
        {"role": "user", "content": f"PROJECT.md now:\n{state}\n\nUser's message:\n{user_message}"},
    ]
    results: list[str] = []
    # One change per request: llama-server returns a single call here, and on 2026-10-25 the
    # capture set Now and dropped the plan's next step and the decision. Each result goes back
    # until the model says nothing is left.
    for _ in range(MAX_EDITS):
        try:
            response = await provider.chat(
                messages=messages, model=model, tools=[project_state, NOTHING_TO_RECORD],
                temperature=0.2, thinking=False, tool_choice="required", timeout=60,
            )
        except Exception as e:
            logger.warning("PROJECT.md capture request failed: %s", e)
            break
        calls = [c for c in (response.get("message") or {}).get("tool_calls") or []
                 if (c.get("function") or {}).get("name") == "project_state"]
        if not calls:
            break
        call = calls[0]
        args = (call.get("function") or {}).get("arguments") or {}
        if not isinstance(args, dict) or (decision_only and args.get("action") != "add_decision"):
            break
        result = await asyncio.to_thread(execute_tool, "project_state", args, tool_context)
        logger.info("PROJECT.md capture: %s (%s %r)", result, args.get("action"), args.get("text"))
        results.append(result)
        messages += [
            {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": call.get("id") or "c", "name": "project_state",
             "content": f"{result} Record the next change from the message, or call nothing_to_record if none is left."},
        ]
    if not results:
        logger.info("PROJECT.md capture: nothing to record in %r", user_message[:80])
    return results
