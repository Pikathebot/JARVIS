"""Isolated, deterministic Spark probe. No tools or user data in the measured prompts."""
import argparse
import json
import statistics
import time
from pathlib import Path

import eval_real_chat as ev
from eval_spark_tuning import MODEL, isolated_home


CASES = [
    ("extract", "Return only the active pickup code. Expired: HARBOR-27. Active: HARBOR-72.", "HARBOR-72"),
    ("extract", "Return only the room for the west team. East: Nina, Maple. West: Omar, Cedar.", "Cedar"),
    ("extract", "Return only the signed delta on Jan 3. Jan 2: +18. Jan 3: -18. Jan 4: +81.", "-18"),
    ("extract", "Return only the invoice ID including leading zeros. Order: 721. Invoice: 00721.", "00721"),
    ("verify", "Order P-102, 8 units at 17 each, shipping 9, discount 5, status pending. "
     "Claim: total 140, status paid. Return corrected fields only as P-102 | total | status", "P-102 | 140 | pending"),
    ("verify", "Order Q-17, 6 units at 13 each, shipping 4, discount 12, status paid. "
     "Claim: total 74, status pending. Return corrected fields only as Q-17 | total | status", "Q-17 | 70 | paid"),
    ("verify", "Schedule: Mon 09:45 to 11:10. Claim: 85 minutes. "
     "Return only YES if accurate, otherwise NO.", "YES"),
    ("verify", "Schedule: Fri 23:50 to Sat 00:25. Claim: 75 minutes. "
     "Return only YES if accurate, otherwise NO.", "NO"),
    ("verify", "Source: A12 pending, B12 paid, A21 cancelled. Claim: A12 is paid. "
     "Return only YES if accurate, otherwise NO.", "NO"),
    ("verify", "Source: A12 pending, B12 paid, A21 cancelled. Claim: B12 is paid. "
     "Return only YES if accurate, otherwise NO.", "YES"),
]
MODES = ("off", "low16", "low32", "low64", "low", "high")


class Probe(ev.Api):
    def _read_stream(self, body, stop_after):
        if "messages" not in body:
            return super()._read_stream(body, stop_after)
        response = self.http.post(f"http://127.0.0.1:{ev.MODEL_PORT}/v1/chat/completions",
                                  json=body, timeout=120)
        response.raise_for_status()
        return response.json()


def measure(api, index, mode):
    group, prompt, expected = CASES[index]
    template = {"enable_thinking": mode != "off"}
    if mode != "off":
        template["reasoning_effort"] = "high" if mode == "high" else "low"
    payload = dict(model="main", messages=[dict(role="user", content=prompt)], temperature=0,
                   seed=42, max_tokens=512, chat_template_kwargs=template)
    if mode.startswith("low") and mode[3:]:
        payload["reasoning_budget_tokens"] = int(mode[3:])
    start = time.monotonic()
    response = api.stream(payload)
    elapsed = round(time.monotonic() - start, 3)
    choice = response["choices"][0]
    answer = (choice["message"].get("content") or "").strip()
    return dict(group=group, case=index + 1, mode=mode, expected=expected, answer=answer,
                passed=answer == expected and choice["finish_reason"] == "stop",
                seconds=elapsed, finish=choice["finish_reason"], usage=response["usage"])


def main(out):
    if ev._jarvis_running() or not all(ev._port_free(p) for p in (ev.PORT, ev.MODEL_PORT)):
        raise SystemExit("Close Jarvis before the probe.")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "results.json").exists() or (out / "backend.log").exists():
        raise SystemExit("Choose a fresh output folder.")
    rows = []
    api = Probe(thermal_guard=True, skip_cooldown=True)
    with isolated_home() as home, api.http:
        ev.write_model_selection(home, MODEL)
        with ev.Backend(home, out / "backend.log", "auto"):
            events = api.stream(dict(message="Reply with READY.", session_id="budget-warm",
                                     chat_mode="FREEFORM", thinking="off"))
            if events[-1]["event"] != "done" or api.get("/api/models")["served_model"] != Path(MODEL).name:
                raise RuntimeError("Spark warmup failed")
            for index in range(len(CASES)):
                # Rotate which mode pays the first prompt prefill.
                offset = index % len(MODES)
                for mode in MODES[offset:] + MODES[:offset]:
                    row = measure(api, index, mode)
                    rows.append(row)
                    print(row["case"], mode, row["passed"], row["seconds"], row["finish"], flush=True)
                    (out / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for group in ("extract", "verify"):
        for mode in MODES:
            subset = [r for r in rows if (r["group"], r["mode"]) == (group, mode)]
            print(group, mode, sum(r["passed"] for r in subset), "/", len(subset),
                  "median", statistics.median(r["seconds"] for r in subset))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    main(parser.parse_args().out)
