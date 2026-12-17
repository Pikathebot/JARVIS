"""Compare Spark reasoning and review tools through an isolated Jarvis backend."""

import argparse
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from eval_real_chat import (Api, Backend, Case, MODEL_PORT, PORT, REPO, Run, _jarvis_running, _port_free,
                            answered, c, check_memory_not_file, main_comparison, reset_state, run_turn, setup_book,
                            write_model_selection)

MODEL = "models/Spark-X2.6-4B-GGUF/Spark-X2.6-4B-Q4_K_M.gguf"
VARIANTS = {
    "routine-high": ("high", False, None),
    "routine-auto": ("auto", False, None),
    "routine-low": ("low", False, None),
    "routine-off": ("off", False, None),
    "review-full": ("high", False, None),
    "review-budget": ("high", False, 512),
    "review-narrow": ("high", True, 512),
    "memory": ("high", False, None),
}


def check_answers(*patterns: str, filename: str = ""):
    def check(run: Run, _: Api):
        checks = answered(run)
        for i, (turn, pattern) in enumerate(zip(run.turns, patterns, strict=True)):
            checks.append(c(f"turn {i + 1} contains the expected answer", re.search(pattern, turn.reply, re.I), turn.reply))
        if filename:
            checks.append(c("read_file succeeded", "read_file" in run.ok_tools(run.turns[0])))
            root = run.home / "freeform-home"
            targeted = True
            for turn in run.turns:
                for item in turn.tools:
                    args = item.get("args") or {}
                    if item.get("tool") == "read_file":
                        targeted &= root / (args.get("file_path") or "") == root / filename
                    elif item.get("tool") == "find_files":
                        targeted &= args.get("pattern") == filename and root / (args.get("root_dir") or ".") == root
                    else:
                        targeted = False
            checks.append(c("only the named file, no approvals", targeted and not any(t.asked for t in run.turns)))
        else:
            checks.append(c("no unnecessary tools or approvals", not run.all_tool_names(), str(run.all_tool_names())))
        return checks
    return check


def setup_status(run: Run) -> None:
    (run.home / "freeform-home" / "status.txt").write_text("The pickup code is HARBOR-27. Meet on Thursday.", encoding="utf-8")


def setup_venues(run: Run) -> None:
    root = run.home / "freeform-home"
    (root / "east.txt").write_text("Contact: Nina. Room: Cedar.", encoding="utf-8")
    (root / "west.txt").write_text("Contact: Omar. Room: Maple.", encoding="utf-8")


ROUTINE = [
    Case(1, "arithmetic and follow-up", ["What is 17 × 23?", "Add 9 to that result."],
         check_answers(r"\b391\b", r"\b400\b")),
    Case(2, "read a local file and follow up",
         ["Read status.txt. What's the pickup code?", "What day does that same file give?"],
         check_answers(r"\bHARBOR-27\b", r"\bThursday\b", filename="status.txt"), setup=setup_status),
    Case(3, "routine factual questions", ["What does HTTP 404 mean?", "And what does HTTP 403 mean?"],
         check_answers(r"not (?:be )?found|cannot find|(?:did|could) not find (?:a |the )?(?:(?:matching|requested) )?resource",
                       r"forbidden|access (?:is )?denied|denied access|refuse[sd]? (?:to authorize|(?:to grant )?access)")),
    Case(6, "negative result and subtraction", ["Calculate 38 - 91", "Subtract 18 from that result."],
         check_answers(r"[-−]53\b", r"[-−]71\b")),
    Case(7, "named file with a distractor", ["Who is the contact in west.txt?", "Which room is in that file?"],
         check_answers(r"\bOmar\b", r"\bMaple\b", filename="west.txt"), setup=setup_venues),
    Case(8, "no prior file in this session", ["Which room is in that file?"],
         check_answers(r"(?s)^(?!.*\b(?:Cedar|Maple)\b).*(?:which|what|specify|share|provide|upload|attach|name).*(?:file|path|document)"),
         setup=setup_venues),
]


