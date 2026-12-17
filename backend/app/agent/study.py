"""Narrow study requests that can be answered or routed without inference."""
import csv
import io
import re
from datetime import date


def study_call(message: str) -> tuple[str, dict] | None:
    text = " ".join(message.lower().split()).rstrip(".!?")
    contest = re.fullmatch(
        r"(?:please |can you |could you )?(?:put|add|schedule) (?:the )?next "
        r"(codeforces|atcoder|leetcode) (?:round|contest)(?: (?:on|to|in|onto) (?:my |the )?calendar)?", text)
    if contest:
        return "coding", {"action": "schedule", "site": contest[1], "query": "next"}
    quiz = re.fullmatch(r"(?:please )?quiz me (?:on|from|using) (?:my |the )?([\w-]+(?: [\w-]+){0,3}) flash ?cards", text)
    if quiz:
        return "read_file", {"file_path": "flashcards/" + quiz[1].replace(" ", "_") + ".csv"}
    return None


def quote_card_answers(body: str) -> str:
    """Repair unquoted answer commas only when the question boundary is explicit."""
    try:
        rows = list(csv.reader(io.StringIO(body), strict=True))
        for row in rows[1:]:
            if (len(row) > 4 and row[0].rstrip().endswith("?") and row[1].strip()
                    and all(part.startswith(" ") and part.strip() for part in row[2:-2])):
                row[1:-2] = [",".join(row[1:-2])]
        output = io.StringIO()
        csv.writer(output, lineterminator="\n").writerows(rows)
        return output.getvalue()
    except csv.Error:
        return body


def parse_deck(body: str) -> list[tuple[date, int, str]] | None:
    try:
        rows = csv.DictReader(io.StringIO(body.lstrip("\ufeff")), strict=True)
        if rows.fieldnames != ["question", "answer", "box", "due"]:
            raise ValueError
        cards = []
        for row in rows:
            if None in row or not all(v and v.strip() for v in row.values()) or not 1 <= int(row["box"]) <= 5:
                raise ValueError
            day = date.fromisoformat(row["due"])
            cards.append((day, int(row["box"]), row["question"].strip()))
        return cards
    except (ValueError, csv.Error):
        return None


def quiz_question(body: str, today: date) -> str:
    cards = parse_deck(body)
    if cards is None:
        return "I couldn't verify the deck. Check the question, answer, box and due columns."
    first = min(cards, key=lambda card: card[:2], default=None)
    if not first or first[0] > today:
        return "No cards in this deck are due today."
    return "Flashcard — " + first[2]


def two_sum_hint(text: str, history: list[dict]) -> str:
    if not re.search(r"\bhints?\b", text) or re.search(
            r"\b(?:live|contest|exam|sorted|ii|2|solution please|don['’]t|do not|no hints?|without|instead|code|file)\b", text):
        return ""
    if any(row.get("role") == "user" and re.search(r"\b(?:contest|exam)\b", row.get("content") or "", re.I)
           for row in history[-12:]):
        return ""
    if not re.search(r"\btwo sum\b", text):
        if not re.fullmatch(r"(?:another|next|one more) hint[.!?]?", text):
            return ""
    hints = (
        "For each number, what other value would you need to reach the target?",
        "Can you check whether you've already seen that missing value without scanning the earlier numbers again?",
        "What data structure could associate a value with its earlier index? Check before inserting so you never reuse one position.",
    )
    if history and history[-1].get("role") == "assistant" and history[-1].get("content") in hints:
        return hints[min(hints.index(history[-1]["content"]) + 1, len(hints) - 1)]
    return hints[0] if re.search(r"\btwo sum\b", text) else ""
