"""The stream loop always ends with an answer: rounds spent or a repeated call -> one answer round."""
from unittest.mock import MagicMock

import pytest

from app.agent import orchestrator as orch_mod
from app.agent.permissions import ChatMode
from app.agent.tool_errors import NEXT_STEP
from app.agent.tools import registry
from app.agent.validator import CallHistory
from test_orchestrator_tool_turns import ScriptedProvider, _text_turn
from test_taint import _call


def _orch():
    o = orch_mod.AgentOrchestrator()
    o.memory_store = MagicMock()
    return o


async def _run(provider, tmp_path, max_iterations=5):
    o = _orch()
    return [ev async for ev in o._run_provider_stream_loop(
        provider=provider, session_id="loop-guard", model="main", system_prompt="sys", tools=[registry.web_search],
        conversation_messages=[{"role": "user", "content": "who made wukong?"}], chat_mode=ChatMode.WORKSPACE,
        workspace_path=tmp_path, max_iterations=max_iterations)]


@pytest.mark.asyncio
@pytest.mark.parametrize("auto, count, expected", [(True, 1, 256), (True, 6, 256), (False, 6, None)])
async def test_auto_drive_budget_survives_survey_completion(tmp_path, monkeypatch, auto, count, expected):
    from app.agent.llamacpp_provider import LlamaCppProvider

    requests = []

    async def capture(**kwargs):
        requests.append(kwargs)
        for event in _text_turn("I found game folders on drive D."):
            yield event

    provider = MagicMock(spec=LlamaCppProvider)
    provider.stream_chat = capture
    monkeypatch.setattr(orch_mod.settings, "llama_reasoning_budget", 256)
    history = [{"tool": "list_directory", "args": {"directory_path": f"D:/{i}" if i else "D:/"},
                "status": "success", "result": "Games"} for i in range(count)]
    events = [event async for event in _orch()._run_provider_stream_loop(
        provider=provider, model="main", session_id="drive-survey", system_prompt="sys",
        tools=[registry.list_directory], workspace_path=tmp_path, prior_tools=history,
        conversation_messages=[{"role": "user", "content": "Find games on my drives"}],
        thinking="high", auto_budget=auto)]
    assert events[-1]["event"] == "done"
    assert len(requests) == 1
    assert requests[0].get("reasoning_budget") == expected
    assert (requests[0]["messages"][-1]["content"] == orch_mod._DRIVE_SCAN_NOTE) == (auto and count == 1)


@pytest.mark.asyncio
async def test_standalone_definition_streams_even_when_a_topic_keyword_routes_to_tools(tmp_path):
    chunks = ["A GPU", " is a processor."]
    reply = [{"event": "text_delta", "content": chunk} for chunk in chunks]
    reply += _text_turn("".join(chunks))[1:]
    provider = ScriptedProvider([reply])
    question = "What is a GPU?"
    assert orch_mod.looks_like_action(question)
    events = [event async for event in _orch()._run_provider_stream_loop(
        provider=provider, session_id="gpu-definition", model="main", system_prompt="sys",
        tools=[registry.get_system_status], workspace_path=tmp_path,
        conversation_messages=[{"role": "user", "content": question}])]
    assert [event["data"]["delta"] for event in events if event["event"] == "token"] == chunks
    assert events[-1]["data"]["response"] == "".join(chunks)