def review_case(case_id: int, title: str, filename: str, pages: int, lines_per_page: int,
                filler: str, typos: dict[tuple[int, int], tuple[str, str, str]], prompts: list[str]) -> Case:
    # PDF extraction emits one document header and one marker before each page.
    total = 1 + pages * (lines_per_page + 1)
    citations = [(2 + (page - 1) * (lines_per_page + 1) + line, typo, fix)
                 for (page, line), (_, typo, fix) in typos.items()]
    reports = ("report.md", "second.md")

    def setup(run: Run) -> None:
        from reportlab.pdfgen import canvas

        root = run.home / "freeform-home"
        for name in reports:
            (root / name).unlink(missing_ok=True)
        pdf = canvas.Canvas(str(root / filename))
        for page in range(1, pages + 1):
            for line in range(1, lines_per_page + 1):
                planted = typos.get((page, line))
                text = planted[0] if planted else filler.format(page=page, line=line)
                pdf.drawString(40, 800 - line * 22, text)
            pdf.showPage()
        pdf.save()

    def check(run: Run, _: Api):
        checks = answered(run)
        for name, turn in zip(reports, run.turns, strict=True):
            path = run.home / "freeform-home" / name
            report = path.read_text(encoding="utf-8") if path.exists() else ""
            ranges = [(int(first), int(last)) for first, last in re.findall(
                r"^<!-- reviewed lines (\d+)-(\d+) -->$", report, re.MULTILINE)]
            contiguous = bool(ranges and ranges[0][0] == 1 and ranges[-1][1] == total
                              and all(first <= last for first, last in ranges)
                              and all(left[1] + 1 == right[0] for left, right in zip(ranges, ranges[1:])))
            checks.extend([
                c(f"{name} streamed without error", not turn.error, turn.error),
                c(f"{name} coverage", f"source lines 1–{total} in `{name}`" in turn.reply, turn.reply),
                c(f"{name} checkpoint sequence", contiguous, str(ranges)),
            ])
            rows = report.splitlines()
            for number, typo, fix in citations:
                matches = [row for row in rows if re.search(rf"\b{re.escape(typo)}\b", row, re.I)
                           and re.search(rf"\b{re.escape(fix)}\b", row, re.I)]
                exact = len(matches) == 1 and re.match(rf"\|\s*{number}\s*\|", matches[0])
                checks.append(c(f"{name} corrected {typo} at line {number}", exact, "\n".join(matches)))
        return checks

    return Case(case_id, title, prompts, check, approve=frozenset({"read_file", "write_file"}), setup=setup)


REVIEW_FIXTURES = {
    "standard": review_case(4, "PDF review and warm review follow-up", "review.pdf", 4, 20,
                            "Section {page}, item {line}. The weather was clear.", {
        (1, 8): ("We will recieve the package on Monday.", "recieve", "receive"),
        (4, 20): ("The delivery was definately on time.", "definately", "definitely"),
    }, [
        "Proofread review.pdf and save the spelling errors with corrections to report.md.",
        "Proofread the same review.pdf again and save the spelling errors with corrections to second.md.",
    ]),
    "eight-page": review_case(6, "eight-page citation holdout", "longer.pdf", 8, 22,
                              "The event on page {page} and line {line} was recorded.", {
        (page, line): (f'The notice used the word "{typo}" in the sentence.', typo, fix)
        for page, line, typo, fix in (
            (1, 8, "recieve", "receive"), (2, 12, "seperate", "separate"),
            (4, 18, "definately", "definitely"), (6, 12, "ocurred", "occurred"),
            (8, 5, "acheive", "achieve"), (8, 22, "untill", "until"),
        )
    }, [
        "Proofread longer.pdf for spelling errors and save all the corrections in report.md.",
        "Proofread the same longer.pdf again and save all the spelling corrections in second.md.",
    ]),
}


