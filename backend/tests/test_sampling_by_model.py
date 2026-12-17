from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent.llamacpp_provider import LlamaCppProvider
from app.config import settings

BOLT = {"temperature": 1.0, "top_p": 0.95, "top_k": 0, "min_p": 0.0, "presence_penalty": 0.0}


@pytest.fixture(autouse=True)
def _table(monkeypatch):
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nemotron-3.5-Bolt": BOLT})


def _provider(served: str | None, resolved: str) -> LlamaCppProvider:
    pm = SimpleNamespace(
        ensure_running=AsyncMock(return_value=True),
        served_model=Path(served) if served else None,
        resolve_model_path=lambda kind: (Path(resolved), kind),
    )
    return LlamaCppProvider(process_manager=pm)


@pytest.mark.asyncio
async def test_a_listed_model_gets_its_makers_sampling():
    p = _provider("models/nemotron-bolt-e4b/NVIDIA-Nemotron-3.5-Bolt-E4B-UD-Q4_K_XL.gguf", "unused.gguf")
    s, info = await p._request_settings("main", "coding", None, None)
    assert (s["temperature"], s["top_p"], s["top_k"]) == (1.0, 0.95, 0)
    assert info["sampling_source"] == "configured"
    s, _ = await p._request_settings("main", "coding", 0.2, None)
    assert s["temperature"] == 0.2


@pytest.mark.asyncio
@pytest.mark.parametrize("served", [None, "models/minicpm5-2b/MiniCPM5-2B-Q4_K_M.gguf"])
async def test_unknown_server_does_not_inherit_the_selected_models_settings(served):
    p = _provider(served, "Nemotron-3.5-Bolt.gguf")
    s, info = await p._request_settings("main", "coding", None, "high")
    assert (s["temperature"], s["top_k"]) == (0.6, 20)
    assert info["sampling_source"] == "default"
    assert "chat_template_kwargs" not in s


@pytest.mark.asyncio
async def test_an_entry_split_by_profile_gives_the_set_for_the_turn(monkeypatch):
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nanbeige4.3": {
        "coding": {"temperature": 1.0, "top_k": 20}, "general": {"temperature": 0.6, "top_k": 20}}})
    p = _provider("models/Nanbeige4.3-3B-GGUF/Nanbeige4.3-3B-Q6_K.gguf", "unused.gguf")
    coding, _ = await p._request_settings("main", "coding", None, None)
    general, _ = await p._request_settings("main", "general", None, None)
    assert coding == {"temperature": 1.0, "top_k": 20}
    assert general == {"temperature": 0.6, "top_k": 20}
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nanbeige4.3": {"coding": {"temperature": 1.0}}})
    general, info = await p._request_settings("main", "general", None, None)
    assert general["presence_penalty"] == 1.5 and info["sampling_source"] == "default"


def test_the_default_table_has_sparks_makers_values():
    table = type(settings).model_fields["llama_sampling_by_model"].default_factory()
    assert table["Spark-X2.6"]["temperature"] == 1.0 and table["Spark-X2.6"]["top_k"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True])
async def test_first_request_uses_served_file_after_switch(monkeypatch, stream):
    from contextlib import asynccontextmanager
    import httpx
    provider = _provider("old.gguf", "selected.gguf")
    pm = provider.process_manager
    async def load(model_kind):
        pm.served_model = Path("Spark-X2.6-4B-Q4_K_M.gguf")
        pm.served_ctx_size = 16384
        pm.launch_adjustment = {"step": "fallback"}
        return True
    pm.ensure_running = load
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"old": {"temperature": 0.4}, "Spark-X2.6": BOLT})
    sent = []
    async def post(client, url, *, json, headers):
        sent.append(json)
        return httpx.Response(200, json={"choices": []})
    @asynccontextmanager
    async def events(client, method, url, *, json, headers):
        sent.append(json)
        yield httpx.Response(200, content=b'data: [DONE]\n\n')
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(httpx.AsyncClient, "stream", events)
    if stream:
        result = [e async for e in provider.stream_chat(messages=[], model="main", thinking="low")]
        info = result[-1]["raw"]["inference"]
        assert info["model"] == pm.served_model.name and info["context"] == 16384 and info["fallback"]
        assert info["quantization"] == "Q4_K_M"
        assert info["requested_reasoning_budget_tokens"] is None
    else:
        await provider.chat(messages=[], model="main", thinking="low")
    assert sent[0]["temperature"] == 1.0
    assert sent[0]["chat_template_kwargs"]["reasoning_effort"] == "low"


@pytest.mark.asyncio
async def test_retry_drops_the_previous_files_template_and_sampling(monkeypatch):
    import httpx

    provider = _provider("Spark-X2.6.gguf", "Spark-X2.6.gguf")
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Spark-X2.6": BOLT})
    sent = []

    async def post(client, url, *, json, headers):
        sent.append(json)
        if len(sent) == 1:
            provider.process_manager.served_model = Path("unknown.gguf")
            raise httpx.ConnectError("server restarted")
        return httpx.Response(200, json={"choices": []})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    await provider.chat(messages=[], model="main", thinking="high")
    assert sent[0]["top_k"] == 0 and "chat_template_kwargs" in sent[0]
    assert sent[1]["top_k"] == 20 and "chat_template_kwargs" not in sent[1]
