"""The user's calendar (PLAN 4.16 phase B): a local copy that works offline, synced two-way with
the primary Google Calendar when signed in (``app/google/calendar_sync.py``; Google is the master).

Events live in ``calendar.json`` beside the Google token (repo-root ``data/``), in local wall-clock
time: ``"2026-10-20T15:00"``, or a date for an all-day event (whose end is exclusive, as at Google).
A change made here is ``dirty`` (a delete leaves a ``deleted`` tombstone) until a sync has sent it,
so an event added offline goes up when Google is reachable again.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from app.google import auth

logger = logging.getLogger("jarvis.agent.tools.calendar")

LOCK = threading.RLock()  # the Google sync edits calendar.json under the same lock
_OFF_RECORD = "Not saved: this is an off-the-record conversation, and nothing from it is kept."
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_LIST_MAX = 25
_LOOKAHEAD_DAYS = 366 * 10  # how far "the next event" is looked for past an empty span


def store_path() -> Path:
    return auth.DATA_DIR / "calendar.json"


def load() -> dict[str, Any]:
    try:
        state = json.loads(store_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state.setdefault("events", [])
    return state


def save(state: dict[str, Any]) -> None:
    p = store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    payload = json.dumps(state, indent=1).encode("utf-8")
    tmp.write_bytes(payload)
    if tmp.read_bytes() != payload:
        raise OSError("Could not verify the calendar update.")
    tmp.replace(p)


def new_id(events: list[dict[str, Any]]) -> str:
    taken = {e.get("id") for e in events}
    while True:
        eid = "e" + uuid.uuid4().hex[:4]
        if eid not in taken:
            return eid


def _now() -> datetime:
    return datetime.now()


def _is_ephemeral(session_id: Optional[str]) -> bool:
    from app.agent.tools.memory import _is_ephemeral as check
    return check(session_id)


# --- times ------------------------------------------------------------------------------------

def is_all_day(ev: dict[str, Any]) -> bool:
    return "T" not in ev["start"]


def start_dt(ev: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(ev["start"])


def end_dt(ev: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(ev["end"])


def _stamp(at: datetime, all_day: bool) -> str:
    return f"{at:%Y-%m-%d}" if all_day else f"{at:%Y-%m-%dT%H:%M}"


def label(ev: dict[str, Any]) -> str:
    s, e = start_dt(ev), end_dt(ev)
    if is_all_day(ev):
        days = max(1, (e - s).days)
        span = f"{s:%a %d %b}, all day" + (f" ({days} days)" if days > 1 else "")
    elif e.date() != s.date():
        span = f"{s:%a %d %b %H:%M} - {e:%a %d %b %H:%M}"
    else:
        span = f"{s:%a %d %b %H:%M}-{e:%H:%M}"
    where = f" @ {ev['location']}" if ev.get("location") else ""
    moved = f" (moved from {ev['original_date']})" if ev.get("original_date") else ""
    return f"{ev['id']}: {span} {ev['title']}{where}{_again(ev)}{moved}"


def weekdays_of(ev: dict[str, Any]) -> list[int]:
    """A weekly series' days (0 = Monday); its start's weekday when none were given."""
    return sorted(set(ev.get("days") or [start_dt(ev).weekday()]))


def _again(ev: dict[str, Any]) -> str:
    if ev.get("repeat") == "yearly":
        return " (every year)"
    if ev.get("repeat") == "weekly":
        days = ", ".join(_WEEKDAYS[d][:3].title() for d in weekdays_of(ev))
        until = f" until {date.fromisoformat(ev['until']):%d %b %Y}" if ev.get("until") else ""
        return f" (every {days}{until})"
    return ""


def _occurrences(ev: dict[str, Any], lo: datetime, hi: datetime) -> list[dict[str, Any]]:
    """The event itself, or for a yearly one, each year's copy that overlaps [lo, hi). Copies keep
    the series' id, so an id from the agenda still names the series."""
    if ev.get("repeat") == "weekly":
        return _weekly(ev, lo, hi)
    if ev.get("repeat") != "yearly":
        return [ev]
    s, length = start_dt(ev), end_dt(ev) - start_dt(ev)
    out = []
    for year in range(lo.year, hi.year + 1):
        try:
            at = s.replace(year=year)
        except ValueError:  # 29 Feb in a year without one
            at = s.replace(year=year, day=28)
        if at < hi and at + length > lo:
            out.append({**ev, "start": _stamp(at, is_all_day(ev)), "end": _stamp(at + length, is_all_day(ev))})
    return out


