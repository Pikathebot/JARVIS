"""Check the user's requested outcome before asking permission or committing a file."""
import re
from decimal import Decimal
from pathlib import Path

from app.agent.paper_evidence import read_papers
from app.agent.research import starter_advice
from app.agent.tools.doc_writers import BuildError, _split_slides, prepare_text


_SUMMARY = re.compile(r"\b(?:summari[sz]e|summary|summaries|tldr|tl;dr|recap)\b(?!\.\w+)", re.I)
_LOCAL_SOURCE = re.compile(r"\b(?:this|attached|my|local|file|document|notes?|clipboard|screen|"
                           r"calendar|inbox|emails?|tasks?|messages?|project|folder)\b|\.\w{1,6}\b", re.I)
_READS = frozenset({"read_file", "find_files", "grep_in_files", "list_directory", "read_artifact",
                    "git_log", "git_status", "git_diff", "recall"})
_COUNT = re.compile(r"\b(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)[\s-]+slides?\b", re.I)


_ARXIV_API = re.compile(r"https?://(?:export\.)?arxiv\.org/api/query(?:\?|$)", re.I)
ARXIV_BACKOFF = (
    "The arXiv API is unavailable this turn. Do not retry it. Use web_search with site:arxiv.org/abs "
    "and the topic, then fetch_url on an abstract link from the results to verify it."
)


def arxiv_backoff(url: str, tools: list[dict]) -> bool:
    """Don't spend more of this turn retrying the same unavailable API with different queries."""
    return bool(_ARXIV_API.match(url) and any(
        t["tool"] == "fetch_url" and isinstance(t.get("args"), dict)
        and _ARXIV_API.match(str(t["args"].get("url", "")))
        and (t["status"] == "timeout" or (t["status"] == "error" and re.search(
            r"HTTP 429\b|timed out|timeout", str(t.get("result", "")), re.I)))
        for t in tools))


def arxiv_ids(result: str) -> set[str]:
    return set(read_papers(result))


def review_request(message: str) -> bool:
    return bool(re.search(r"\b(?:review|assess|critique|evaluate|how good|what do you think)\b", message, re.I)
                and not re.search(r"\b(?:write|save|edit|modify|update|delete|create|fix|apply|patch)\b", message, re.I))


def survey_complete(message: str, tools: list[dict]) -> str:
    """Limit broad impressions, never a request for complete coverage."""
    if re.search(r"\b(?:full|entire|every|all|complete|exhaustive|detailed|deep|recursive|thorough)\b", message, re.I):
        return ""
    successful = [t for t in tools if t.get("status") == "success"]
    if re.fullmatch(r"(?:what(?:'s| is)|recommend|suggest|give me) (?:a|one) (?:good |solid |decent )?"
                    r"(?:early[- ]game build|build for (?:the )?early[- ]game)[?.! ]*", message.strip(), re.I):
        for t in successful:
            if t["tool"] != "research":
                continue
            # Only count opened pages. Search snippets and guide navigation aren't a recommendation.
            for page in re.split(r"\n\[\d+\] ", t["result"])[1:]:
                title, _, body = page.partition("\n")
                if "search snippet only" in title or not re.search(r"\bbuilds?\b", title, re.I):
                    continue
                if any(starter_advice(line) for line in body.splitlines() if line.startswith("> ")):
                    return ("Recommend one early-game build from the passages already read. Cite the guide, "
                            "explain the tradeoff briefly and flag any uncertain requirements.")
    if review_request(message) and re.search(r"\bhow good\b|\bquick (?:review|assessment)\b", message, re.I):
        reads = [t["args"].get("file_path") for t in successful if t["tool"] == "read_file"]
        if len(reads) >= 3 and len(set(reads)) == 1:
            return "Give a preliminary assessment based on the passages read. State what you sampled."
    if re.search(r"\bdrives?\b", message, re.I) and re.search(r"\bgames?\b", message, re.I):
        paths = [t["args"].get("directory_path", "") for t in successful if t["tool"] == "list_directory"]
        if len(paths) >= 6 and any(re.fullmatch(r"[A-Za-z]:[\\/]*", p) for p in paths):
            return ("Summarize the listings briefly by drive. Label titles as 'folders seen' or "
                    "'game executables seen' using only the actual listing for that drive. "
                    "Do not claim an installation is verified. Folders, installers and repacks "
                    "do not prove a game is installed. Mention unchecked libraries.")
    return ""