@pytest.mark.asyncio
@pytest.mark.parametrize(("question", "tool", "args", "answer"), [
    ("What is GPU usage?", "get_system_status", {}, "GPU usage is 25%."),
    ("What is a GPU? How much VRAM is in use?", "get_system_status", {}, "VRAM use is 2 GB."),
    ("Save this note in note.md.", "write_file",
     {"file_path": "note.md", "content": "A note."}, "I saved note.md."),
])
async def test_tool_reply_waits_for_the_tool_result(tmp_path, monkeypatch, question, tool, args, answer):
    monkeypatch.setitem(registry.TOOL_FUNCTIONS, tool, lambda **_: "Success")
    call = _call("c1", tool, args)
    if tool == "write_file":
        call.insert(0, {"event": "text_delta", "content": answer})
        call[-1]["raw"]["content"] = answer
    provider = ScriptedProvider([call, _text_turn(answer)])
    events = [event async for event in _orch()._run_provider_stream_loop(
        provider=provider, session_id="tool-reply", model="main", system_prompt="sys",
        tools=[getattr(registry, tool)], workspace_path=tmp_path,
        conversation_messages=[{"role": "user", "content": question}])]
    relevant = [event["event"] for event in events if event["event"] in {"token", "tool_end"}]
    assert relevant == ["tool_end", "token"]
    assert events[-1]["data"]["response"] == answer


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["What is a GPU?", "What does GPU mean?", "And what does HTTP 403 mean?"])
async def test_definition_skips_model_tool_calls_and_keeps_the_cached_tool_list(tmp_path, monkeypatch, question):
    from app.agent import training_log
    from app.memory.store import MemoryStore

    monkeypatch.setattr(training_log, "LOG_PATH", tmp_path / "training.jsonl")
    executed = []

    def system_status(**kwargs):
        executed.append(kwargs)
        return "VRAM use is 2 GB."

    monkeypatch.setitem(registry.TOOL_FUNCTIONS, "get_system_status", system_status)
    definition_call = _call("definition", "get_system_status", {})
    definition_call.insert(0, {"event": "tool_draft", "tool": "get_system_status", "args_delta": "{}"})
    provider = ScriptedProvider([
        definition_call, _text_turn("A GPU is a processor."),
        _call("status", "get_system_status", {}), _text_turn("VRAM use is 2 GB."),
    ])
    orch = orch_mod.AgentOrchestrator(provider=provider, memory_store=MemoryStore(db_path=str(tmp_path / "chat.db")))

    definition = [event async for event in orch.run_stream(
        question, session_id="definition-guard", requested_model="main", chat_mode=ChatMode.FREEFORM)]
    assert not executed
    assert not {"tool_draft", "tool_start", "tool_end"} & {event["event"] for event in definition}
    assert definition[-1]["data"]["response"] == "A GPU is a processor."
    initial = provider.calls[0]["messages"]
    assert "Answer this standalone definition from general knowledge" in initial[-1]["content"]

    status = [event async for event in orch.run_stream(
        "How much VRAM is in use?", session_id="status-guard", requested_model="main", chat_mode=ChatMode.FREEFORM)]
    assert len(executed) == 1
    assert status[-1]["data"]["tools_used"][0]["status"] == "success"
    assert provider.calls[2]["tools"] == provider.calls[0]["tools"]
    assert provider.calls[2]["messages"][0] == initial[0]


@pytest.mark.asyncio
async def test_recap_retry_preserves_question_without_allowing_action_claim(tmp_path):
    question = "What did we discuss last?"
    provider = ScriptedProvider([_text_turn("I ran the web guides and recommended a build."),
                                 _text_turn("We discussed Wuchang builds.")])
    events = [ev async for ev in _orch()._run_provider_stream_loop(
        provider=provider, session_id="recap", model="main", system_prompt="sys",
        tools=[registry.read_file], workspace_path=tmp_path,
        conversation_messages=[{"role": "user", "content": question}])]
    assert question in provider.calls[1]["messages"][-1]["content"]
    assert events[-1]["data"]["response"] == "We discussed Wuchang builds."


@pytest.mark.asyncio
async def test_definition_claim_retry_still_asks_for_the_definition(tmp_path):
    question = "What does HTTP 404 mean?"
    provider = ScriptedProvider([_text_turn("The resource has been moved or deleted."),
                                 _text_turn("HTTP 404 means Not Found.")])
    events = [ev async for ev in _orch()._run_provider_stream_loop(
        provider=provider, session_id="definition-claim", model="main", system_prompt="sys",
        tools=[registry.read_file], workspace_path=tmp_path, definition_only=True,
        conversation_messages=[{"role": "user", "content": question}])]
    assert question in provider.calls[1]["messages"][-1]["content"]
    assert events[-1]["data"]["response"] == "HTTP 404 means Not Found."
    assert not any(ev["event"] == "tool_start" for ev in events)