def _weekly(ev: dict[str, Any], lo: datetime, hi: datetime) -> list[dict[str, Any]]:
    """A weekly series' copies that overlap [lo, hi): on its days, from its start, up to its ``until`` day (inclusive)."""
    s, length, all_day = start_dt(ev), end_dt(ev) - start_dt(ev), is_all_day(ev)
    days = set(weekdays_of(ev))
    edits = ev.get("occurrence_edits", {})
    day = max(s.date(), (lo - length).date())
    stop = hi.date()
    if ev.get("until"):
        stop = min(stop, date.fromisoformat(ev["until"]))
    out = []
    while day <= stop:
        if day.weekday() in days and day.isoformat() not in edits:
            at = datetime.combine(day, s.time())
            if at < hi and at + length > lo:
                out.append({**ev, "start": _stamp(at, all_day), "end": _stamp(at + length, all_day)})
        day += timedelta(days=1)
    starts = {copy["start"] for copy in out}
    for original_date, replacement in edits.items():
        if replacement is None or replacement in starts:
            continue
        at = datetime.fromisoformat(replacement)
        excluded = at.date().isoformat() in edits and weekly_start(ev, at.date()) == at
        if not excluded and at < hi and at + length > lo:
            out.append({**ev, "start": replacement, "end": _stamp(at + length, all_day),
                        "original_date": original_date})
            starts.add(replacement)
    return out


def weekly_start(ev: dict[str, Any], day: date) -> Optional[datetime]:
    start = start_dt(ev)
    if day < start.date() or day.weekday() not in weekdays_of(ev):
        return None
    if ev.get("until") and day.isoformat() > ev["until"]:
        return None
    return datetime.combine(day, start.time())


def next_occurrence(ev: dict[str, Any], now: datetime) -> Optional[dict[str, Any]]:
    """The event, or a series' next copy, that hasn't ended by ``now``; None when it is all in the past."""
    if not ev.get("repeat"):
        return ev if end_dt(ev) > now else None
    hits = _occurrences(ev, now, now + timedelta(days=_LOOKAHEAD_DAYS))
    return min(hits, key=start_dt) if hits else None


def _in_range(events: list[dict[str, Any]], lo: datetime, hi: datetime) -> list[dict[str, Any]]:
    return sorted((o for e in _live(events) for o in _occurrences(e, lo, hi) if start_dt(o) < hi and end_dt(o) > lo),
                  key=start_dt)


_DAY_RE = re.compile(r"\b(today|tonight|tomorrow|(?:next\s+)?(?:" + "|".join(_WEEKDAYS) + r")|\d{4}-\d{2}-\d{2})\b")


def _day(word: str, now: datetime) -> date:
    if word in ("today", "tonight"):
        return now.date()
    if word == "tomorrow":
        return now.date() + timedelta(days=1)
    wd = word.split()[-1]
    if wd in _WEEKDAYS:
        return now.date() + timedelta(days=(_WEEKDAYS.index(wd) - now.weekday()) % 7 or 7)
    return date.fromisoformat(word)


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_DAY_RE = re.compile(r"\b(" + "|".join(_MONTHS) + r")[a-z]*\.?\s+(\d{1,2})\b")
_DAY_MONTH_RE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r")[a-z]*\.?\b")