def asks_for_evidence(message: str) -> bool:
    return bool(re.search(r"\b(?:shown|stated|mentioned|according to|evidence|pronouns?|quote|where does it say)\b", message, re.I))


def grounded_quote(reply: str, sources: list[str]) -> bool:
    """Check quoted passages against tool text, not model prose or an earlier user turn."""
    quotes = re.findall(r'["“]([^"”\n]{8,})["”]', reply)
    if not quotes:
        return False
    normalized = [" ".join(source.split()).casefold() for source in sources]
    return all(any(" ".join(q.split()).casefold() in source for source in normalized) for q in quotes)


def pronoun_search_evidence(question: str, body: str) -> str:
    """Search results include context lines but can skip lines and switch files."""
    source = ""
    previous = None
    for line in body.splitlines():
        if line.startswith("**") and line.endswith("**:"):
            source = line[2:-3]
            previous = None
            continue
        if not source:
            continue
        current = re.fullmatch(r"\s*>?\s*L(\d+): (.*)", line)
        if previous and current and int(current[1]) == int(previous[1]) + 1:
            quote = pronoun_evidence(question, previous[2] + "\n" + current[2])
            if quote:
                return f"From {source} (lines {previous[1]}–{current[1]}): {quote}"
        previous = current
    return ""


def pronoun_evidence(question: str, body: str) -> str:
    """Quote nearby subject references. An object like 'her' may refer to someone else."""
    match = re.search(r"\b(?:that|whether|is)\s+([\w'-]+)\s+(?:is\s+)?(?:a\s+)?(?:she|he|male|female)\b",
                      question, re.I)
    if not match or not asks_for_evidence(question) or re.search(r"\b(?:and|also|save|write|summarize)\b", question, re.I):
        return ""
    name = match[1]
    lines = [line.strip(" \t-*") for line in body.splitlines()]
    for previous, line in zip(lines, lines[1:]):
        if (len(previous) > 120 or len(line) > 120 or not re.match(rf"^(?:why|how|when|where|what)\s+{re.escape(name)}\b", previous, re.I)
                or not re.fullmatch(r"[\w '’.,?-]+", previous + line)
                or not re.match(r"^(?:why|how|when|where|what)\s+(he|she|they)\b", line, re.I)):
            continue
        return (f'The text says “{previous}” followed by “{line}”. '
                f'This suggests “{line.split()[1].lower()}” refers to {name}. '
                'Those lines alone do not establish gender.')
    return ""


def summary_allows(message: str, tool: str, args: dict) -> bool:
    if not _SUMMARY.search(message) or tool in _READS:
        return True
    if tool in ("fetch_url", "research", "web_search"):
        if re.search(r"https?://|www\.|\b(web|online|search|news|research|internet|site|url)\b", message, re.I):
            return True
        return tool != "fetch_url" and not _LOCAL_SOURCE.search(message)
    if tool in ("email", "calendar", "notes", "tasks", "reminders"):
        action = str(args.get("action") or "").strip().lower()
        if tool == "calendar":
            from app.agent.tools.calendar_events import resolve_action
            action = resolve_action(action, args.get("title"), args.get("when"), args.get("event"))
        return action in {"", "list", "get", "read", "search", "find", "agenda", "inbox", "show"}
    if tool == "get_clipboard":
        return "clipboard" in message.lower()
    if tool == "look_at_screen":
        return "screen" in message.lower()
    message = re.sub(r"(?:https?://|www\.)\S+", "", message, flags=re.I)
    if re.search(r"\b(?:do not|don['’]t|never|without|no)\s+(?:sav|writ|creat|stor|export|remember|append)", message, re.I):
        return False
    if tool == "remember":
        return bool(re.search(r"\bremember\b|\b(?:to|in) (?:your )?memory\b", message, re.I))
    if tool in {"create_artifact", "patch_artifact", "update_artifact"}:
        return bool(re.search(r"\b(?:create|make|update|patch|as|to|into)\s+(?:(?:an?|the) )?artifact\b", message, re.I))
    if tool != "write_file":
        return False
    target = re.search(r"""\b(?:as|to|into|save|write|export|append)\s+("[^"]+"|'[^']+'|[^\s"']+\.\w{1,8}\b)""", message, re.I)
    if target:
        return Path(str(args.get("file_path", ""))) == Path(target[1].strip("\"'"))
    # "Write a summary" alone requests prose. A save or an output destination requests a side effect.
    return bool(re.search(r"(?:^|[,;] *|\b(?:and|then|please) +)(?:save|export|store|append)\b(?!\.\w)|"
                          r"\b(?:write|create|make|generate|as|to|into)\s+(?:an?\s+)?(?:document|file|deck|pdf|word|powerpoint)\b",
                          message, re.I))


