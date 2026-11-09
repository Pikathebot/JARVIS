"""
Image captioner sidecar: images become descriptions for models that cannot see, the sidecar
is left alone by the llama-server sweep, and it never shows up as a chat model.
"""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app.agent import captioner as mod
from app.agent.captioner import ImageCaptioner, is_image_attachment
from app.agent.model_catalog import ModelCatalog
from app.config import settings

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da"
    "6364f8cfc00000030101009cd0f9a10000000049454e44ae426082"
)


class FakeLlamaServer(BaseHTTPRequestHandler):
    """Just enough of llama-server's OpenAI-compatible surface to answer one caption."""

    seen: list[dict] = []

    def log_message(self, *args):  # silence
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeLlamaServer.seen.append(body)
        payload = {"choices": [{"message": {"content": "A red circle on a blue background with the word JARVIS."}}]}
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def fake_server():
    FakeLlamaServer.seen = []
    server = HTTPServer(("127.0.0.1", 0), FakeLlamaServer)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture
def captioner(tmp_path, fake_server, monkeypatch):
    model = tmp_path / "captioner" / "SmolVLM.gguf"
    model.parent.mkdir()
    model.write_bytes(b"gguf")
    (model.parent / "mmproj-SmolVLM.gguf").write_bytes(b"gguf")
    monkeypatch.setattr(settings, "captioner_enabled", True)
    c = ImageCaptioner(model_path=str(model), port=fake_server, idle_seconds=0)

    # The fake server is already "running": pretend the process is up.
    class Proc:
        pid = 424242

        def poll(self):
            return None

    c._process = Proc()
    return c


@pytest.fixture
def image(tmp_path):
    p = tmp_path / "shot.png"
    p.write_bytes(PNG)
    return p


def test_projector_is_found_beside_the_model(tmp_path):
    model = tmp_path / "m.gguf"
    model.write_bytes(b"x")
    (tmp_path / "mmproj-m.gguf").write_bytes(b"x")

    assert ImageCaptioner(model_path=str(model)).mmproj_path == tmp_path / "mmproj-m.gguf"
    assert ImageCaptioner(model_path=str(tmp_path / "nope" / "m.gguf")).mmproj_path is None


def test_unavailable_without_files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "captioner_enabled", True)
    assert ImageCaptioner(model_path=str(tmp_path / "missing.gguf")).available is False


def test_disabled_by_setting(captioner, monkeypatch):
    monkeypatch.setattr(settings, "captioner_enabled", False)
    assert captioner.available is False


def test_is_image_attachment_by_extension():
    assert is_image_attachment({"filename": "a.PNG"})
    assert is_image_attachment({"path": "x/y.webp"})
    assert not is_image_attachment({"filename": "notes.md"})


@pytest.mark.asyncio
async def test_describe_sends_the_image_as_a_data_uri(captioner, image):
    text = await captioner.describe(image)

    assert text == "A red circle on a blue background with the word JARVIS."
    body = FakeLlamaServer.seen[0]
    parts = body["messages"][0]["content"]
    assert parts[0]["type"] == "text"
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


@pytest.mark.asyncio
async def test_annotate_turns_images_into_attachment_text_and_leaves_the_rest(captioner, image, tmp_path):
    notes = tmp_path / "notes.md"
    notes.write_text("hi")
    attachments = [
        {"id": "1", "filename": "shot.png", "path": str(image)},
        {"id": "2", "filename": "notes.md", "path": str(notes)},
    ]

    out = await captioner.annotate(attachments)

    assert out[1] == attachments[1]
    assert out[0]["path"] == str(image)
    assert out[0]["content"].startswith("Image contents (as seen by a vision model")
    assert "A red circle on a blue background with the word JARVIS." in out[0]["content"]


@pytest.mark.asyncio
async def test_annotate_keeps_an_image_it_could_not_describe(captioner, tmp_path):
    attachments = [{"id": "1", "filename": "gone.png", "path": str(tmp_path / "gone.png")}]

    assert await captioner.annotate(attachments) == attachments


@pytest.mark.asyncio
async def test_annotate_is_a_no_op_when_unavailable(captioner, image, monkeypatch):
    monkeypatch.setattr(settings, "captioner_enabled", False)
    attachments = [{"id": "1", "filename": "shot.png", "path": str(image)}]

    assert await captioner.annotate(attachments) is attachments
    assert FakeLlamaServer.seen == []


@pytest.mark.asyncio
async def test_annotate_caps_images_per_turn(captioner, image):
    captioner.max_images_per_turn = 1
    attachments = [{"filename": "a.png", "path": str(image)}, {"filename": "b.png", "path": str(image)}]

    out = await captioner.annotate(attachments)

    assert "content" in out[0] and "content" not in out[1]
    assert len(FakeLlamaServer.seen) == 1


def test_context_manager_prefers_the_description_over_the_path(memory_test_env_or_none=None):
    from app.memory.context_manager import ContextManager

    cm = ContextManager.__new__(ContextManager)
    fname, content = cm._read_attachment_content(
        {"filename": "shot.png", "path": "C:/x/shot.png", "content": "[Image described]\nA circle."}
    )
    assert fname == "shot.png" and content.endswith("A circle.")


