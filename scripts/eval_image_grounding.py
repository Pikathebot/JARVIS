"""Check both the stored caption and final answer on local image fixtures."""
import argparse
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import eval_real_chat as ev
from eval_spark_tuning import MODEL, isolated_home


def fixtures(home):
    icons = ev.REPO / "backend/app/static/m/icons"
    facts = (r"\bblue\b", r"\bcircle|orb|disc|disk", r"\bwhite\b", r"square|rectangle")
    for name in ("icon-192.png", "apple-touch-icon.png", "icon-512.png"):
        yield icons / name, "What does this image show? Answer in one short sentence.", (
            *facts, r"\bJarvis\b", r"(?:bottom|lower)[ -]left")
    badge = Image.new("RGB", (288, 288), "#20242c")
    draw = ImageDraw.Draw(badge)
    draw.ellipse((40, 40, 248, 248), fill="#ff2020")
    draw.rectangle((104, 104, 184, 184), fill="white")
    badge.save(home / "badge.png")
    yield home / "badge.png", "Describe this icon.", (r"\bred\b", "circle|disc|disk", r"\bwhite\b", "square")
    for name, lines, question, expected in [
        ("error", ["Build failed", "worker.py, line 42", "TypeError: expected integer"],
         "What is the error and which line is it on?", ("TypeError", "42", "expected integer")),
        ("label", ["Northwind", "Build 741"],
         "What name and build number are printed here?", ("Northwind", "741")),
    ]:
        # Synthetic test panels. Upload every file under the same neutral name.
        panel = Image.new("RGB", (500, 180), "#20242c")
        draw = ImageDraw.Draw(panel)
        font = ImageFont.truetype("consola.ttf", 26)
        for row, line in enumerate(lines):
            draw.text((20, 16 + row * 46), line, fill="white", font=font)
        path = home / (name + ".png")
        panel.save(path)
        yield path, question, expected


def check(text, expected):
    missing = [pattern for pattern in expected if not re.search(pattern, text, re.I)]
    guesses = re.findall(r"\b(?:Snapchat|App Store|Safari|Instagram|iOS|WhatsApp|Apple|Google)\b", text, re.I)
    if re.search(r"\b(?:red|blue)\b", text, re.I):
        guesses.extend(re.findall(r"\b(?:monochrome|gr[ae]yscale|black and white)\b", text, re.I))
    return {"missing": missing, "guesses": guesses}


def main(out):
    if ev._jarvis_running() or not all(ev._port_free(p) for p in (ev.PORT, ev.MODEL_PORT, 18002)):
        raise SystemExit("Close Jarvis before the image test.")
    out.mkdir(parents=True, exist_ok=True)
    if any((out / f).exists() for f in ("backend.log", "results.json")):
        raise SystemExit("Choose a fresh output folder.")
    rows = []
    with isolated_home() as home, patch.dict(os.environ, CAPTIONER_GPU="false"):
        ev.write_model_selection(home, MODEL)
        api = ev.Api(thermal_guard=True, skip_cooldown=True)
        with ev.Backend(home, out / "backend.log", "auto"), api.http:
            for path, question, expected in fixtures(home):
                sid = "vision-" + path.stem
                upload = api.http.post("/api/upload", files={"file": ("sample.png", path.read_bytes(), "image/png")},
                                       data={"session_id": sid})
                upload.raise_for_status()
                start = time.monotonic()
                events = api.stream(dict(session_id=sid, message=question, attachments=[upload.json()],
                                         chat_mode="FREEFORM", thinking="auto"))
                elapsed = round(time.monotonic() - start, 1)
                with closing(sqlite3.connect(home / "jarvis_memory.db")) as db:
                    row = db.execute("SELECT attachment_text FROM messages WHERE session_id=? AND role='user'",
                                     (sid,)).fetchone()
                caption = (row[0] if row and row[0] else "").partition("[File on disk:")[0].strip()
                answer = events[-1]["data"].get("response", "") if events else ""
                stages = [e["data"]["stage"] for e in events if e["event"] == "image_progress"]
                checks = [check(text, expected) for text in (caption, answer)]
                unexpected = [e["event"] for e in events if e["event"] in {"tool_start", "confirmation_required", "error"}]
                ok = (bool(events) and not unexpected and events[-1]["event"] == "done" and "described" in stages
                      and not any(any(c.values()) for c in checks))
                rows.append(dict(case=path.stem, passed=ok, seconds=elapsed, stages=stages, caption=caption,
                                 reply=answer, checks=checks, unexpected=unexpected))
                (out / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
                print(path.stem, ok, elapsed, checks, flush=True)
    return int(not all(r["passed"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    raise SystemExit(main(parser.parse_args().out))
