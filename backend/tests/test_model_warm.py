"""Loading the chat model ahead of a message (2026-10-21): POST /models/warm starts the main model in
the background for the Load model button and the first keystroke or mic tap, and never waits or
overrides -- Game mode, voice mode and a busy PC hold it."""
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.remote import remote_route_allowed


class FakeManager:
    def __init__(self, serving=None):
        self.current_model_kind = serving
        self.loads = []
        self.release = asyncio.Event()

    async def health_check(self, timeout=2.0):
        return self.current_model_kind is not None

    def is_running(self):
        return self.current_model_kind is not None

    async def ensure_running(self, model_kind="main"):
        self.loads.append(model_kind)
        await self.release.wait()
        self.current_model_kind = model_kind
        return True


@pytest.fixture
def warm(monkeypatch):
    import app.main as main

    manager = FakeManager()
    monkeypatch.setattr(main, "get_runtime_process_manager", lambda: manager)
    monkeypatch.setattr(main, "_warm_task", None)
    monkeypatch.setattr(main.game_mode, "active", False)

    async def healthy(timeout_seconds=3.0):
        return True, None

    monkeypatch.setattr(main.governor, "wait_until_healthy", healthy)
    return main, manager


def test_the_phone_may_warm_but_not_pick_a_model():
    assert remote_route_allowed("POST", "/models/warm")
    assert not remote_route_allowed("POST", "/models/load")


@pytest.mark.asyncio
async def test_warming_starts_one_background_load_and_returns_at_once(warm):
    main, manager = warm
    assert await main.warm_model() == {"state": "loading"}
    assert await main.warm_model() == {"state": "loading"}  # a second tap joins the load in flight
    await asyncio.sleep(0)
    assert manager.loads == ["main"]
    manager.release.set()
    await main._warm_task
    assert await main.warm_model() == {"state": "ready", "model": "main"}


@pytest.mark.asyncio
async def test_whatever_is_serving_is_left_alone(warm):
    main, manager = warm
    manager.current_model_kind = "fast"
    assert await main.warm_model() == {"state": "ready", "model": "fast"}
    assert manager.loads == []


@pytest.mark.asyncio
@pytest.mark.parametrize("has_foreground_turn", [False, True])
async def test_startup_primes_the_freeform_prefix_after_mcp_is_ready(warm, monkeypatch, has_foreground_turn):
    from app.agent.llamacpp_provider import LlamaCppProvider
    from app.agent.orchestrator import build_system_prompt
    from app.agent.tools.registry import tools_for_space

    main, manager = warm
    provider = MagicMock(spec=LlamaCppProvider)
    provider.chat = AsyncMock()
    monkeypatch.setattr(main, "get_model_provider", lambda: provider)
    monkeypatch.setattr(main.mcp_manager, "get_tool_definitions", lambda: [])
    monkeypatch.setattr(type(main.governor), "is_inferencing", property(lambda self: has_foreground_turn))
    mcp_ready = asyncio.Event()
    mcp = asyncio.create_task(mcp_ready.wait())
    try:
        assert await main._request_model_warmup(mcp_ready=mcp) == {"state": "loading"}
        manager.release.set()
        await asyncio.sleep(0)
        assert manager.loads == ["main"]
        provider.chat.assert_not_awaited()
        mcp_ready.set()
        await main._warm_task
        if has_foreground_turn:
            provider.chat.assert_not_awaited()
            return
        sent = provider.chat.await_args.kwargs
        assert sent["max_tokens"] == 1 and sent["thinking"] is False
        assert sent["tools"] == tools_for_space("FREEFORM")
        assert sent["messages"][0] == {"role": "system", "content": build_system_prompt().strip()}
    finally:
        mcp.cancel()
        await asyncio.gather(mcp, return_exceptions=True)


@pytest.mark.asyncio
async def test_game_mode_holds_the_warm_up(warm, monkeypatch):
    main, manager = warm
    monkeypatch.setattr(main.game_mode, "active", True)
    assert (await main.warm_model())["state"] == "held"
    assert manager.loads == []


@pytest.mark.asyncio
async def test_a_busy_pc_holds_the_warm_up_without_waiting(warm, monkeypatch):
    main, manager = warm
    waited = []

    async def busy(timeout_seconds=3.0):
        waited.append(timeout_seconds)
        return False, "VRAM above threshold"

    monkeypatch.setattr(main.governor, "wait_until_healthy", busy)
    monkeypatch.setattr(main.settings, "governor_enabled", True)
    assert await main.warm_model() == {"state": "held", "reason": "VRAM above threshold"}
    assert waited == [0] and manager.loads == []


def test_the_endpoint_answers(warm):
    main, manager = warm
    manager.current_model_kind = "main"
    assert TestClient(main.app).post("/models/warm").json() == {"state": "ready", "model": "main"}


def test_desktop_startup_signal_requests_priming_and_respects_opt_out(warm, monkeypatch):
    main, _ = warm
    warmup = AsyncMock(return_value={"state": "loading"})
    mcp_ready = object()
    monkeypatch.setattr(main, "_request_model_warmup", warmup)
    monkeypatch.setattr(main.app.state, "startup_mcp_ready", mcp_ready, raising=False)
    monkeypatch.setattr(main.settings, "llama_warm_on_startup", None)
    client = TestClient(main.app)

    assert client.post("/models/warm?startup=true").json() == {"state": "loading"}
    warmup.assert_awaited_once_with(mcp_ready=mcp_ready)

    monkeypatch.setattr(main.settings, "llama_warm_on_startup", False)
    warmup.reset_mock()
    assert client.post("/models/warm?startup=true").json()["state"] == "held"
    warmup.assert_not_awaited()
    assert client.post("/models/warm").json() == {"state": "loading"}
    warmup.assert_awaited_once_with(mcp_ready=None)
