from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent.llamacpp_provider import LlamaCppProvider
from app.config import settings

BOLT = {"temperature": 1.0, "top_p": 0.95, "top_k": 0, "min_p": 0.0, "presence_penalty": 0.0}


@pytest.fixture(autouse=True)
def _table(monkeypatch):
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nemotron-3.5-Bolt": BOLT})


def _provider(served: str | None, resolved: str) -> LlamaCppProvider:
    pm = SimpleNamespace(
        served_model=Path(served) if served else None,
        resolve_model_path=lambda kind: (Path(resolved), kind),
    )
    return LlamaCppProvider(process_manager=pm)


def test_a_listed_model_gets_its_makers_sampling():
    p = _provider(None, "models/nemotron-bolt-e4b/NVIDIA-Nemotron-3.5-Bolt-E4B-UD-Q4_K_XL.gguf")
    s = p._get_sampling_parameters(profile="coding", model_kind="main")
    assert (s["temperature"], s["top_p"], s["top_k"]) == (1.0, 0.95, 0)
    assert p._get_sampling_parameters(custom_temp=0.2, model_kind="main")["temperature"] == 0.2


def test_other_models_keep_the_qwen_values():
    p = _provider("models/minicpm5-2b/MiniCPM5-2B-Q4_K_M.gguf", "unused.gguf")
    s = p._get_sampling_parameters(profile="coding", model_kind="main")
    assert (s["temperature"], s["top_k"]) == (0.6, 20)


def test_an_entry_split_by_profile_gives_the_set_for_the_turn(monkeypatch):
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nanbeige4.3": {
        "coding": {"temperature": 1.0, "top_k": 20}, "general": {"temperature": 0.6, "top_k": 20}}})
    p = _provider("models/Nanbeige4.3-3B-GGUF/Nanbeige4.3-3B-Q6_K.gguf", "unused.gguf")
    assert p._get_sampling_parameters(profile="coding", model_kind="main") == {"temperature": 1.0, "top_k": 20}
    assert p._get_sampling_parameters(profile="general", model_kind="main") == {"temperature": 0.6, "top_k": 20}
    monkeypatch.setattr(settings, "llama_sampling_by_model", {"Nanbeige4.3": {"coding": {"temperature": 1.0}}})
    assert p._get_sampling_parameters(profile="general", model_kind="main")["presence_penalty"] == 1.5


def test_the_default_table_has_sparks_makers_values():
    table = type(settings).model_fields["llama_sampling_by_model"].default_factory()
    assert table["Spark-X2.6"]["temperature"] == 1.0 and table["Spark-X2.6"]["top_k"] == 0
