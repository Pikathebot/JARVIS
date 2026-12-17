"""The composer's thinking level (off / low / high) reaches the model on main turns only (2026-11-22)."""
from unittest.mock import MagicMock

import pytest

from app.agent import orchestrator as orch_mod
from app.agent.llamacpp_provider import _thinking_override


def test_levels_become_template_kwargs():
    assert _thinking_override(None) == {}
    assert _thinking_override(False) == {"chat_template_kwargs": {"enable_thinking": False}}
    assert _thinking_override("low") == {"chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": "low"}}
    assert _thinking_override("high")["chat_template_kwargs"]["reasoning_effort"] == "high"
    assert _thinking_override("high", "toggle") == {"chat_template_kwargs": {"enable_thinking": True}}
    assert _thinking_override("high", "unknown") == {}


@pytest.mark.parametrize("question,level", [
    ("Hello Jarvis!", False), ("What's on my schedule today?", "low"),
    ("Compare these two documents", "high"), ("Debug this function", "high"),
    ("Schedule my exams", "high"), ("What is gravity?", False),
    ("What does HTTP 404 mean?", False), ("What does my GPU usage mean?", "high"),
    ("And what does HTTP 403 mean?", False), ("What does that mean?", "low"),
    ("Add 9 to that result.", "low"), ("Read status.txt", "high"),
    ("Read status.txt. What's the pickup code?", False),
    ("What day does that same file give?", False),
    ("Who is the contact in team.txt?", False),
    ("What is the total in sales.txt?", "high"),
    ("What function is broken in code.txt?", "high"),
    ("Read event.txt. What date is listed and save it?", "high"),
    ("What does this file say? Delete it.", "high"),
    ("I'm playing Wuchang: Fallen Feathers and the combat feels soft compared to Sekiro", False),
    ("The world exploration is a disaster, paths keep looping back", False),
    ("Why does the combat feel soft?", "low"),
    ("The gameplay feels slow, suggest a build", "low"),
    ("The gameplay feels slow, don't ask me questions", "low"),
    ("The combat feels slow, check the latest patch", "high"),
    ("What date is in report.pdf?", "high"),
])
def test_adaptive_effort(question, level):
    assert orch_mod.auto_thinking(question) == level
    assert orch_mod.auto_thinking(question, ["file.pdf"]) == "high"


@pytest.mark.asyncio
async def test_auto_other_spelling_uses_only_the_previous_file_turn(tmp_path, monkeypatch):
    from app.memory.store import MemoryStore

    store = MemoryStore(db_path=str(tmp_path / "spelling.db"))
    orch = orch_mod.AgentOrchestrator(memory_store=store)
    monkeypatch.setattr(orch, "_prefer_loaded_slot", lambda d, f, r, m: (d, False, None))
    monkeypatch.setattr(orch, "_run_provider_stream_loop", lambda **_: pytest.fail("unexpected inference"))
    store.append_message("proof", role="user", content="Any spelling mistakes in this file?")
    store.append_message("proof", role="tool", name="read_file", content="Teh adress is missing.")
    store.append_message("proof", role="assistant", content='1. **Teh** → **The**\n2. "adress" → should be "address"')
    rows = store.get_messages("proof", limit=12)
    assert not orch_mod._other_spelling(rows[1:])
    assert not orch_mod._other_spelling([rows[0], dict(rows[1], content="Teh"), rows[2]])
    assert not orch_mod._other_spelling(rows + [dict(rows[0], content="Which city?"), rows[2]])
    assert not orch_mod._other_spelling(rows[:-1] + [dict(rows[2], content="- Teh -> The")])
    assert not orch_mod._other_spelling(rows[:-1] + [dict(rows[2], content="- Teh -> The\n- adress -> don't")])
    annotated = ('1. **"Teh"** — should be **"The"** (transposed letters)\n'
                 '2. **"adress"** — should be **"address"** (double d)')
    assert orch_mod._other_spelling(rows[:-1] + [dict(rows[2], content=annotated)]) == orch_mod._other_spelling(rows)
    assert not orch_mod._other_spelling(rows[:-1] + [dict(rows[2], content=annotated.replace("should be ", ""))])
    events = [e async for e in orch.run_stream("mate not that, the other one", session_id="proof",
                                             chat_mode="FREEFORM", thinking_level="auto")]
    assert events[-1]["data"]["response"] == "The second correction I listed was **adress** → **address**."
    assert events[-1]["data"]["provider"] == "code"
    assert not orch_mod._other_spelling(store.get_messages("proof", limit=12))