def test_sweep_leaves_protected_pids_alone(monkeypatch):
    from app.agent import runtime_process_manager as rpm

    class P:
        def __init__(self, pid):
            self.pid = pid
            self.info = {"pid": pid, "name": "llama-server.exe"}
            self.terminated = False

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            pass

    procs = [P(1), P(2)]
    monkeypatch.setattr(rpm.psutil if hasattr(rpm, "psutil") else __import__("psutil"), "process_iter", lambda attrs=None: procs)
    rpm.PROTECTED_PIDS.add(2)
    try:
        manager = rpm.RuntimeProcessManager()
        asyncio.run(manager._stop_internal(sweep_all=True))
    finally:
        rpm.PROTECTED_PIDS.discard(2)

    assert [p.terminated for p in procs] == [True, False]


def test_catalogue_hides_the_captioner_folder(tmp_path):
    (tmp_path / "qwen").mkdir()
    (tmp_path / "qwen" / "Qwen3.5-4B.gguf").write_bytes(b"x")
    (tmp_path / "captioner").mkdir()
    (tmp_path / "captioner" / "SmolVLM.gguf").write_bytes(b"x")
    (tmp_path / "captioner" / "mmproj-SmolVLM.gguf").write_bytes(b"x")

    catalog = ModelCatalog(models_dir=tmp_path, state_path=tmp_path / "models.json")

    assert [m.name for m in catalog.discover()] == ["Qwen3.5-4B"]
    assert catalog.projectors() == []


def test_status_reports_files_relative_to_the_repo(captioner):
    status = captioner.status()
    assert status["running"] is True
    assert status["port"] == captioner.port


# ------------------------------------------------------- vision-aware routing

def _orchestrator_stub():
    from app.agent.orchestrator import AgentOrchestrator
    return AgentOrchestrator.__new__(AgentOrchestrator)


class _Decision:
    def __init__(self, model="fast", provider="llama_cpp"):
        self.model, self.provider, self.mode, self.reason = model, provider, "normal", "r"


def test_image_turn_moves_from_a_blind_fast_slot_to_a_seeing_main(monkeypatch):
    from app.agent import runtime_process_manager as rpm

    class M:
        def has_vision(self, slot):
            return slot == "main"

    monkeypatch.setattr(rpm, "get_runtime_process_manager", lambda: M())
    decision, is_fast = _orchestrator_stub()._prefer_seeing_slot(
        _Decision(), True, [{"filename": "shot.png", "path": "x/shot.png"}]
    )
    assert decision.model == "main" and is_fast is False


def test_image_turn_stays_on_a_fast_slot_that_can_see(monkeypatch):
    from app.agent import runtime_process_manager as rpm

    class M:
        def has_vision(self, slot):
            return True

    monkeypatch.setattr(rpm, "get_runtime_process_manager", lambda: M())
    decision, is_fast = _orchestrator_stub()._prefer_seeing_slot(
        _Decision(), True, [{"filename": "shot.png", "path": "x/shot.png"}]
    )
    assert decision.model == "fast" and is_fast is True


def test_text_only_turns_and_cloud_turns_are_not_rerouted(monkeypatch):
    o = _orchestrator_stub()
    d, f = o._prefer_seeing_slot(_Decision(), True, [{"filename": "notes.md", "path": "n.md"}])
    assert d.model == "fast" and f is True
    d, f = o._prefer_seeing_slot(_Decision(provider="openrouter"), True, [{"filename": "a.png", "path": "a.png"}])
    assert d.model == "fast" and f is True


# --- PLAN 4.30 (2026-11-09): the user's question goes to the sidecar, and the caption outlives its turn ---

def test_question_prompt_carries_the_question_and_falls_back_without_one():
    assert mod.question_prompt("  what's the   error? ") .startswith('The user asks about this image: "what\'s the error?"')
    assert mod.question_prompt("") == mod.DEFAULT_PROMPT


@pytest.mark.asyncio
async def test_annotate_asks_the_sidecar_the_users_question(captioner, image):
    await captioner.annotate([{"filename": "shot.png", "path": str(image)}], "which line is the error on?")

    prompt = FakeLlamaServer.seen[0]["messages"][0]["content"][0]["text"]
    assert '"which line is the error on?"' in prompt


def test_image_captions_keeps_described_images_only():
    from app.agent.orchestrator import AgentOrchestrator

    captions = AgentOrchestrator._image_captions([
        {"filename": "shot.png", "path": "a/shot.png", "content": "Image contents: a red circle."},
        {"filename": "gone.png", "path": "a/gone.png"},
        {"filename": "notes.md", "path": "a/notes.md", "content": "a long document"},
    ])
    assert captions == "[Attached image: shot.png]\nImage contents: a red circle."
    assert AgentOrchestrator._image_captions([]) is None


def _cm_over(store):
    from app.memory.context_manager import ContextManager
    return ContextManager(memory_store=store)