def _spell_date(text: str, now: datetime) -> str:
    """'sept 19' or '19 sep' -> '2026-09-19' in this year (a year-less date is this year's); an
    impossible one is left as it was, so the caller's error still names it."""
    def iso(month: str, day: str, original: str) -> str:
        try:
            return f"{date(now.year, _MONTHS.index(month) + 1, int(day)):%Y-%m-%d}"
        except ValueError:
            return original

    text = _MONTH_DAY_RE.sub(lambda m: iso(m.group(1), m.group(2), m.group(0)), text)
    return _DAY_MONTH_RE.sub(lambda m: iso(m.group(2), m.group(1), m.group(0)), text)


def _names_day(when: Any, now: datetime) -> bool:
    """True when ``when`` names a day ('friday', 'tomorrow', '2026-10-20', 'oct 20'), not only a time ('11am')."""
    text = " ".join(str(when or "").lower().replace(",", " ").split())
    return bool(_DAY_RE.search(_spell_date(text, now)))


def parse_when(when: str, now: Optional[datetime] = None) -> tuple[Optional[datetime], bool, str]:
    """(start, all_day, error). "tomorrow 3pm", "3pm on friday", "2026-10-20 15:00", "in 2 hours";
    a day alone ("friday", "2026-10-20", "sept 19") is an all-day event."""
    from app.agent.tools.reminders import parse_when as clock

    now = now or _now()
    text = " ".join(str(when or "").lower().replace(",", " ").split())
    text = re.sub(r"(\d{4}-\d{2}-\d{2})t(?=\d)", r"\1 ", text)
    text = _spell_date(text, now)
    bad = (None, False, f"Error: couldn't read the time '{when}'. Use e.g. 'tomorrow 3pm', 'friday 10:00', "
                        "'2026-10-20 15:00', or a day alone for all day.")
    if not text:
        return None, False, "Error: when? Give a day and time, e.g. 'tomorrow 3pm'."
    day, rest = None, text
    m = _DAY_RE.search(text)
    if m:
        try:
            day = _day(m.group(1), now)
        except ValueError:
            return bad
        rest = text[:m.start()] + " " + text[m.end():]
    rest = " ".join(re.sub(r"\b(?:on|at|from|this|coming)\b", " ", rest).split())
    if not rest:
        return (datetime.combine(day, datetime.min.time()), True, "") if day else bad
    at = clock(rest, datetime.combine(day, datetime.min.time()) if day else now)
    if at is None or (day is not None and at.date() != day):
        return bad
    return at.replace(second=0, microsecond=0), False, ""


_DURATION_RE = re.compile(r"(?:(\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*(?:(\d+)\s*m(?:in(?:ute)?s?)?)?")


def parse_duration(text: str) -> tuple[Optional[timedelta], str]:
    """'1h', '30m', '1h30m', '90 minutes', '2 hours'; '' = None (the caller's default)."""
    t = " ".join(str(text or "").lower().replace("half an hour", "30m").replace("an hour", "1h").split())
    if not t:
        return None, ""
    if t.isdigit():
        t += "m"
    m = _DURATION_RE.fullmatch(t)
    if not m or not (m.group(1) or m.group(2)):
        return None, f"Error: couldn't read the duration '{text}'. Use e.g. '1h', '30m' or '1h30m'."
    span = timedelta(hours=float(m.group(1) or 0), minutes=int(m.group(2) or 0))
    return (span, "") if span > timedelta(0) else (None, "Error: the duration must be longer than zero.")


_SPAN_RE = re.compile(r"next (\d{1,3}) (day|week|month)s?")


def _agenda_range(when: str, now: datetime) -> tuple[Optional[datetime], int, str]:
    # Device 2026-10-19: "check for the whole year" became when='this week' -- longer spans are read here.
    t = " ".join(re.sub(r"\b(?:for|the|whole|entire|rest of|of|all)\b", " ", str(when or "").lower()).split())
    today = datetime.combine(now.date(), datetime.min.time())
    if t in ("", "week", "this week", "upcoming", "coming up", "soon", "next few days"):
        return today, 7, ""
    if t == "next week":
        return today + timedelta(days=7 - now.weekday()), 7, ""
    if t in ("month", "this month", "next month"):
        return today, 31, ""
    if t in ("year", "this year", "next year", "everything", "anything"):
        return today, 365, ""
    m = _SPAN_RE.fullmatch(t)
    if m:
        return today, min(365, int(m.group(1)) * {"day": 1, "week": 7, "month": 31}[m.group(2)]), ""
    at, _, err = parse_when(t, now)
    if at is None:
        return None, 0, (f"Error: couldn't read '{when}' for the agenda. Use 'today', 'tomorrow', a weekday, "
                         "'2026-10-20', 'this week', 'this month' or 'this year'.")
    return datetime.combine(at.date(), datetime.min.time()), 1, ""


