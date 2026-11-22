"""
Prompt-injection guard: a turn that has read outside text can't act freely (PLAN 4.13 #6).

The 9B can't reliably tell data from instructions. A fetched page with hidden text ("press Win+R and
type ..."), a screenshot, the clipboard or an uploaded file can all carry instructions, and the tools
that normally run without asking -- typing, key presses, file writes, the clipboard, long-term
memory -- would carry them out. So once a turn has brought outside text in, those tools need the
user's approval for the rest of the turn. Ordinary workspace reads don't taint (read-then-edit is the
common flow); files known to come from outside do: uploads, and files Jarvis wrote while tainted.

Voice mode's direct plans are built by code from the utterance, not chosen by the model, and call
the permission gate without a taint, so they are unaffected.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Optional

# tool -> how the approval card names the source
SOURCES: dict[str, str] = {
    "fetch_url": "a web page",
    "web_search": "web search results",
    "research": "web pages",
    "look_at_screen": "the screen",
    "get_clipboard": "the clipboard",
    "coding": "a coding site",
}
FILE_READS = frozenset({"read_file", "read_artifact"})
# Everything else is a sink: once a turn is tainted, any tool not listed here (including unknown
# and MCP tools) asks. Listed = pure reads, or controls that carry nothing out (audit F-004: a list
# of sinks missed execute_command, launch_app, artifacts, reminders and project state).
SAFE_WHEN_TAINTED = frozenset({
    "read_file", "list_directory", "find_files", "grep_in_files", "read_artifact",
    "web_search", "fetch_url", "research", "look_at_screen", "get_clipboard",
    "get_system_status", "list_processes", "git_status", "git_diff", "git_log", "recall",
    "set_volume", "set_mute", "media_control", "scroll", "focus_app", "enter_game_mode",
})
FILE_WRITES = frozenset({"write_file", "patch_file"})
# Tools that both read and write: only their writing actions are sinks (PLAN 4.16).
ACTION_SINKS: dict[str, frozenset[str]] = {
    "notes": frozenset({"add", "append"}),
    "tasks": frozenset({"add", "done", "reopen", "edit", "remove"}),
    "calendar": frozenset({"add", "move", "delete"}),
    "email": frozenset({"draft"}),
    "coding": frozenset({"schedule"}),
}


def is_sink(tool: str, args: dict[str, Any]) -> bool:
    if tool in ACTION_SINKS:
        return str((args or {}).get("action") or "list").strip().lower() in ACTION_SINKS[tool]
    if tool == "reminders":
        return str((args or {}).get("action") or "list").strip().lower() != "list"
    return tool not in SAFE_WHEN_TAINTED

_lock = threading.Lock()
_outside_files: dict[str, set[str]] = {}  # session -> resolved paths Jarvis wrote while tainted
_parked: dict[str, tuple[str, float]] = {}  # session -> (source, expiry) across an approval pause
PARK_SECONDS = 120.0  # a little over the 90 s approval window
PARK_MARGIN = 30.0


def park_seconds(ask_timeout: float) -> float:
    """How long a paused turn waits: as long as its approval stays valid (a phone's ask lasts 600 s;
    a 0 timeout never expires), plus a margin. A shorter park re-ran the turn untainted (audit F-005)."""
    return float("inf") if ask_timeout <= 0 else ask_timeout + PARK_MARGIN


def _resolve(path: str, workspace_path: Optional[str]) -> Optional[Path]:
    if not path:
        return None
    p = Path(str(path))
    try:
        return (p if p.is_absolute() else Path(workspace_path or ".") / p).resolve()
    except (OSError, ValueError):
        return None


def _is_upload(resolved: Path, workspace_path: Optional[str], project_id: Optional[str]) -> bool:
    if not project_id:
        return False
    try:
        from app.workspaces import attachments_dir

        root = attachments_dir(workspace_path, project_id).resolve()
    except Exception:
        return False
    return resolved == root or root in resolved.parents


# Mail is written by anyone (PLAN 4.16 phase D): reading it taints the turn; writing a draft doesn't.
EMAIL_READS = frozenset({"inbox", "search", "read"})


def source_of(tool: str, args: dict[str, Any], ctx: dict[str, Any]) -> Optional[str]:
    """What outside text this executed call brought in, or None."""
    if tool in SOURCES:
        return SOURCES[tool]
    if tool == "email":
        return "an email" if str((args or {}).get("action") or "inbox").strip().lower() in EMAIL_READS else None
    if tool in FILE_READS:
        resolved = _resolve(str(args.get("file_path") or args.get("name") or ""), ctx.get("workspace_path"))
        if resolved is None:
            return None
        if str(ctx.get("chat_mode") or "").upper() == "FREEFORM" and tool == "read_file":
            # The user's own folders hold downloads and mail attachments: anything could be in there.
            return "a file from your folders"
        if _is_upload(resolved, ctx.get("workspace_path"), ctx.get("project_id")):
            return "an uploaded file"
        with _lock:
            if str(resolved) in _outside_files.get(str(ctx.get("session_id") or ""), set()):
                return "a file written from outside content"
    return None


def note_write(tool: str, args: dict[str, Any], ctx: dict[str, Any], tainted_by: Optional[str]) -> None:
    """A file written during a tainted turn carries the outside text with it."""
    if not tainted_by or tool not in FILE_WRITES:
        return
    resolved = _resolve(str(args.get("file_path") or ""), ctx.get("workspace_path"))
    if resolved is not None:
        with _lock:
            _outside_files.setdefault(str(ctx.get("session_id") or ""), set()).add(str(resolved))


def park(session_id: str, tainted_by: Optional[str], seconds: Optional[float] = None) -> None:
    """A tainted turn paused for approval: the approval arrives as a new request (the client
    re-sends the message with the approved ids), and that continuation must stay tainted."""
    if tainted_by:
        with _lock:
            _parked[session_id] = (tainted_by, time.monotonic() + (PARK_SECONDS if seconds is None else seconds))


def resume(session_id: str) -> Optional[str]:
    """The parked taint for an approval continuation, consumed once; None when absent or stale."""
    with _lock:
        item = _parked.pop(session_id, None)
    if item and item[1] > time.monotonic():
        return item[0]
    return None


def forget(session_id: str) -> None:
    with _lock:
        _outside_files.pop(session_id, None)
        _parked.pop(session_id, None)