@pytest.mark.parametrize(("message", "args", "status", "expected"), [
    ("what we have for today", {"action": "agenda", "when": "today"}, "success", True),
    ("What's on my calendar today?", {}, "success", True),
    ("what we have for today", {"action": "agenda", "when": "today"}, "error", False),
    ("what we have for today", {"title": "Meeting", "when": "today"}, "success", False),
    ("what we have for today", {"action": "agenda", "when": "this week"}, "success", False),
    ("what we have for today and which meeting should I move?", {"action": "agenda"}, "success", False),
])
def test_short_reasoning_budget_is_limited_to_successful_daily_agendas(message, args, status, expected):
    result = {"tool": "calendar", "args": args, "status": status}
    assert not orch_mod._has_daily_agenda_result(message, [])
    assert not orch_mod._has_daily_agenda_result(message, [result, result])
    assert orch_mod._has_daily_agenda_result(message, [result]) is expected


@pytest.fixture(autouse=True)
def _fake_search(monkeypatch):
    monkeypatch.setitem(registry.TOOL_FUNCTIONS, "web_search", lambda query, **_: f"results for {query}")


@pytest.mark.asyncio
async def test_spent_rounds_end_with_an_answer_not_silence(tmp_path):
    turns = [_call(f"c{i}", "web_search", {"query": f"wukong studio {i}"}) for i in range(3)]
    p = ScriptedProvider(turns + [_text_turn("Game Science made it.")])
    events = await _run(p, tmp_path, max_iterations=3)
    assert events[-1]["event"] == "done" and events[-1]["data"]["response"] == "Game Science made it."
    assert p.calls[-1]["messages"][-1]["content"] == orch_mod._NUDGE_FINAL
    assert len([e for e in events if e["event"] == "tool_end"]) == 3
    assert "rounds-spent" in events[-1]["data"]["metrics"]["nets"]


@pytest.mark.asyncio
async def test_a_repeated_call_is_not_run_again_and_the_model_answers(tmp_path):
    same = {"query": "wukong studio"}
    p = ScriptedProvider([_call("c1", "web_search", same), _call("c2", "web_search", same),
                          _text_turn("It was Game Science.")])
    events = await _run(p, tmp_path)
    assert len([e for e in events if e["event"] == "tool_end"]) == 1
    assert p.calls[-1]["messages"][-1]["content"] == orch_mod._NUDGE_REPEAT
    assert events[-1]["data"]["response"] == "It was Game Science."
    assert "duplicate action loop" not in "".join(e["data"].get("delta", "") for e in events if e["event"] == "token")


@pytest.mark.asyncio
async def test_a_tool_call_in_the_answer_round_falls_back_to_plain_prose(tmp_path):
    p = ScriptedProvider([_call("c1", "web_search", {"query": "a"}), _call("c2", "web_search", {"query": "b"})])
    events = await _run(p, tmp_path, max_iterations=1)
    assert events[-1]["event"] == "done" and events[-1]["data"]["response"] == "prose fallback"
    assert p.calls[-1].get("chat")  # the plain completion


# --- result hints (PLAN 4.15 #4) ---

def _tool_messages(provider):
    return [m["content"] for m in provider.calls[-1]["messages"] if m.get("role") == "tool"]


@pytest.mark.asyncio
async def test_a_failed_call_gets_its_next_step_and_a_second_alike_failure_the_stop_line(tmp_path, monkeypatch):
    monkeypatch.setitem(registry.TOOL_FUNCTIONS, "web_search",
                        lambda query, **_: f"Error: tool 'web_search' got no page for {query}: not found")
    p = ScriptedProvider([_call("c1", "web_search", {"query": "a"}), _call("c2", "web_search", {"query": "b"}),
                          _text_turn("I couldn't find it.")])
    events = await _run(p, tmp_path)
    first, second = _tool_messages(p)
    assert first.endswith(NEXT_STEP["not_found"])
    assert "failed the same way twice this turn" in second
    # the card shows the tool's own text, not the hint
    cards = [e["data"]["result"] for e in events if e["event"] == "tool_end"]
    assert all("Next:" not in c and "twice" not in c for c in cards)
    assert events[-1]["data"]["metrics"]["nets"].count("result-hint") == 2