@pytest.mark.asyncio
async def test_auto_integer_equations_use_only_the_current_sessions_last_reply(tmp_path, monkeypatch):
    from app.memory.store import MemoryStore

    store = MemoryStore(db_path=str(tmp_path / "math.db"))
    orch = orch_mod.AgentOrchestrator(memory_store=store)
    monkeypatch.setattr(orch, "_prefer_loaded_slot", lambda d, f, r, m: (d, False, None))
    monkeypatch.setattr(orch, "_run_provider_stream_loop", lambda **_: pytest.fail("unexpected inference"))
    for request, expected in [
        ("What is 17 × 23?", "17 × 23 = 391"),
        ("Add 9 to that result.", "391 + 9 = 400"),
        ("Subtract 401 from the result", "400 − 401 = -1"),
    ]:
        events = [ev async for ev in orch.run_stream(request, session_id="math", chat_mode="FREEFORM",
                                                    thinking_level="auto")]
        assert events[-1]["data"]["response"] == expected
        assert events[-1]["data"]["provider"] == "code"
    assert not orch_mod._integer_answer("Add 9 to that result.", store, "other")
    store.append_message("math", role="assistant", content="There are 23 files.")
    assert not orch_mod._integer_answer("Add 9 to that result.", store, "math")


@pytest.mark.asyncio
async def test_auto_new_topic_has_no_previous_file_or_equation(tmp_path, monkeypatch):
    from app.memory.store import MemoryStore
    from app.memory.thread import THREAD_SESSION_ID, ThreadEpisodes

    store = MemoryStore(db_path=str(tmp_path / "thread.db"))
    orch = orch_mod.AgentOrchestrator(memory_store=store)
    monkeypatch.setattr(orch, "_prefer_loaded_slot", lambda d, f, r, m: (d, False, None))
    monkeypatch.setattr(orch, "_run_provider_stream_loop", lambda **_: pytest.fail("unexpected inference"))
    for message in ("38 - 91", "Which room is in that file?"):
        events = [ev async for ev in orch.run_stream(message, session_id=THREAD_SESSION_ID, chat_mode="FREEFORM",
                                                    thinking_level="auto", new_topic=True)]
        reply = events[-1]["data"]
        assert reply["provider"] == "code" and not reply["tools_used"]
        if message == "38 - 91":
            context = ThreadEpisodes(store, orch.context_manager.token_counter).context(THREAD_SESSION_ID, new_topic=True)
            assert not orch_mod._integer_answer("Subtract 18 from that result.", store, THREAD_SESSION_ID, context)
    assert "Which file" in reply["response"]


@pytest.mark.asyncio
@pytest.mark.parametrize("level", ["auto", "high", "low", "off", None])
async def test_file_references_use_only_one_relevant_read(tmp_path, monkeypatch, level):
    from app.memory.store import MemoryStore

    store = MemoryStore(db_path=str(tmp_path / "files.db"))
    orch = orch_mod.AgentOrchestrator(memory_store=store)
    monkeypatch.setattr(orch, "_prefer_loaded_slot", lambda d, f, r, m: (d, False, None))
    monkeypatch.setattr(orch, "_run_provider_stream_loop", lambda **_: pytest.fail("unexpected inference"))

    async def ask(question):
        events = [ev async for ev in orch.run_stream(question, session_id="files", chat_mode="FREEFORM",
                                                    thinking_level=level)]
        assert events[-1]["data"]["tools_used"] == []
        return events[-1]["data"]["response"]

    assert "Which file" in await ask("Which room is in that file?")
    assert "Which file" in await ask("search for a document project u")
    assert "ABC123" in await ask("I'm going to select ABC123")
    store.append_message("files", role="user", content="Read status.txt")
    orch._persist_tool_result("files", "a", "read_file", {"file_path": "status.txt"}, "Meet on Thursday.")
    store.append_message("files", role="assistant", content="Done.")
    assert await ask("What day does that same file give?") == "The file mentions Thursday."
    assert await ask("Which day is in the file?") == "The file mentions Thursday."
    store.append_message("files", role="user", content="2 + 2")
    store.append_message("files", role="assistant", content="4")
    assert "Which file" in await ask("What does that file say?")
    store.append_message("files", role="user", content="Read both")
    for name in ("a.txt", "b.txt"):
        orch._persist_tool_result("files", name, "read_file", {"file_path": name}, "Meet on Friday.")
    store.append_message("files", role="assistant", content="Done.")
    assert "Which file" in await ask("What day does this file give?")


@pytest.mark.parametrize("request_text", ["2+2 and save it", "1+2*3", "3.5 + 2", "2/0", "Add 2 to my list"])
def test_auto_math_leaves_other_requests_alone(request_text):
    assert not orch_mod._integer_answer(request_text, None, "math")