def birthday_batch(previous: str) -> list[str]:
    """Only use explicit name/date lines in the immediately preceding user message."""
    lines = re.findall(
        r"^[ \t*-]*([\w'-]+(?: [\w'-]+){0,2}['’]s birthday\s*[-:]\s*"
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* +\d{1,2})[ \t]*$",
        previous, re.I | re.M)
    return lines if len(lines) > 1 else []


def missing_birthdays(batch: list[str], tools: list[dict]) -> list[str]:
    titles = [str(t["args"].get("title", "")).casefold() for t in tools
              if t.get("tool") == "calendar" and t.get("status") == "success"
              and str(t.get("result", "")).startswith("Added e")]
    return [line for line in batch if not any(
        re.search(r"\b" + re.escape(re.split("['’]s birthday", line, flags=re.I)[0].casefold()) + r"\b", title)
        for title in titles)]


def requested_slides(message: str) -> int | None:
    match = _COUNT.search(message)
    if not match:
        return None
    value = match[1].lower()
    return int(value) if value.isdigit() else "zero one two three four five six seven eight nine ten".split().index(value)


def row_totals(message: str, result: str) -> dict[str, Decimal]:
    """Only total a complete single table with one label column and numeric measures."""
    if not re.search(r"\b(?:totals?|sum)\b", message, re.I) or not re.search(
            r"\b(?:each|every|per|marks|scores|row)\b", message, re.I):
        return {}
    if not result.startswith("[Excel workbook") or result.count("--- sheet:") != 1 or "not read" in result or "omitted" in result:
        return {}
    rows = re.findall(r"^(\d+): ([^\n]+)", result, re.M)
    if len(rows) < 2:
        return {}
    header = rows[0][1].lower().split("\t")
    if rows[0][0] != "1" or len(header) < 2 or re.search(
            r"\b(?:id|date|totals?|average|year|rank|roll|age|percent|weight|rate|quantity|price)\b|%",
            " ".join(header[1:])):
        return {}
    totals = {}
    for n, (index, row) in enumerate(rows[1:], 2):
        label, *values = row.split("\t")
        if (int(index) != n or not label.strip() or label in totals or len(values) != len(header) - 1
                or not all(re.fullmatch(r"-?\d{1,14}(?:\.\d{1,8})?", v) for v in values)):
            return {}
        totals[label] = sum(map(Decimal, values))
    return totals


def document_error(message: str, args: dict, tables: list[dict]) -> str:
    contents = args.get("content")
    if not isinstance(contents, str):
        return ""
    ext = Path(str(args.get("file_path", ""))).suffix.lower()
    if ext == ".pptx" and (count := requested_slides(message)) is not None:
        try:
            slides = _split_slides(*prepare_text(contents, keep_slides=True))
        except BuildError as exc:
            return str(exc)
        if len(slides) != count:
            return (f"Expected {count} slides, got {len(slides)}. Count the title slide too. "
                    "Use one # heading per slide. Include speaker notes inside the slide.")
    if ext in (".docx", ".md", ".pdf", ".txt"):
        for totals in tables:
            wrong = []
            for label, value in totals.items():
                lines = [line for line in contents.splitlines() if re.search(
                    r"(?<!\w)" + re.escape(label) + r"(?!\w)", line, re.I)]
                if not any(Decimal(number) == value for line in lines
                           for number in re.findall(r"(?<![\w.-])-?\d+(?:\.\d+)?(?!\w|\.\d)", line)):
                    wrong.append(f"{label} = {value}")
            if wrong:
                return "Correct the row totals before writing. " + ", ".join(wrong)[:900]
    return ""