@pytest.mark.parametrize("ephemeral", [False, True])
def test_a_stored_caption_rides_on_its_user_turn_in_a_later_turn(tmp_path, ephemeral):
    from sqlmodel import SQLModel, Session, create_engine
    from app.memory.store import MemoryStore
    from app.memory.ephemeral import EphemeralMemoryStore, EphemeralRegistry

    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    store = MemoryStore(session_factory=lambda: Session(engine))
    if ephemeral:
        store = EphemeralMemoryStore(store, registry=EphemeralRegistry())
    store.get_or_create_session("s1", chat_mode="FREEFORM")
    store.append_message("s1", role="user", content="what's the error?",
                         attachment_text="[Attached image: shot.png]\nTypeError on line 42.")
    store.append_message("s1", role="assistant", content="A TypeError.")

    rows = store.get_messages("s1")
    assert rows[0]["content"] == "what's the error?"  # the bubble text is untouched

    pkg = _cm_over(store).build_context(session_id="s1", user_message="and which line?", chat_mode="FREEFORM",
                                        max_context_tokens=16384)
    first_user = next(m for m in pkg.messages if m["role"] == "user")
    assert first_user["content"].startswith("what's the error?")
    assert "TypeError on line 42." in first_user["content"]


# --- PLAN 4.30: GPU mode -- only with room on the card, never in voice mode, counted as Jarvis's own ---

def test_gpu_and_cpu_commands_differ_only_in_offload(captioner):
    cpu, gpu = captioner._build_command(False), captioner._build_command(True)
    assert cpu[cpu.index("--n-gpu-layers") + 1] == "0" and "--no-mmproj-offload" in cpu
    assert gpu[gpu.index("--n-gpu-layers") + 1] == "99" and "--no-mmproj-offload" not in gpu


def test_gpu_only_when_the_card_has_room_and_voice_mode_is_off(captioner, monkeypatch):
    from app.voice import voice_mode

    class Mode:
        enabled = False
        busy = ""

    monkeypatch.setattr(voice_mode, "get_voice_mode", lambda: Mode)
    monkeypatch.setattr(settings, "captioner_gpu", True)
    monkeypatch.setattr(settings, "captioner_gpu_need_mb", 2800.0)
    assert captioner._gpu_fits() is False  # no headroom reading wired in

    captioner.vram_headroom_provider = lambda: 3000.0
    assert captioner._gpu_fits() is True
    captioner.vram_headroom_provider = lambda: 2000.0
    assert captioner._gpu_fits() is False
    captioner.vram_headroom_provider = lambda: None  # NVML can't say
    assert captioner._gpu_fits() is False

    captioner.vram_headroom_provider = lambda: 3000.0
    Mode.enabled = True
    assert captioner._gpu_fits() is False
    Mode.enabled, Mode.busy = False, "enabling"  # mid-switch: enabled flips only at the end
    assert captioner._gpu_fits() is False
    Mode.busy = ""
    monkeypatch.setattr(settings, "captioner_gpu", False)
    assert captioner._gpu_fits() is False


@pytest.mark.asyncio
async def test_release_gpu_stops_a_gpu_sidecar_and_leaves_a_cpu_one(captioner, monkeypatch):
    stopped = []

    async def fake_stop():
        stopped.append(True)

    monkeypatch.setattr(captioner, "_stop_process", fake_stop)
    captioner.on_gpu = False
    await captioner.release_gpu()
    assert stopped == []
    captioner.on_gpu = True
    await captioner.release_gpu()
    assert stopped == [True]


def test_a_gpu_sidecar_idles_out_sooner_and_counts_as_jarvis_vram(captioner, monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(settings, "captioner_gpu_idle_seconds", 60.0)
    captioner.idle_seconds = 300.0
    captioner.on_gpu, captioner.vram_mb = False, 0.0
    assert captioner._idle_limit() == 300.0

    monkeypatch.setattr(mod, "_captioner", captioner)
    assert main_mod._captioner_vram_mb() == 0.0
    captioner.on_gpu, captioner.vram_mb = True, 2600.0
    assert captioner._idle_limit() == 60.0
    assert main_mod._captioner_vram_mb() == 2600.0


def test_the_governor_reads_a_gpu_captioner_beside_spark_as_ours_not_external():
    """Numbers from the real card, 2026-11-09: desktop 1321, Spark 3779, captioner 2593 reported; 7639 of 8188 used."""
    from app.governor.resource_governor import ResourceGovernor, SystemMetrics

    gov = ResourceGovernor(enabled=True, vram_threshold=92.0, external_vram_growth_mb=1024.0)
    used, total, ours, baseline = 7639.0, 8188.0, 3779.0 + 2593.0, 1321.0
    m = SystemMetrics(gpu_available=True, vram_used_mb=used, vram_total_mb=total, vram_free_mb=total - used,
                      vram_util_percent=round(used / total * 100, 1), model_vram_mb=ours,
                      external_vram_mb=used - ours, external_vram_baseline_mb=baseline)
    assert m.vram_util_percent >= 92.0  # over the threshold...
    assert gov._vram_reasons(m) == []  # ...and still no reason to evict

    m.model_vram_mb = 3779.0  # the captioner not counted as ours: its 2.5 GB reads as a game
    m.external_vram_mb = used - 3779.0
    assert gov._vram_reasons(m)