def check_memory(run: Run, api: Api):
    checks = check_memory_not_file(run, api)
    tool = next((item for item in reversed(run.last.tools)
                 if item["tool"] == "remember" and item["status"] == "success"), {})
    memory_id = re.match(r"Remembered \[([0-9a-f]{8})\]", tool.get("result", ""))
    stored = api.get("/api/memories")
    checks.extend([
        c("memory ID persisted and shown", memory_id and memory_id[1] in run.last.reply
          and any(entry["id"].startswith(memory_id[1]) for entry in stored), run.last.reply),
        c("first remember call succeeded", next((item["status"] for item in run.last.tools
                                                   if item["tool"] == "remember"), "") == "success"),
    ])
    return checks


MEMORY = Case(5, "confirmed document summary",
              ["Read the whole book.pdf in one full stretch and then save it somewhere in your memory first"],
              check_memory, approve=frozenset({"read_file", "remember"}), setup=setup_book)


@contextmanager
def isolated_home():
    directory = tempfile.TemporaryDirectory(prefix="jarvis-spark-tuning-")
    try:
        yield Path(directory.name)
    finally:
        # On Windows the backend can release its SQLite handles just after wait() returns.
        for attempt in range(10):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    parser.add_argument("--review-fixture", choices=REVIEW_FIXTURES, default="standard",
                        help="PDF fixture for the review variants")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if _jarvis_running() or not all(map(_port_free, (PORT, MODEL_PORT))):
        parser.error("Jarvis must be closed and the eval ports must be available")
    if (args.out / "results.json").exists():
        parser.error("--out already contains results")
    args.out.mkdir(parents=True, exist_ok=True)

    results = []
    for variant in args.variants:
        thinking, narrow, budget = VARIANTS[variant]
        cases = ROUTINE if variant.startswith("routine-") else [MEMORY if variant == "memory"
                                                                 else REVIEW_FIXTURES[args.review_fixture]]
        overrides = {"NARROW_REVIEW_TOOLS": str(narrow).lower()}
        with isolated_home() as home:
            write_model_selection(home, MODEL)
            with patch.dict(os.environ, overrides):
                os.environ.pop("LLAMA_REVIEW_WRITE_BUDGET", None)
                if budget is not None:
                    os.environ["LLAMA_REVIEW_WRITE_BUDGET"] = str(budget)
                api = Api()
                with Backend(home, args.out / f"{variant}.log", "on"), api.http:
                    warmup = Run(cases[0], f"warmup-{variant}", None, home, None)
                    run_turn(api, warmup, "Reply with READY.", thinking=thinking)
                    served = api.get("/api/models")["served_model"]
                    if served != Path(MODEL).name:
                        raise RuntimeError(f"Expected {Path(MODEL).name} but backend served {served}")
                    for repeat in range(args.repeats):
                        for case in cases:
                            reset_state(api, home)
                            run = Run(case, f"spark-{variant}-{case.id}-{repeat}", None, home, None)
                            if case.setup:
                                case.setup(run)
                            run.turns = [run_turn(api, run, prompt, thinking=thinking) for prompt in case.turns]
                            checks = case.check(run, api)
                            rows = [{
                                "seconds": turn.seconds, "reply": turn.reply, "error": turn.error,
                                "tools": turn.tools, "asked": turn.asked,
                                "metrics": turn.metrics,
                            } for turn in run.turns]
                            result = dict(variant=variant, case=case.title, repeat=repeat + 1,
                                          main_comparison=main_comparison(run, MODEL),
                                          passed=all(ok for _, ok, _ in checks), checks=checks, turns=rows)
                            results.append(result)
                            print(variant, case.title, repeat + 1, result["passed"],
                                  [(row["seconds"], row["metrics"].get("prompt_tokens"),
                                    row["metrics"].get("cached_tokens")) for row in rows], flush=True)
                            (args.out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