# --- finding events ---------------------------------------------------------------------------

def _live(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if not e.get("deleted")]


def _words_hit(ev: dict[str, Any], key: str) -> bool:
    hay = f"{ev['title']} {ev.get('location', '')}".lower()
    words = re.findall(r"\w+", key)
    return key in hay or bool(words) and all(w in hay for w in words)


def _match(events: list[dict[str, Any]], key: str, now: datetime) -> tuple[Optional[dict[str, Any]], str]:
    """An event by id, else by words of its title -- upcoming ones first; one match or an error."""
    k = " ".join(str(key or "").split()).lower()
    if not k:
        return None, "Error: which event? Give event (its id from the agenda, or some of its words)."
    live = _live(events)
    by_id = [e for e in live if e["id"].lower() == k]
    if len(by_id) == 1:
        return by_id[0], ""
    for pool in ([e for e in live if next_occurrence(e, now)], live):
        hits = [e for e in pool if _words_hit(e, k)]
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            hits.sort(key=start_dt)
            return None, "Error: several events match: " + "; ".join(label(e) for e in hits[:6]) + ". Use the id."
    return None, f"Error: no event matches '{key}'. calendar(action='agenda') or action='find' shows them with ids."


# --- the tool ---------------------------------------------------------------------------------

def resolve_action(action: Any, title: Any = "", when: Any = "", event: Any = "") -> str:
    """The action a call means. With none given, a title and a time (and no event) is an add: on
    2026-10-29 (real-chat eval, case 2) such a call fell to the agenda, cost the turn a round and one
    birthday was never added. Shared with the claim check, which must count that call as a change."""
    act = str(action or "").strip().lower()
    if act:
        return act
    if str(title or "").strip() and str(when or "").strip() and not str(event or "").strip():
        return "add"
    return "agenda"


# What comes back every year: a title like this with no repeat given is added yearly (eval 2026-10-29,
# case 2: five birthdays went in as one-off 09:00 meetings, three of them already past).
_YEARLY_TITLE = re.compile(r"\b(?:birthdays?|b'?day|anniversar(?:y|ies))\b", re.IGNORECASE)
_NEEDS_TIME = "Error: a timed duration needs a start time. Include it in when (e.g. 'Monday 10am') or omit duration for an all-day event."
_CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?"
_RANGE = re.compile(r"(?<![\d-])" + _CLOCK + r"\s*(?:to|[-–—])\s*" + _CLOCK + r"\b(?!-)", re.I)


def requested_clock_ranges(request: str) -> list[tuple[int, int, int]]:
    """Source offset, start minute and duration for each explicit clock range."""
    ranges = []
    for m in _RANGE.finditer(request.lower()):
        h1, m1, ap1, h2, m2, ap2 = m.groups()
        if not (ap1 or ap2 or (m1 and m2)):
            continue
        start = int(h1) * 60 + int(m1 or 0)
        end = int(h2) * 60 + int(m2 or 0)
        if ap2:
            end = end % 720 + (720 if ap2 == "pm" else 0)
        if ap1:
            start = start % 720 + (720 if ap1 == "pm" else 0)
        elif ap2 and int(h1) <= 12:
            start = (end - (end - start) % 720) % 1440
        ranges.append((m.start(), start, (end - start) % 1440))
    return ranges