@pytest.mark.asyncio
async def test_the_third_web_lookup_asks_for_an_answer_but_still_runs(tmp_path):
    turns = [_call(f"c{i}", "web_search", {"query": f"q{i}"}) for i in range(3)]
    p = ScriptedProvider(turns + [_text_turn("Here is what I found.")])
    await _run(p, tmp_path)
    results = _tool_messages(p)
    assert [r.startswith("results for q") for r in results] == [True, True, True]  # nothing refused
    assert "web lookups this turn" not in results[1]
    assert "3 web lookups this turn" in results[2]


@pytest.mark.asyncio
async def test_a_successful_call_gets_no_hint(tmp_path):
    p = ScriptedProvider([_call("c1", "web_search", {"query": "a"}), _text_turn("The results say a.")])
    await _run(p, tmp_path)
    assert _tool_messages(p) == ["results for a"]


def test_counts_survive_a_parked_turn():
    """CallHistory is what paused_turns parks and restores, so a resumed turn keeps counting."""
    h = CallHistory(window=3)
    h.hint_for("web_search", "r1")
    h.hint_for("research", "r2")
    assert "3 web lookups" in h.hint_for("web_search", "r3")
    assert h.hint_for("read_file", "Error: 'x' does not exist.") == NEXT_STEP["not_found"]
    assert "twice" in h.hint_for("read_file", "Error: 'y' does not exist.")
    assert h.hint_for("read_file", "x", invalid_args=True) == NEXT_STEP["bad_input"]



# --- a claim in the out-of-rounds answer (PLAN 4.36) ---

class _RecordingChat(ScriptedProvider):
    """Also records what the plain completion was sent."""

    async def chat(self, *args, **kwargs):
        self.calls.append({"chat": True, "messages": [dict(m) for m in kwargs.get("messages", [])]})
        return {"message": {"role": "assistant", "content": "I haven't written that file."}}


@pytest.mark.asyncio
async def test_an_unbacked_file_claim_after_the_rounds_run_out_is_corrected(tmp_path):
    # 2026-11-09: out of rounds after reads, Spark said "I have written the detailed report to ..." -- no file existed.
    claim = "I have written the detailed report to `report.md`."
    p = _RecordingChat([_call("c1", "web_search", {"query": "a"}), _text_turn(claim)])
    events = await _run(p, tmp_path, max_iterations=1)
    done = events[-1]["data"]
    assert p.calls[-1].get("chat") and "Nothing in this turn changed the file" in p.calls[-1]["messages"][-1]["content"]
    assert done["response"] == "I haven't written that file."
    assert "".join(e["data"].get("delta", "") for e in events if e["event"] == "token") == done["response"]
    assert "claim-checked" in done["metrics"]["nets"]


@pytest.mark.asyncio
async def test_an_out_of_rounds_answer_without_a_claim_is_left_alone(tmp_path):
    p = _RecordingChat([_call("c1", "web_search", {"query": "a"}), _text_turn("Game Science made it.")])
    events = await _run(p, tmp_path, max_iterations=1)
    assert events[-1]["data"]["response"] == "Game Science made it."
    assert not any(c.get("chat") for c in p.calls)


@pytest.mark.asyncio
async def test_a_call_cut_off_at_the_length_cap_is_sent_back_not_run(tmp_path):
    # 2026-11-09: a whole book report in one write_file hit the reply cap and arrived with no arguments.
    cut = [{"event": "tool_call", "tool_call": {"id": "c1", "type": "function", "cut_off": 31000,
                                               "function": {"name": "web_search", "arguments": {}}}},
           {"event": "done", "raw": {"content": "", "reasoning": "", "tool_calls": None}}]
    p = ScriptedProvider([cut, _text_turn("Done in parts.")])
    events = await _run(p, tmp_path)
    assert not [e for e in events if e["event"] in ("tool_start", "confirmation_required")]
    note = p.calls[1]["messages"][-1]["content"]
    assert "cut off at the reply length limit after 31,000 characters" in note and "patch_file" in note
    assert "cut-off" in events[-1]["data"]["metrics"]["nets"]


def test_a_skill_can_ask_for_more_rounds():
    from app.skills.loader import SkillsLoader

    [skill] = SkillsLoader().match_skills("Do the book review of lonely.pdf")
    assert skill.name == "long_review" and skill.rounds == 17


