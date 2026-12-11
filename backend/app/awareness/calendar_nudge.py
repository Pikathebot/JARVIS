"""'Dentist in 10 minutes' (PLAN 4.16 phase B): a timed calendar event about to start is announced
once through the awareness channel, the way a reminder is (shown and spoken by the client, and a
Windows toast when Jarvis isn't in front). A moved event is announced again for its new time."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from app.awareness.observations import Observation, Severity

logger = logging.getLogger("jarvis.awareness.calendar")

LEAD = timedelta(minutes=10)
_announced: dict[tuple[str, str], str] = {}  # event id and series occurrence -> last announced start


def nudge_once(monitor: Any, now: Optional[datetime] = None) -> list[Observation]:
    from app.agent.tools import calendar_events as ce
    from app.routines.scheduler import _toast_unless_jarvis_in_front

    now = now or datetime.now()
    minute = now.isoformat(timespec="minutes")
    for key, start in list(_announced.items()):
        if key[1] and start < minute:
            del _announced[key]
    out = []
    for ev in ce.upcoming(LEAD, now):
        occurrence = ev.get("original_date", ev["start"][:10]) if ev.get("repeat") == "weekly" else ""
        key = (ev["id"], occurrence)
        if _announced.get(key) == ev["start"]:
            continue
        _announced[key] = ev["start"]
        mins = max(1, round((ce.start_dt(ev) - now).total_seconds() / 60))
        where = f", at {ev['location']}" if ev.get("location") else ""
        text = f"{ev['title']} in {mins} minute{'s' if mins != 1 else ''}{where}."
        out.append(monitor.emit(Observation(
            kind=f"calendar:{ev['id']}", severity=Severity.INFO, title=ev["title"], detail=text, spoken=text,
            data={"event_id": ev["id"], "start": ev["start"]})))
        _toast_unless_jarvis_in_front(ev["title"], text)
    return out