def _time_mismatch(request: str, title: str, at: datetime, all_day: bool, length: timedelta) -> str:
    """Check explicit clock ranges, including '10 to 11am, ... 2 to 3:30pm' in a timetable."""
    if not request or re.search(r"\ball[ -]day\b", request, re.I):
        return ""
    clocks = re.findall(r"\b(?:\d{1,2}:\d{2}(?:\s*(?:am|pm))?|\d{1,2}\s*(?:am|pm))\b", request, re.I)
    duration = re.findall(r"\bfor (\d+\s*(?:h(?:ours?|rs?)?|m(?:inutes?|ins?)?))\b", request, re.I)
    if all_day and (clocks or duration):
        return "Error: the request includes a time. Include the start time in when and the length in duration."
    if len(duration) == 1 and len(clocks) <= 1 and parse_duration(duration[0])[0] != length:
        return f"Error: use the requested duration {duration[0]}."
    if re.search(r"\b(?:move|reschedule|shift|change)\b.*?\bfrom\b", request, re.I):
        return ""  # "move it from 10am to 11am" names the old and new times
    ranges = requested_clock_ranges(request)
    if len(ranges) > 1:
        pos = request.casefold().find(title.casefold())
        if pos < 0 and requested_clock_ranges(title):
            # A generated schedule suffix can hide the subject and even contradict the event.
            return "Error: use only the subject as title. Put the time in when, duration and repeat."
        if pos < 0:
            return ""
        ranges = [r for r in ranges if r[0] >= pos]
    if ranges:
        _, start, minutes = ranges[0]
        if minutes and (all_day or at.hour * 60 + at.minute != start or length != timedelta(minutes=minutes)):
            return f"Error: use the requested start time {start // 60:02}:{start % 60:02} and duration {minutes}m for {title}."
    elif len(clocks) == 1:
        clock, _, err = parse_when(clocks[0], at)
        if not err and clock.time() != at.time():
            return f"Error: use the requested time {clocks[0]}."
    return ""


def calendar(action: str = "", title: str = "", when: str = "", duration: str = "", event: str = "",
             repeat: str = "", session_id: Optional[str] = None, occurrence: str = "", user_message: str = "") -> str:
    """
    Calendar agenda and events, synced with Google.

    Args:
        action: agenda, find, add, move or delete.
        title: What the event is (add), or its new name (move).
        when: When (add, move): 'tomorrow 3pm', 'friday 10:00', '2026-10-20 15:00'; a day alone = all day, e.g. '2026-09-19' or 'sept 19'. For agenda: 'today', 'tomorrow', 'friday', 'this week', 'this month' or 'this year'.
        duration: How long (add, move): '1h', '30m', '1h30m'. Default 1 hour.
        event: Which event (move, delete): its id from the agenda, or some of its words. For find: the words to look for.
        repeat: 'yearly' (add) for a birthday or anniversary; 'weekly' with days and an end for a class or timetable
            ('weekly mon wed until 2026-12-20'); empty = once.
        occurrence: Original date for moving or deleting just one weekly class. Omit for the series.
    """
    act = resolve_action(action, title, when, event)
    if act not in ("agenda", "find", "add", "move", "delete"):
        return "Error: action must be agenda, find, add, move or delete."
    from app.google.calendar_sync import maybe_sync, sync_soon

    maybe_sync()  # Google's side first, when signed in (at most once a minute; never raises)
    occurrence = str(occurrence or "").strip()
    if occurrence and act not in ("move", "delete"):
        return "Error: occurrence is only for move or delete."
    out = _calendar(act, title, when, duration, event, repeat, session_id, occurrence, user_message)
    if act in ("add", "move", "delete") and not out.startswith(("Error", "Not saved", "Already")):
        sync_soon()  # and this change to Google, in the background
    return out


_YEARLY_WORDS = frozenset({"yearly", "every year", "annually", "year"})
_DAY_WORD = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)(?:day|s|days|nesday|rsday|sday|urday|rs|r|n)?s?\b")
_DAY_RANGE = re.compile(_DAY_WORD.pattern + r"\s*(?:to|-|–|through|thru)\s*" + _DAY_WORD.pattern)
_REPEAT_FILLER = re.compile(r"\b(?:weekly|every|each|week|on|and|at|the|class(?:es)?)\b|&")
_REPEAT_HELP = ("repeat must be 'yearly', 'weekly' (optionally with days and an end, e.g. 'weekly mon wed fri until "
                "2026-12-20'), or empty")