def test_auto_limits_only_after_relevant_successful_reads():
    options = orch_mod._auto_round_options
    root = {"tool": "list_directory", "args": {"directory_path": "C:\\"}, "status": "success"}
    read = {"tool": "read_file", "args": {"file_path": "notes.md"}, "status": "success"}
    games = "Find my installed games on all drives"
    review = "Review notes.md"
    assert options(games, []) == (None, None)
    assert options(games, [root]) == (512, orch_mod._DRIVE_SCAN_NOTE)
    assert options(games + " using only the root folders", [root]) == (None, None)
    assert options(games, [root, dict(root, args={"directory_path": "C:\\Games"})]) == (512, None)
    assert options(games, [dict(root, args={"directory_path": "drives"})]) == (None, None)
    assert options(games, [root, dict(root, status="error")]) == (None, None)
    assert options(review, [root]) == (None, None)
    assert options(review, [root, read]) == (768, None)
    assert options(review, [dict(read, status="timeout")]) == (None, None)
    assert options(review, [dict(read, args={"file_path": "notes.txt"})]) == (None, None)
    assert options(review + " and compare alternatives", [read]) == (None, None)
    assert options(review, [read, dict(read, tool="write_file")]) == (None, None)


def test_auto_timetable_budget_is_for_initial_planning_only():
    options = orch_mod._auto_round_options
    msg = "Put my class schedule on the calendar every Tuesday at 9am"
    assert options(msg, []) == (768, orch_mod._TIMETABLE_NOTE)
    _, note = options("Add my class timetable to calendar every Monday 10 to 11am, Tuesday 2 to 3:30pm", [])
    assert "when=10:00, duration=60m / when=14:00, duration=90m" in note
    assert options(msg + " and check for conflicts", []) == (None, None)
    assert options("Add lunch to my calendar every Tuesday at 9am", []) == (None, None)
    for status in ("success", "error"):
        assert options(msg, [{"tool": "calendar", "status": status}]) == (None, None)


async def _thinking_seen(monkeypatch, level, fast, question="what is a turing machine"):
    o = orch_mod.AgentOrchestrator()
    o.memory_store = MagicMock()
    monkeypatch.setattr(o, "_prefer_loaded_slot", lambda d, f, r, m: (d, fast, None))
    monkeypatch.setattr(o.context_manager, "build_context", lambda **kw: MagicMock(
        messages=[], system_prompt="sys", retrieved_chunks_used=0, retrieved_chunks_dropped=0, budget_report={}))
    seen = {}

    async def fake_loop(**kwargs):
        assert kwargs.get("auto_budget", False) == (level == "auto" and not fast)
        seen["thinking"] = kwargs.get("thinking")
        yield {"event": "done", "data": {"response": "ok", "tools_used": []}}

    monkeypatch.setattr(o, "_run_provider_stream_loop", fake_loop)
    _ = [ev async for ev in o.run_stream(question, session_id="lvl", chat_mode="FREEFORM",
                                         thinking_level=level)]
    return seen["thinking"]


@pytest.mark.asyncio
async def test_game_reaction_respects_manual_effort(monkeypatch):
    reaction = "The gameplay feels slow"
    assert await _thinking_seen(monkeypatch, "auto", False, reaction) is False
    for level in ("low", "high"):
        assert await _thinking_seen(monkeypatch, level, False, reaction) == level


@pytest.mark.asyncio
async def test_auto_simple_recap_uses_compacted_context_without_extra_reasoning(monkeypatch):
    question = "What did we discuss about at last?"
    monkeypatch.setattr(orch_mod.compaction, "workspace_history", lambda *args: None)
    assert await _thinking_seen(monkeypatch, "auto", False, question) == orch_mod.auto_thinking(question)
    monkeypatch.setattr(orch_mod.compaction, "workspace_history", lambda *args: ([], "Earlier discussion"))
    assert await _thinking_seen(monkeypatch, "auto", False, question) is False
    assert await _thinking_seen(monkeypatch, "high", False, question) == "high"
    detailed = "What did we discuss about the architecture? Evaluate the tradeoffs."
    assert await _thinking_seen(monkeypatch, "auto", False, detailed) == orch_mod.auto_thinking(detailed)


@pytest.mark.asyncio
@pytest.mark.parametrize("level,expected", [("off", False), ("low", "low"), ("high", "high"), (None, None)])
async def test_a_main_turn_takes_the_composer_level(monkeypatch, level, expected):
    assert await _thinking_seen(monkeypatch, level, fast=False) == expected


@pytest.mark.asyncio
async def test_a_fast_turn_ignores_it(monkeypatch):
    assert await _thinking_seen(monkeypatch, "high", fast=True) is None
