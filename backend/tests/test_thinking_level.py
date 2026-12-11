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


async def _thinking_seen(monkeypatch, level, fast):
    o = orch_mod.AgentOrchestrator()
    o.memory_store = MagicMock()
    monkeypatch.setattr(o, "_prefer_loaded_slot", lambda d, f, r, m: (d, fast, None))
    monkeypatch.setattr(o.context_manager, "build_context", lambda **kw: MagicMock(
        messages=[], system_prompt="sys", retrieved_chunks_used=0, retrieved_chunks_dropped=0, budget_report={}))
    seen = {}

    async def fake_loop(**kwargs):
        seen["thinking"] = kwargs.get("thinking")
        yield {"event": "done", "data": {"response": "ok", "tools_used": []}}

    monkeypatch.setattr(o, "_run_provider_stream_loop", fake_loop)
    _ = [ev async for ev in o.run_stream("what is a turing machine", session_id="lvl", chat_mode="FREEFORM",
                                         thinking_level=level)]
    return seen["thinking"]


@pytest.mark.asyncio
@pytest.mark.parametrize("level,expected", [("off", False), ("low", "low"), ("high", "high"), (None, None)])
async def test_a_main_turn_takes_the_composer_level(monkeypatch, level, expected):
    assert await _thinking_seen(monkeypatch, level, fast=False) == expected


@pytest.mark.asyncio
async def test_a_fast_turn_ignores_it(monkeypatch):
    assert await _thinking_seen(monkeypatch, "high", fast=True) is None