def parse_repeat(text: Any, now: datetime) -> tuple[str, list[int], str, str]:
    """(kind: '' | 'yearly' | 'weekly', weekdays (0 = Monday; [] = the start's), until 'YYYY-MM-DD' or '', error).
    'weekly', 'every monday and wednesday', 'mon wed fri until 2026-12-20', 'weekdays', 'daily until dec 20'."""
    t = " ".join(str(text or "").lower().replace(",", " ").split())
    if t in ("", "none", "once", "no", "never"):
        return "", [], "", ""
    if t in _YEARLY_WORDS:
        return "yearly", [], "", ""
    if re.search(r"\bmonth", t):
        return "", [], "", f"Error: monthly repeats aren't supported; {_REPEAT_HELP}."
    def span(m: re.Match) -> str:   # 'mon to fri' / 'mon-fri' -> 'mon tue wed thu fri' (wrapping: 'fri to mon')
        a, b = (next(i for i, w in enumerate(_WEEKDAYS) if w.startswith(g)) for g in m.groups())
        return " ".join(_WEEKDAYS[(a + k) % 7][:3] for k in range((b - a) % 7 + 1))
    t = _DAY_RANGE.sub(span, t)
    until = ""
    m = re.search(r"\b(?:until|till|through|thru)\s+(.+)$", t)
    if m:
        raw = _spell_date(m.group(1).strip(), now)
        try:
            until = date.fromisoformat(raw).isoformat()
        except ValueError:
            return "", [], "", f"Error: couldn't read the end date '{m.group(1)}'; give it like 'until 2026-12-20'."
        t = t[:m.start()].strip()
    days: set[int] = set()
    if re.search(r"\b(?:daily|every day|everyday)\b", t):
        days.update(range(7))
        t = re.sub(r"\b(?:daily|every day|everyday)\b", " ", t)
    if re.search(r"\bweekdays?\b", t):
        days.update(range(5))
        t = re.sub(r"\bweekdays?\b", " ", t)
    if re.search(r"\bweekends?\b", t):
        days.update((5, 6))
        t = re.sub(r"\bweekends?\b", " ", t)
    days.update(_WEEKDAYS.index(next(w for w in _WEEKDAYS if w.startswith(d))) for d in _DAY_WORD.findall(t))
    weekly_word = bool(re.search(r"\b(?:weekly|every|each|week)\b", t))
    rest = _REPEAT_FILLER.sub(" ", _DAY_WORD.sub(" ", t)).strip()
    if rest or not (days or weekly_word):
        return "", [], "", f"Error: {_REPEAT_HELP}, not '{text}'."
    return "weekly", sorted(days), until, ""


def _edit_occurrence(ev: dict[str, Any], act: str, original: str, when: str, now: datetime) -> str:
    if ev.get("repeat") != "weekly":
        return "Error: occurrence edits require a weekly series created in Jarvis."
    try:
        day = date.fromisoformat(original)
        if day.isoformat() != original:
            raise ValueError
    except ValueError:
        return "Error: use the class's original date in YYYY-MM-DD format."
    edits = ev.get("occurrence_edits", {})
    start = weekly_start(ev, day)
    if start is None and original not in edits:
        return f"Error: '{ev['title']}' has no scheduled occurrence on {original}."
    at, replacement = None, None
    if act == "move":
        at, date_only, err = parse_when(when, now)
        if err:
            return err
        current = datetime.fromisoformat(edits[original]) if edits.get(original) else start
        current = current or datetime.combine(day, start_dt(ev).time())
        if date_only:
            at = datetime.combine(at.date(), current.time())
        elif is_all_day(ev):
            return "Error: use a date for an all-day occurrence."
        elif not _names_day(when, now):
            at = datetime.combine(current.date(), at.time())
        replacement = _stamp(at, is_all_day(ev))
        if at != start and (weekly_start(ev, at.date()) == at or any(
                stamp == replacement for source, stamp in edits.items() if source != original)):
            return f"Error: '{ev['title']}' already has another scheduled occurrence at {replacement}."
    restores_original = at is not None and at == start
    if original in edits:
        if edits[original] == replacement:
            return f"Already set for '{ev['title']}' on {original}."
    elif restores_original:
        return f"Already set for '{ev['title']}' on {original}."
    edits = dict(edits)
    if restores_original:
        edits.pop(original)
    else:
        edits[original] = replacement
    ev.update(occurrence_edits=edits, occurrences_dirty=True, dirty=True, updated=time.time())
    if replacement is not None:
        return f"Moved: '{ev['title']}' on {original} to {replacement} (one occurrence)."
    return f"Deleted: '{ev['title']}' on {original} (one occurrence)."