@pytest.mark.asyncio
async def test_review_coverage_survives_append_approval(tmp_path):
    from app.agent import paused_turns

    (tmp_path / "book.txt").write_text("First line\nSecond line\n", encoding="utf-8")
    provider = ScriptedProvider([
        _call("r1", "read_file", {"file_path": "book.txt", "start_line": 1, "end_line": 1}),
        _call("w1", "write_file", {"file_path": "report.md", "content": "First\n<!-- reviewed lines 1-1 -->"}),
        _call("r2", "read_file", {"file_path": "book.txt", "start_line": 2, "end_line": 2}),
        _call("w2", "write_file", {"file_path": "report.md", "overwrite": True,
                                   "content": "First\n<!-- reviewed lines 1-1 -->\nSecond\n<!-- reviewed lines 2-2 -->"}),
        _text_turn("Here is the report."),
    ])
    orch = _orch()
    options = dict(provider=provider, session_id="review-append", model="main", system_prompt="sys",
                   tools=[registry.read_file, registry.write_file], workspace_path=tmp_path,
                   active_skills=["long_review"],
                   conversation_messages=[{"role": "user", "content": "Proofread book.txt into report.md"}])
    events = [event async for event in orch._run_provider_stream_loop(**options)]
    assert events[-1]["event"] == "confirmation_required"
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == "First\n<!-- reviewed lines 1-1 -->"
    [card] = events[-1]["data"]["pending_confirmations"]
    assert card["args"]["append"] is True and card["args"]["overwrite"] is False
    assert card["args"]["content"] == "Second\n<!-- reviewed lines 2-2 -->"
    ids = [card["action_id"]]
    parked = paused_turns.take(options["session_id"], ids)
    assert parked is not None
    options["conversation_messages"] = parked.messages
    resumed = [event async for event in orch._run_provider_stream_loop(
        **options, approved_action_ids=ids, resume=parked)]
    assert "source lines 1–2" in resumed[-1]["data"]["response"]
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == (
        "First\n<!-- reviewed lines 1-1 -->\nSecond\n<!-- reviewed lines 2-2 -->"
    )


@pytest.mark.asyncio
async def test_review_reports_partial_coverage_when_spark_stops_early(tmp_path):
    (tmp_path / "book.txt").write_text("First line\n" * 81, encoding="utf-8")
    provider = ScriptedProvider([
        _call("r1", "read_file", {"file_path": "book.txt"}),
        _call("w1", "write_file", {"file_path": "report.md", "content": "First\n<!-- reviewed lines 1-80 -->"}),
        _text_turn("I reviewed the entire book."),
        _text_turn("I reviewed the entire book."),
    ])
    events = [event async for event in _orch()._run_provider_stream_loop(
        provider=provider, session_id="review-partial", model="main", system_prompt="sys",
        tools=[registry.read_file, registry.write_file], workspace_path=tmp_path,
        active_skills=["long_review"],
        conversation_messages=[{"role": "user", "content": "Proofread book.txt into report.md"}])]
    response = events[-1]["data"]["response"]
    assert "Review incomplete" in response and "Unverified source lines: 81" in response
    assert "entire book" not in response
    assert "Read the next source batch from line 81" in provider.calls[-1]["messages"][-1]["content"]
    read = next(e for e in events if e["event"] == "tool_start")
    assert read["data"]["args"]["end_line"] == 80
    [source] = [message["content"] for message in provider.calls[1]["messages"] if message.get("role") == "tool"]
    assert "1 | First line\n" in source and "80 | First line\n" in source


def test_review_can_save_contiguous_reads_but_cannot_count_a_truncated_batch(tmp_path):
    from app.agent.review_progress import ReviewProgress

    review = ReviewProgress(str(tmp_path))
    messages = []
    for call_id, first, last, cut in [("r1", 1, 80, False), ("r2", 81, 85, False), ("r3", 86, 100, True)]:
        result = f"[Lines {first}-{last} of 100 in 'book.pdf']\nText"
        review.record("read_file", {"file_path": "book.pdf", "start_line": first}, result, True, cut, call_id)
        messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
    review.check_context(messages)
    review.record("write_file", {"file_path": "report.md",
                                 "content": "<!-- reviewed lines 1-80 -->\n<!-- reviewed lines 81-85 -->"},
                  "Saved", True, False, "w1")
    assert review.saved_through == 85
    review.record("write_file", {"file_path": "report.md", "append": True, "content": "<!-- reviewed lines 86-100 -->"},
                  "Saved", True, False, "w2")
    assert review.saved_through == 85 and "Unverified source lines: 86–100" in review.status()