def _calendar(act: str, title: str, when: str, duration: str, event: str, repeat: str,
              session_id: Optional[str], occurrence: str, user_message: str) -> str:
    now = _now()
    with LOCK:
        state = load()
        events: list[dict[str, Any]] = state["events"]
        key = " ".join(str(event or title or "").split()).lower()
        if act == "find" and (not key and str(when or "").strip() or key and _agenda_range(key, now)[0]):
            # find(when='tomorrow') or find(event='tomorrow') (eval 2026-10-19): the agenda for that day
            act, when = "agenda", when if str(when or "").strip() else key
        if act == "agenda":
            start, days, err = _agenda_range(when, now)
            if err:
                return err
            end = start + timedelta(days=days)
            hits = _in_range(events, start, end)
            fmt = "%a %d %b %Y" if days > 31 else "%a %d %b"
            span = f"{start:%a %d %b}" if days == 1 else f"{start:{fmt}} - {end - timedelta(days=1):{fmt}}"
            if not hits:
                # Device 2026-10-19: after "nothing this week" the model said birthdays weren't stored at all.
                later = _in_range(events, end, end + timedelta(days=_LOOKAHEAD_DAYS))
                return f"Nothing on the calendar for {span}." + (f" The next event is {label(later[0])}." if later else "")
            more = f"\n(and {len(hits) - _LIST_MAX} more)" if len(hits) > _LIST_MAX else ""
            return f"{span}:\n" + "\n".join(f"- {label(e)}" for e in hits[:_LIST_MAX]) + more
        if act == "find":
            if not key:
                return "Error: find needs event (the words to look for)."
            hits = [e for e in _live(events) if _words_hit(e, key)]
            if not hits:
                return f"No event matches '{key}'."
            upcoming = sorted((o for o in (next_occurrence(e, now) for e in hits) if o), key=start_dt)
            past = sorted((e for e in hits if next_occurrence(e, now) is None), key=start_dt, reverse=True)
            lines = [f"- {label(e)}" for e in upcoming[:10]] + [f"- {label(e)} (past)" for e in past[:5]]
            return f"{len(hits)} found:\n" + "\n".join(lines)

        if _is_ephemeral(session_id):
            return _OFF_RECORD
        if act == "add":
            name = " ".join(str(title or "").split())
            if not name:
                return "Error: add needs the event's title."
            at, all_day, err = parse_when(when, now)
            if err:
                return err
            if all_day and re.fullmatch(r"all[- ]day", str(duration).strip(), re.I):
                duration = ""
            span, err = parse_duration(duration)
            if err:
                return err
            if all_day and span:
                return _NEEDS_TIME
            kind, days, until, err = parse_repeat(repeat, now)
            if err:
                return err
            if kind == "weekly" and days and at.weekday() not in days:  # 'from monday' with days tue/thu: the first class day
                at += timedelta(days=min((d - at.weekday()) % 7 for d in days))
            if until and until < f"{at:%Y-%m-%d}":
                return f"Error: the repeat ends ({until}) before the first time ({at:%Y-%m-%d})."
            end = at + (timedelta(days=1) if all_day else span or timedelta(hours=1))
            if err := _time_mismatch(user_message, name, at, all_day, end - at):
                return err
            ev = {"id": new_id(events), "title": name, "start": _stamp(at, all_day), "end": _stamp(end, all_day),
                  "location": "", "gid": "", "dirty": True, "updated": time.time()}
            if kind == "yearly" or (not kind and not str(repeat or "").strip() and _YEARLY_TITLE.search(name)):
                ev["repeat"] = "yearly"
            elif kind == "weekly":
                ev["repeat"], ev["days"] = "weekly", days or [at.weekday()]
                if until:
                    ev["until"] = until
            dup = next((e for e in _live(events) if e["title"].lower() == name.lower() and e["start"] == ev["start"]), None)
            if dup is not None:
                if ((span and dup["end"] != ev["end"]) or
                        (kind and any(dup.get(k) != ev.get(k) for k in ("days", "repeat", "until")))):
                    return f"Error: {label(dup)} already starts then with different timing or recurrence. No change made."
                return f"Already on the calendar: {label(dup)}."
            events.append(ev)
            save(state)
            past = " (That time has already passed.)" if not all_day and at < now and not ev.get("repeat") else ""
            return f"Added {label(ev)}.{past}"

        ev, err = _match(events, event, now)
        if ev is None:
            return err
        if occurrence:
            if title or duration or repeat:
                return "Error: a single occurrence can only be rescheduled or cancelled."
            out = _edit_occurrence(ev, act, occurrence, when, now)
            if not out.startswith(("Error", "Already")):
                save(state)
            return out
        if act == "delete":
            if ev.get("gid"):
                ev.update(deleted=True, dirty=True, updated=time.time())
            else:
                events.remove(ev)
            save(state)
            return f"Deleted: {label(ev)}."
        # move
        span, err = parse_duration(duration)
        if err:
            return err
        if not str(when or "").strip() and span is None and not str(title or "").strip():
            return "Error: move needs when (the new time), duration or a new title."
        old_start, old_len, was_all_day = start_dt(ev), end_dt(ev) - start_dt(ev), is_all_day(ev)
        at, all_day = old_start, was_all_day
        if str(when or "").strip():
            at, all_day, err = parse_when(when, now)
            if err:
                return err
            if ev.get("repeat") == "weekly":
                days = weekdays_of(ev)
                if not _names_day(when, now) or at.weekday() in days:
                    # 'move DBMS to 11am' (or to 11 on one of its days): a new time for every class, same days and first date
                    at = datetime.combine(old_start.date(), at.time())
                elif len(days) > 1:
                    names = ", ".join(_WEEKDAYS[d][:3].title() for d in days)
                    return (f"Error: '{ev['title']}' repeats on {names}, so it isn't clear which day moves. Delete it and add "
                            "it again with the new days (repeat='weekly ...').")
        if all_day:
            if span:
                return _NEEDS_TIME
            length = old_len if was_all_day else timedelta(days=1)
        else:
            length = span or (old_len if not was_all_day else timedelta(hours=1))
        if err := _time_mismatch(user_message, ev["title"], at, all_day, length):
            return err
        if all_day != was_all_day and ev.get("occurrence_edits"):
            return "Error: keep the series timed or all-day while it has individual occurrence edits."
        if ev.get("repeat") == "weekly" and at.weekday() not in weekdays_of(ev):
            ev["days"] = [at.weekday()]  # a one-day class moved to another weekday (several days were refused above)
        ev.update(start=_stamp(at, all_day), end=_stamp(at + length, all_day), dirty=True, updated=time.time())
        if str(title or "").strip():
            ev["title"] = " ".join(str(title).split())
        save(state)
        return f"Moved: {label(ev)}."


def upcoming(within: timedelta, now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """Timed events starting from now to now + within (for the "X in 10 minutes" nudge)."""
    now = now or _now()
    with LOCK:
        events = load()["events"]
    hi = now + within
    return [e for e in _in_range(events, now, hi + timedelta(minutes=1))
            if not is_all_day(e) and now <= start_dt(e) <= hi]   # a weekly class or a yearly event: this time's copy