@pytest.mark.asyncio
async def test_review_rejects_a_gapped_overwrite_before_asking_for_approval(tmp_path):
    (tmp_path / "book.txt").write_text("First line\nSecond line\n", encoding="utf-8")
    prior = tmp_path / "report.md"
    prior.write_text("Prior report", encoding="utf-8")
    provider = ScriptedProvider([
        _call("r1", "read_file", {"file_path": "book.txt"}),
        _call("w1", "write_file", {"file_path": "report.md", "overwrite": True,
                                  "content": "Second\n<!-- reviewed lines 2-2 -->"}),
        _call("w2", "write_file", {"file_path": "second.md", "overwrite": False,
                                  "content": "Both\n<!-- reviewed lines 1-2 -->"}),
        _text_turn("The report is ready."),
    ])
    events = [event async for event in _orch()._run_provider_stream_loop(
        provider=provider, session_id="review-gap", model="main", system_prompt="sys",
        tools=[registry.read_file, registry.write_file], workspace_path=tmp_path,
        active_skills=["long_review"],
        conversation_messages=[{"role": "user", "content": "Proofread book.txt again and save the findings."}])]
    assert not any(event["event"] == "confirmation_required" for event in events)
    assert prior.read_text(encoding="utf-8") == "Prior report"
    assert "source lines 1–2 in `second.md`" in events[-1]["data"]["response"]
    assert any("Save only contiguous source lines" in item["result"] for item in events[-1]["data"]["tools_used"])


@pytest.mark.parametrize(("prompt", "expected"), [
    ("Read book.pdf and then save it somewhere in your memory first", True),
    ("Can you remember this report?", True),
    ("How can I save this PDF to memory?", False),
    ("Did you save this PDF to memory?", False),
    ("Read this PDF, but don't save it to memory.", False),
    ("Save my preferred work hours in memory.", False),
])
def test_explicit_document_memory_requests(prompt, expected):
    assert orch_mod.document_memory_request(prompt) is expected


@pytest.mark.asyncio
@pytest.mark.parametrize("saved", [True, False])
async def test_document_memory_completion_uses_the_tool_receipt(tmp_path, monkeypatch, saved):
    result = "Remembered [12ab34cd] about the user." if saved else "Error: could not save"
    monkeypatch.setitem(registry.TOOL_FUNCTIONS, "remember", lambda **_: result)
    claim = _text_turn("I saved it to memory (ID 00000000).")
    first = _call("m1", "remember", {"content": "Notes on the sample report"}) if saved else claim
    provider = ScriptedProvider([first, claim])
    events = [ev async for ev in _orch()._run_provider_stream_loop(
        provider=provider, session_id=f"memory-receipt-{saved}", model="main", system_prompt="sys",
        tools=[registry.remember], conversation_messages=[{"role": "user", "content": "Save this report in memory."}],
        chat_mode=ChatMode.WORKSPACE, workspace_path=tmp_path)]
    done = events[-1]["data"]["response"]
    assert "00000000" not in done
    expected = "12ab34cd" if saved else "couldn’t verify"
    assert expected in done


@pytest.mark.asyncio
async def test_narrow_review_does_not_run_tools_it_did_not_offer(tmp_path, monkeypatch):
    monkeypatch.setattr(orch_mod.settings, "narrow_review_tools", True)
    provider = ScriptedProvider([
        _call("c1", "web_search", {"query": "test"}),
        _text_turn("I can review the local PDF."),
    ])
    events = [ev async for ev in _orch()._run_provider_stream_loop(
        provider=provider, session_id="review-unoffered", model="main", system_prompt="sys",
        tools=[registry.read_file, registry.write_file, registry.find_files], workspace_path=tmp_path,
        active_skills=["long_review"],
        conversation_messages=[{"role": "user", "content": "Proofread book.pdf into report.md."}])]
    [tool] = events[-1]["data"]["tools_used"]
    assert tool["status"] == "error" and "Tool unavailable for this review" in tool["result"]
