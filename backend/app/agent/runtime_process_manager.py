import asyncio
import json
import logging
import os
import re
import sys
import threading
import subprocess
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Optional
import httpx
from app.agent.launch_profiles import AS_CONFIGURED, Profile, load_table as load_launch_profiles
from app.config import settings
from app.logs import POLL_REQUEST, stamp

logger = logging.getLogger("jarvis.agent.process_manager")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def _vram_used_mb() -> Optional[float]:
    """Total VRAM in use on GPU 0 right now, or None when NVML is unavailable. Best effort."""
    try:
        import pynvml
        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            return pynvml.nvmlDeviceGetMemoryInfo(handle).used / (1024 * 1024)
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        return None


# Injected before the end-of-thinking tag when the budget runs out.
REASONING_BUDGET_MESSAGE = " That's enough thinking; time to answer the user or make the call it needs."


def _model_key(name: str, table: dict) -> Optional[str]:
    return max((k for k in table if k and k.lower() in name.lower()), key=len, default=None)


def model_capabilities(name: str) -> dict[str, Any]:
    """Describe supported template keys separately from the slot's launch defaults."""
    table = settings.llama_reasoning_by_model
    reasoning = table.get(_model_key(name, table), "unknown")
    quant = re.search(r"(?:^|[-.])((?:I?Q\d|BF16|F16|F32)[\w_]*)(?:\.gguf|$)", name, re.I)
    return {"reasoning": reasoning, "quantization": quant.group(1) if quant else None,
            "sampling_key": _model_key(name, settings.llama_sampling_by_model),
            "tools": "tested" if name.lower() == "spark-x2.6-4b-q4_k_m.gguf" else "unverified"}


def _launch_template(kwargs_json: Optional[str], support: str) -> tuple[Optional[str], Optional[str]]:
    """Keep explicit slot defaults for unknown templates. Strip known unsupported controls."""
    try:
        parsed = json.loads(kwargs_json or "{}")
    except ValueError:
        return None, kwargs_json
    if not isinstance(parsed, dict):
        return None, kwargs_json
    enabled = parsed.pop("enable_thinking", None)
    if support in ("none", "toggle"):
        parsed.pop("reasoning_effort", None)
    flag = None if enabled is None or support == "none" else "on" if enabled else "off"
    return flag, json.dumps(parsed) if parsed else None


# llama-server processes that are ours but not the chat model -- the image captioner sidecar --
# so an emergency sweep of "every llama-server on the machine" leaves them alone.
PROTECTED_PIDS: set[int] = set()


def resolve_repo_path(path_str: str) -> Path:
    """Resolve a path relative to the repo root if it's relative, otherwise return as absolute."""
    p = Path(path_str)
    if not p.is_absolute():
        p = (REPO_ROOT / p).resolve()
    return p


# Ternary quants (Bonsai) need the PrismML llama.cpp fork; stock llama-server rejects them as an
# unknown tensor type. The fork runs every other model too, but stock stays the default.
PRISM_QUANT_TOKENS = ("pq2_0", "ptq1_0")
PRISM_SERVER_EXE = "tools/llama-cpp-prism/llama-server.exe"


def exe_for_model(model: Path, default_exe: Path) -> Path:
    """The llama-server binary able to load ``model``: the fork for PQ2_0/PTQ1_0 files, else ``default_exe``."""
    if any(t in model.name.lower() for t in PRISM_QUANT_TOKENS):
        prism = resolve_repo_path(PRISM_SERVER_EXE)
        if prism.is_file():
            return prism
        logger.warning("%s needs the PrismML fork but %s is missing; stock llama-server will likely reject it",
                       model.name, prism)
    return default_exe


_help_cache: dict[tuple[str, float], str] = {}


def _server_help(exe: Path) -> str:
    """``llama-server --help`` for this binary, cached by path and mtime ('' if it can't be read)."""
    try:
        key = (str(exe), exe.stat().st_mtime)
    except OSError:
        return ""
    if key not in _help_cache:
        try:
            out = subprocess.run([str(exe), "--help"], capture_output=True, text=True, timeout=30,
                                 cwd=str(exe.parent), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            text = (out.stdout or "") + (out.stderr or "")
        except Exception as exc:  # a probe must never stop a launch; not cached, so the next one retries
            logger.warning("Could not read %s --help: %s", exe, exc)
            return ""
        if isinstance(text, str):
            _help_cache[key] = text
        return text if isinstance(text, str) else ""
    return _help_cache[key]


def no_mmap_flags(exe: Path) -> list[str]:
    """Load the weights without memory-mapping the file. Builds from ~b11xxx replaced ``--no-mmap``
    with ``--load-mode`` and refuse the old flag outright ("invalid argument: --no-mmap" took every
    launch rung down after the 2026-10-26 update); older builds and the PrismML fork only know it."""
    return ["--load-mode", "none"] if "--load-mode" in _server_help(exe) else ["--no-mmap"]


class RuntimeProcessManager:
    """
    Deterministic OS process management for llama-server.exe.
    Controls process startup, model switching, health verification,
    and 100% process-based GPU VRAM eviction.
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        server_exe: Optional[str] = None,
        main_model_path: Optional[str] = None,
        fast_model_path: Optional[str] = None,
        ctx_size: Optional[int] = None,
        gpu_layers: Optional[int] = None,
        use_mmap: Optional[bool] = None,
        startup_timeout: Optional[float] = None,
        extra_args: Optional[list[str]] = None,
    ):
        self.host = host or settings.llama_host
        self.port = port if port is not None else settings.llama_port
        self.server_exe = server_exe or settings.llama_server_exe
        self.main_model_path = main_model_path or settings.llama_main_model_path
        self.fast_model_path = fast_model_path or settings.llama_fast_model_path
        self.ctx_size = ctx_size
        self.fast_context_floor = 0  # Voice Mode sets this while the fast slot has tools.
        self.gpu_layers = gpu_layers if gpu_layers is not None else settings.llama_n_gpu_layers
        self.use_mmap = use_mmap if use_mmap is not None else settings.llama_use_mmap
        self.startup_timeout = startup_timeout if startup_timeout is not None else settings.llama_startup_timeout_seconds
        self.extra_args = list(extra_args if extra_args is not None else settings.llama_extra_args)
        self._loaded_projector: Optional[Path] = None
        self._model_vram_mb: Optional[float] = None  # measured across the launch, see _spawn_and_wait
        # The card's usage just before our launch: everything on it that is not ours. The
        # governor judges "an external workload arrived" against this, not against a fixed number.
        self._external_vram_baseline_mb: Optional[float] = None
        # What the last launch actually ran, when the budget ladder could not give the slot its
        # full configuration (see _launch_rungs). None when the slot got exactly what it asked for.
        self._launch_adjustment: Optional[dict[str, Any]] = None
        self._served_model: Optional[Path] = None
        self._served_ctx_size: Optional[int] = None
        # Wired by the app: MiB the card can still give us (free minus a reserve), or None when
        # nothing can tell -- in which case the ladder only steps down on an actual failure.
        self.vram_headroom_provider: Optional[Callable[[], Optional[float]]] = None
        # Wired by the app: told once whenever the ladder lands somewhere new, so the user hears
        # "running without vision" from the awareness channel rather than discovering it.
        self.on_launch_adjusted: Optional[Callable[[dict[str, Any]], None]] = None
        # Wired by the app: MiB physically free on the card (NVML), or None. Read once per launch to
        # choose the launch profile (PLAN 4.28, app/agent/launch_profiles.py).
        self.vram_free_provider: Optional[Callable[[], Optional[float]]] = None
        self.profile_table_path: Optional[Path] = None  # None = data/launch_profiles.json
        self._profile: Profile = AS_CONFIGURED
        self._profile_info: dict[str, Any] = {"name": AS_CONFIGURED.name, "fields": {}, "free_mb": None,
                                              "source": "built-in", "error": None, "picked": False}
        self._served_alias: Optional[str] = None


        self._process: Optional[subprocess.Popen] = None
        self._current_model_kind: Optional[str] = None
        self._externally_managed: bool = False
        self._lock = asyncio.Lock()
        # Bounded so a long-running server cannot grow it without limit; only the tail matters.
        # Also what Settings -> Developer -> Logs shows as "Model" (app/logs.py).
        self._recent_output: deque[str] = deque(maxlen=1000)
        self._output_lock = threading.Lock()

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def current_model_kind(self) -> Optional[str]:
        return self._current_model_kind

    @property
    def is_externally_managed(self) -> bool:
        return self._externally_managed

    def resolve_model_path(self, model_kind: str) -> tuple[Path, str]:
        """
        Resolve model file path and alias based on kind ('main', 'fast', or direct path/filename).
        Returns (resolved_path, alias).

        A slot chosen through the model catalogue wins over the configured .env path, so a
        selection made in the UI survives a backend restart. An unset slot falls through to
        settings exactly as before.
        """
        from app.agent.model_catalog import get_model_catalog

        catalog = get_model_catalog()
        kind_norm = (model_kind or "main").strip().lower()
        if kind_norm in ("main", "9b", "qwen3.5-9b", "default"):
            target_path_str = catalog.selected("main") or self._profile_model("main") or self.main_model_path
            alias = "main"
        elif kind_norm in ("fast", "4b", "qwen3.5-4b"):
            target_path_str = catalog.selected("fast") or self._profile_model("fast") or self.fast_model_path
            alias = "fast"
        else:
            target_path_str = model_kind
            alias = Path(model_kind).stem

        resolved = resolve_repo_path(target_path_str)
        if not resolved.exists() and alias in ("main", "fast"):
            # The configured file moved or was deleted (models now live one-per-folder, so a path
            # like models/Qwen3.5-4B-*.gguf can go stale). Fall back to the first catalogued model
            # of the slot's usual size -- discover() lists recommended ones first, so a model in
            # its own folder beats a copy buried in a vendor mirror.
            wanted_family = "4B" if alias == "fast" else "9B"
            for cand in catalog.discover():
                if cand.family == wanted_family:
                    logger.warning(
                        "Configured %s model %s does not exist; using %s instead.",
                        alias, resolved, cand.id,
                    )
                    return REPO_ROOT / cand.id, alias
        elif not resolved.exists() and alias not in ("main", "fast"):
            # An arbitrary model_kind is treated as a path, which is right for a real file and
            # badly wrong for anything else: a stale model *identifier* from another runtime
            # (e.g. "prism-ml/bonsai-27b") became D:/JARVIS/prism-ml/bonsai-27b and llama-server
            # died trying to open it. Nothing downstream can do anything useful with a path that
            # cannot exist, so fall back to the main slot and say so.
            logger.warning(
                "Model kind '%s' does not resolve to an existing file (%s); falling back to the "
                "main model. This usually means a caller passed a model identifier from a "
                "different runtime rather than a path or a slot name.",
                model_kind, resolved,
            )
            return self.resolve_model_path("main")
        return resolved, alias

    def resolve_projector_path(self, model_path: Path) -> Optional[Path]:
        """
        The ``--mmproj`` file to load with a model, or None for a text-only launch.

        Pairing is by directory (see ``ModelCatalog.projector_for``); ``LLAMA_MMPROJ_ENABLED=false``
        turns it off globally for anyone who would rather keep the projector's VRAM.
        """
        if not settings.llama_mmproj_enabled or self._profile.projector is False:
            return None
        from app.agent.model_catalog import get_model_catalog

        projector = get_model_catalog().projector_for(Path(model_path))
        return projector.resolve() if projector else None

    @property
    def loaded_projector(self) -> Optional[Path]:
        """The ``--mmproj`` file the Jarvis-spawned server is currently running with, if any."""
        return self._loaded_projector

    @property
    def external_vram_baseline_mb(self) -> Optional[float]:
        """VRAM the rest of the machine held when our model was launched, or None if unmeasured
        (NVML absent, or a server Jarvis adopted rather than started)."""
        if not self.is_running():
            return None
        return self._external_vram_baseline_mb

    @property
    def launch_adjustment(self) -> Optional[dict[str, Any]]:
        """How the running launch differs from what the slot is configured for, or None."""
        if not self.is_running():
            return None
        return dict(self._launch_adjustment) if self._launch_adjustment else None

    @property
    def served_model(self) -> Optional[Path]:
        """The weights actually serving the current slot (the fallback file, when the ladder
        had to swap models)."""
        return self._served_model if self.is_running() else None

    @property
    def served_ctx_size(self) -> Optional[int]:
        return self._served_ctx_size if self.is_running() else None

    def has_vision(self, model_kind: str = "main") -> bool:
        """
        Whether a request for ``model_kind`` would be served by a model with a projector.

        If that slot is the one already loaded, the answer is what actually loaded -- a launch
        that had to drop its projector (see ``ensure_running``) reports False even though a
        projector sits on disk. Otherwise it is what the next launch would attempt.
        """
        try:
            resolved_model, alias = self.resolve_model_path(model_kind)
        except Exception:
            return False
        if self.is_running() and self._current_model_kind in (alias, model_kind):
            return self._loaded_projector is not None
        return self.resolve_projector_path(resolved_model) is not None

    async def health_check(self, timeout: float = 3.0) -> bool:
        """Probe GET /v1/models endpoint."""
        url = f"{self.base_url}/v1/models"
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(url)
                return resp.status_code == 200
        except Exception:
            return False

    async def is_processing(self, timeout: float = 0.5) -> Optional[bool]:
        """
        Whether llama-server is decoding for *anyone* right now, from GET /slots
        (``is_processing`` per slot). The governor asks this before it reads high GPU compute as
        an external workload: a request sent straight to the server's port (a curl replay, a
        script, a second client) never registers an activity with the governor, so its compute
        looked like a game and evicted the model after a few polls. None when nothing is running
        or the endpoint is unreachable, so a caller can tell "idle" from "unknown".
        """
        if not self.is_running():
            return None
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(f"{self.base_url}/slots")
            if resp.status_code != 200:
                return None
            slots = resp.json()
            return any(bool(slot.get("is_processing")) for slot in slots) if isinstance(slots, list) else None
        except Exception:
            return None

    def is_running(self) -> bool:
        """Check if child process is active and has not terminated."""
        if self._process is not None:
            return self._process.poll() is None
        return self._externally_managed

    @property
    def model_vram_mb(self) -> float:
        """
        VRAM this manager's model currently accounts for, in MiB: measured as the card's usage
        delta across the launch, or estimated from the GGUF sizes for a server Jarvis adopted
        rather than started (weights + projector + ~600 MiB of KV cache, compute buffers and
        CUDA context). 0 when nothing is running.
        """
        if not self.is_running() or not self._current_model_kind:
            return 0.0
        measured = getattr(self, "_model_vram_mb", None)
        if measured:
            return float(measured)
        try:
            resolved, _ = self.resolve_model_path(self._current_model_kind)
            size = resolved.stat().st_size
            projector = self._loaded_projector
            if projector is not None and projector.exists():
                size += projector.stat().st_size
            return round(size / (1024 * 1024) + 600.0, 1)
        except Exception:
            return 0.0

    def _drain_sync_stream(self, stream, stream_name: str) -> None:
        """
        Drain a child output stream in a background thread to prevent pipe buffer stalls, keeping
        the most recent lines so a startup failure can report what llama-server actually said.

        Without the buffer a crash surfaced as nothing but 'exited prematurely with code N' --
        the child's own diagnosis went to a debug logger that is off in normal runs, which made
        every startup failure look like an unexplainable environment quirk.
        """
        if not stream:
            return
        try:
            for line in iter(stream.readline, b""):
                decoded = line.decode("utf-8", errors="replace").rstrip()
                if decoded and not POLL_REQUEST.search(decoded):
                    logger.debug("[llama-server %s] %s", stream_name, decoded)
                    with self._output_lock:
                        self._recent_output.append(stamp(f"[{stream_name}] {decoded}"))
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _tail_output(self, limit: int = 12) -> str:
        """The last few lines the child emitted, for inclusion in a startup error."""
        with self._output_lock:
            lines = list(self._recent_output)[-limit:]
        return "\n".join(lines)

    async def ensure_running(self, model_kind: str = "main", *, candidate: Optional[Path] = None) -> bool:
        """
        Ensure llama-server is online with the requested model_kind.
        If unhealthy or missing, spawn the process and wait for ready state.
        """
        from app.governor.game_mode import blocked

        reason = blocked()
        if reason:
            raise RuntimeError(reason)
        resolved_exe = resolve_repo_path(self.server_exe)
        resolved_model, alias = self.resolve_model_path(model_kind)

        async with self._lock:
            # 1. If health check passes
            if await self.health_check(timeout=2.0):
                if candidate is not None:
                    if self._process is None or self._process.poll() is not None:
                        raise RuntimeError("Another server owns the model port. Close it before switching.")
                    if self._current_model_kind == model_kind and self.served_model == candidate:
                        return True
                    if await self.is_processing():
                        raise RuntimeError("Wait for the current reply to finish before switching models.")
                    resolved_model = candidate
                elif self._current_model_kind in (alias, model_kind) or self._current_model_kind is None:
                    self._current_model_kind = model_kind
                    # Invariant: _externally_managed must be True ONLY if the server was discovered
                    # already running externally. If Jarvis spawned self._process, it remains False.
                    if self._process is None or self._process.poll() is not None:
                        self._externally_managed = True
                    else:
                        self._externally_managed = False
                    return True


                # Different model kind requested -> trigger switch. Check the target is loadable
                # BEFORE stopping what is already serving: otherwise one bad request replaces a
                # working model with nothing, which is exactly how a stale model identifier took
                # down a healthy server mid-conversation.
                if not resolved_model.exists():
                    raise RuntimeError(
                        f"Refusing to switch to '{model_kind}': no model file at {resolved_model}. "
                        f"Keeping the currently loaded '{self._current_model_kind}'."
                    )

                logger.info(
                    "Switching running llama-server model from '%s' to '%s' (alias: %s)",
                    self._current_model_kind,
                    model_kind,
                    alias
                )
                await self._stop_internal()


            # 2. Server not running or needs restart with new model. The profile is chosen now, from the
            # card as it is at this launch, and can change which file the slot resolves to.
            self._pick_profile()
            if candidate is not None:
                return await self._launch_with_budget(resolved_exe, candidate, model_kind, alias, candidate_only=True)
            resolved_model, alias = self.resolve_model_path(model_kind)
            return await self._launch_with_budget(resolved_exe, resolved_model, model_kind, alias)

    # --- launch budget ladder ------------------------------------------------------------

    def _ctx_size_for(self, alias: str) -> int:
        default = settings.llama_ctx_size_fast if alias == "fast" else settings.llama_ctx_size_main
        configured = int(self.ctx_size if self.ctx_size is not None else self._profile.ctx_for(alias) or default)
        return max(configured, self.fast_context_floor) if alias == "fast" else configured

    def configured_ctx_size(self, slot: str) -> int:
        """What the slot's next launch asks for, before the ladder: code > launch profile > .env."""
        return self._ctx_size_for("fast" if slot == "fast" else "main")

    def context_window(self, slot: str) -> int:
        """The tokens a turn on ``slot`` can use: what the running server was launched with when it serves that
        slot (the ladder may have halved it), else what the slot's next launch asks for."""
        slot = "fast" if slot == "fast" else "main"
        if self._served_ctx_size and self._served_alias == slot and self.is_running():
            return int(self._served_ctx_size)
        return self._ctx_size_for(slot)

    # --- launch profiles (PLAN 4.28) -------------------------------------------------------

    def _profile_model(self, slot: str) -> Optional[str]:
        path = self._profile.model_for(slot)
        if path and not resolve_repo_path(path).exists():
            logger.warning("Launch profile '%s' names %s for %s, which does not exist; using the configured model.",
                           self._profile.name, path, slot)
            return None
        return path

    def _pick_profile(self) -> Profile:
        """Choose the bucket for the coming launch from the card's free VRAM. Never raises: a broken table or a
        failing reading means the built-in "as configured" profile, as before profiles existed."""
        table = load_launch_profiles(self.profile_table_path)
        free: Optional[float] = None
        if self.vram_free_provider is not None:
            try:
                value = self.vram_free_provider()
                free = None if value is None else float(value)
            except Exception as exc:
                logger.debug("VRAM free provider failed: %s", exc)
        profile = table.pick(free)
        if profile != self._profile:
            logger.info("Launch profile: '%s' (%s MiB free, table %s).", profile.name,
                        "unknown" if free is None else round(free), table.source)
        self._profile = profile
        self._profile_info = {"name": profile.name, "fields": {k: v for k, v in profile.to_dict().items()
                                                               if k not in ("name", "min_free_mb")},
                              "min_free_mb": profile.min_free_mb, "free_mb": None if free is None else round(free),
                              "source": table.source, "error": table.error, "picked": True,
                              "profiles": [p.name for p in table.profiles]}
        return profile

    @property
    def launch_profile(self) -> dict[str, Any]:
        """The profile the last launch started from (``picked`` False before the first launch)."""
        return dict(self._profile_info)

    def _build_cmd(
        self,
        resolved_exe: Path,
        model: Path,
        alias: str,
        ctx_size: int,
        projector: Optional[Path],
    ) -> list[str]:
        server = exe_for_model(model, resolved_exe)
        cmd = [
            str(server),
            "--model", str(model),
            "--alias", alias,
            "--host", str(self.host),
            "--port", str(self.port),
            "--ctx-size", str(ctx_size),
            "--n-gpu-layers", str(self.gpu_layers),
            "--parallel", str(max(1, settings.llama_parallel)),
        ]
        if settings.llama_parallel > 1:
            # One KV pool for both slots, so the chat keeps the whole --ctx-size. The help says
            # unified is the default, but the server came up with kv_unified = 'false' and split
            # 32k into two 16k slots: a 16.5k-token thread was refused (2026-10-24, PLAN 4.23).
            cmd.append("--kv-unified")
            # By default a task on slot 1 (the narrator) saves idle slot 0 to the RAM cache and
            # clears it, and the next chat turn re-read the whole conversation: 13.7k tokens, 14 s
            # after every narrated turn. Off, slot 0 keeps its prefix (measured 2026-10-25: 17 tokens).
            cmd.append("--no-cache-idle-slots")
        # Capped: the default 8 GB of saved prompts took the laptop to 98.5% RAM (config.py).
        cmd.extend(["--cache-ram", str(settings.llama_cache_ram_mb)])
        if not self.use_mmap:
            cmd.extend(no_mmap_flags(server))
        if projector is not None:
            cmd.extend(["--mmproj", str(projector)])
            if not settings.llama_mmproj_offload:
                cmd.append("--no-mmproj-offload")
        if self.extra_args:
            cmd.extend(self.extra_args)

        # NOTE: this build's llama-server reads chat-template-kwargs from the environment
        # variable LLAMA_ARG_CHAT_TEMPLATE_KWARGS, not LLAMA_CHAT_TEMPLATE_KWARGS (confirmed via
        # `llama-server.exe --help`) -- the latter name is silently ignored, which is why the
        # enable_thinking toggle never actually took effect via .env alone. Passed as a real CLI
        # arg here instead of relying on getting an env var name exactly right a second time.
        kwargs_for_alias = (
            settings.llama_chat_template_kwargs_fast
            if alias == "fast"
            else settings.llama_chat_template_kwargs
        )
        # --reasoning below carries enable_thinking: b13145 warns that setting it through
        # --chat-template-kwargs is deprecated, so the flag only goes out with any other keys.
        support = model_capabilities(model.name)["reasoning"]
        reasoning_flag, cli_kwargs = _launch_template(kwargs_for_alias, support)
        if cli_kwargs:
            cmd.extend(["--chat-template-kwargs", cli_kwargs])

        # --reasoning is llama.cpp's own first-class on/off/auto switch, derived from the
        # enable_thinking value so .env stays the single place this is configured.
        if reasoning_flag is not None:
            cmd.extend(["--reasoning", reasoning_flag])
        if support != "none" and reasoning_flag != "off" and settings.llama_reasoning_budget > 0:
            # Thinking stops here and the model is told to answer: on 2026-10-24 a looping think ran
            # 8,192 tokens (the whole reply cap) with no answer. The orchestrator's LoopWatch catches
            # most loops sooner; this is the hard stop.
            cmd.extend(["--reasoning-budget", str(settings.llama_reasoning_budget),
                        "--reasoning-budget-message", REASONING_BUDGET_MESSAGE])
        return cmd

    def estimate_launch_cost_mb(self, model: Path, projector: Optional[Path], ctx_size: int) -> float:
        """
        MiB a launch configuration will take on the card.

        What it cost last time on this machine wins (``ModelCatalog.launch_cost``, measured across
        each successful start). Before that there is only a rule of thumb from the file sizes:
        weights land on the GPU except the token embeddings, a projector brings its own vision
        compute buffer, and per 1k of context ~20 MiB of KV is a middle value between the hybrid
        Qwen3.5 (~17) and a dense 2B with 2 KV heads (~21). The constant is compute buffers plus
        the CUDA context. Deliberately a little high: a first launch that steps down one rung too
        many is a text-only turn; one that steps down too few is an OOM and a relaunch.
        """
        try:
            from app.agent.model_catalog import get_model_catalog

            learned = get_model_catalog().launch_cost(model, projector, ctx_size)
            if learned:
                return float(learned)
        except Exception:
            pass
        from app.agent.model_catalog import rule_of_thumb_cost_mb

        try:
            weights = model.stat().st_size
        except OSError:
            weights = 0
        proj: Optional[int] = None
        if projector is not None:
            try:
                proj = projector.stat().st_size
            except OSError:
                proj = 0
        return rule_of_thumb_cost_mb(weights, proj, ctx_size)

    def _launch_rungs(self, resolved_model: Path, alias: str) -> list[dict[str, Any]]:
        """
        The configurations to try for a slot, best first.

        A slot asks for its model, its projector and its context. On an 8 GB card that shares
        the desktop with a browser, a chat client and a game launcher, that does not always fit,
        and the alternative to stepping down is no model at all. The order gives up what costs
        the user least first: the projector (~600 MiB; image turns fall back to the captioner or
        to file notes), then half the context (~350 MiB at 32k; long chats compact sooner), and
        for the main slot, finally the fast slot's model (announced -- a smaller Jarvis beats none).
        """
        projector = self.resolve_projector_path(resolved_model)
        ctx = self._ctx_size_for(alias)
        rungs: list[dict[str, Any]] = [{"model": resolved_model, "projector": projector, "ctx": ctx, "step": "full"}]
        if projector is not None:
            rungs.append({"model": resolved_model, "projector": None, "ctx": ctx, "step": "no_projector"})
        context_floor = self.fast_context_floor if alias == "fast" else 0
        reduced = max(8192, context_floor, ctx // 2)
        if reduced < ctx:
            rungs.append({"model": resolved_model, "projector": None, "ctx": reduced, "step": "reduced_context"})
        if alias == "main":
            try:
                fallback, _ = self.resolve_model_path("fast")
            except Exception:
                fallback = None
            if fallback is not None and fallback.exists() and fallback.resolve() != resolved_model.resolve():
                fb_proj = self.resolve_projector_path(fallback)
                # This model serves the main slot's prompt and tools. Its usual fast-slot
                # context can be smaller than the main prompt alone.
                fb_ctx = max(self._ctx_size_for("fast"), min(ctx, 16384))
                rungs.append({"model": fallback, "projector": fb_proj, "ctx": fb_ctx, "step": "fallback_model"})
                if fb_proj is not None:
                    rungs.append({"model": fallback, "projector": None, "ctx": fb_ctx, "step": "fallback_model"})
        return rungs

    def _headroom_mb(self) -> Optional[float]:
        if self.vram_headroom_provider is None:
            return None
        try:
            value = self.vram_headroom_provider()
        except Exception as exc:
            logger.debug("VRAM headroom provider failed: %s", exc)
            return None
        return None if value is None else float(value)

    async def _launch_with_budget(
        self,
        resolved_exe: Path,
        resolved_model: Path,
        model_kind: str,
        alias: str,
        *, candidate_only: bool = False,
    ) -> bool:
        """
        Walk the ladder: skip a rung whose estimated cost exceeds what the card can give (when
        that is knowable), and step down past a rung whose child dies at startup -- the way a
        projector OOM was already handled, generalised. The last rung is always attempted, and
        only its failure is the caller's error: "could not fit" is a thing to report, not to
        hide behind a text-only launch that never happened.
        """
        try:
            from app.agent.captioner import get_image_captioner
            await get_image_captioner().release_gpu()
        except Exception as exc:
            logger.debug("Could not release the GPU image captioner: %s", exc)
        rungs = self._launch_rungs(resolved_model, alias)
        if candidate_only:
            # Trying a file must never silently promote it on the strength of a different model.
            rungs = [rung for rung in rungs if rung["model"] == resolved_model]
        requested = rungs[0]
        last_error: Optional[Exception] = None
        for index, rung in enumerate(rungs):
            is_last = index == len(rungs) - 1
            headroom = self._headroom_mb()
            estimate = self.estimate_launch_cost_mb(rung["model"], rung["projector"], rung["ctx"])
            if headroom is not None and not is_last and estimate > headroom:
                logger.info(
                    "Launch budget: skipping %s (%s, %s, ctx %d) -- needs ~%.0f MiB, card can give %.0f MiB.",
                    rung["step"], rung["model"].name,
                    rung["projector"].name if rung["projector"] else "text-only", rung["ctx"],
                    estimate, headroom,
                )
                continue
            cmd = self._build_cmd(resolved_exe, rung["model"], alias, rung["ctx"], rung["projector"])
            try:
                ok = await self._spawn_and_wait(cmd, resolved_exe, model_kind, alias, rung["projector"])
            except RuntimeError as exc:
                last_error = exc
                if is_last:
                    raise
                logger.warning(
                    "llama-server failed to start as %s (%s); stepping down the launch ladder. Cause: %s",
                    rung["step"], rung["model"].name, exc,
                )
                continue
            if ok:
                self._served_model = rung["model"]
                self._served_ctx_size = rung["ctx"]
                self._served_alias = alias
                self._remember_launch(rung, requested, alias, headroom, estimate)
            return ok
        # Unreachable: the last rung either returned or raised.
        raise RuntimeError(f"Could not launch {alias}: {last_error}")

    def _remember_launch(
        self,
        rung: dict[str, Any],
        requested: dict[str, Any],
        alias: str,
        headroom: Optional[float],
        estimate: float,
    ) -> None:
        """Persist what this configuration cost, and announce if the slot did not get its own."""
        measured = self._model_vram_mb
        if measured:
            try:
                from app.agent.model_catalog import get_model_catalog

                get_model_catalog().record_launch_cost(rung["model"], rung["projector"], rung["ctx"], measured)
            except Exception as exc:
                logger.debug("Could not record launch cost: %s", exc)

        previous = self._launch_adjustment
        if rung["step"] == "full":
            self._launch_adjustment = None
            if previous is not None:
                # Back to the full configuration: say so once, the way the awareness monitor
                # announces a recovery, so the earlier notice does not stand forever.
                self._notify_adjusted({
                    "slot": alias, "step": "restored", "requested_model": requested["model"].name,
                    "served_model": rung["model"].name, "projector": bool(rung["projector"]),
                    "ctx": rung["ctx"], "headroom_mb": None if headroom is None else round(headroom),
                    "estimate_mb": round(estimate),
                })
            return

        adjustment = {
            "slot": alias,
            "step": rung["step"],
            "requested_model": requested["model"].name,
            "served_model": rung["model"].name,
            "requested_projector": bool(requested["projector"]),
            "projector": bool(rung["projector"]),
            "requested_ctx": requested["ctx"],
            "ctx": rung["ctx"],
            "headroom_mb": None if headroom is None else round(headroom),
            "estimate_mb": round(estimate),
            "measured_mb": round(measured) if measured else None,
        }
        self._launch_adjustment = adjustment
        same_as_before = previous is not None and all(
            previous.get(k) == adjustment.get(k) for k in ("slot", "step", "served_model", "projector", "ctx")
        )
        if not same_as_before:
            self._notify_adjusted(adjustment)

    def _notify_adjusted(self, adjustment: dict[str, Any]) -> None:
        if self.on_launch_adjusted is None:
            return
        try:
            self.on_launch_adjusted(dict(adjustment))
        except Exception as exc:
            logger.debug("on_launch_adjusted callback failed: %s", exc)

    async def _spawn_and_wait(
        self,
        cmd: list[str],
        resolved_exe: Path,
        model_kind: str,
        alias: str,
        projector: Optional[Path],
    ) -> bool:
        """Spawns llama-server with ``cmd`` and waits for it to become healthy. Raises RuntimeError
        (with the child's last output) if it exits early or never comes up."""
        child_env = os.environ.copy()

        with self._output_lock:
            self._recent_output.clear()

        logger.info("Spawning llama-server process: %s", " ".join(cmd))
        vram_before = _vram_used_mb()
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                env=child_env
            )
        except Exception as e:
            logger.error("Failed to spawn llama-server binary at '%s': %s", resolved_exe, e)
            raise RuntimeError(f"Failed to spawn llama-server ({resolved_exe}): {e}") from e

        self._process = proc
        self._current_model_kind = model_kind
        self._externally_managed = False
        # Die with the backend, so a crash cannot leave the old weights serving on the port.
        from app.agent.process_guard import tie_to_backend
        tie_to_backend(proc.pid)

        # Start background pipe drainers
        t_out = threading.Thread(target=self._drain_sync_stream, args=(proc.stdout, "stdout"), daemon=True)
        t_err = threading.Thread(target=self._drain_sync_stream, args=(proc.stderr, "stderr"), daemon=True)
        t_out.start()
        t_err.start()

        # Poll health check until startup timeout
        start_time = time.time()
        poll_interval = 0.5
        while time.time() - start_time < self.startup_timeout:
            if proc.poll() is not None:
                # Give the drain threads a moment to flush what the child said on its way out.
                await asyncio.sleep(0.2)
                detail = self._tail_output()
                raise RuntimeError(
                    f"llama-server exited prematurely with code {proc.returncode} during startup."
                    + (f"\n{detail}" if detail else "")
                )
            if await self.health_check(timeout=1.5):
                self._loaded_projector = projector
                # What this launch cost the card, so the governor can tell Jarvis's own footprint
                # from an external workload (see ResourceGovernor.model_vram_mb_provider).
                vram_after = _vram_used_mb()
                if vram_before is not None and vram_after is not None and vram_after > vram_before:
                    self._model_vram_mb = round(vram_after - vram_before, 1)
                    self._external_vram_baseline_mb = round(vram_before, 1)
                else:
                    self._model_vram_mb = None
                    self._external_vram_baseline_mb = None
                logger.info(
                    "llama-server successfully started and healthy at %s (model: %s, vision: %s, VRAM: %s)",
                    self.base_url, alias, projector.name if projector else "off",
                    f"{self._model_vram_mb:.0f} MiB" if self._model_vram_mb else "unmeasured",
                )
                return True
            await asyncio.sleep(poll_interval)

        # Startup timed out -> kill process
        logger.error("llama-server startup timed out after %.1fs", self.startup_timeout)
        detail = self._tail_output()
        await self._stop_internal()
        raise RuntimeError(
            f"llama-server failed to become healthy within {self.startup_timeout}s."
            + (f"\n{detail}" if detail else "")
        )

    async def _stop_internal(self, sweep_all: bool = False) -> bool:
        """
        Internal worker to stop the process without acquiring the lock.
        By default (sweep_all=False), terminates ONLY the tracked child process spawned by Jarvis.
        If sweep_all=True is explicitly passed (e.g. emergency cleanup of stuck orphans),
        a warning is logged and all system llama-server instances are terminated.
        """
        self._current_model_kind = None
        self._loaded_projector = None
        self._externally_managed = False
        self._model_vram_mb = None
        self._external_vram_baseline_mb = None
        self._served_model = None
        self._served_ctx_size = None
        self._served_alias = None

        # 1. Terminate tracked subprocess if present
        if self._process is not None:
            proc = self._process
            self._process = None
            if proc.poll() is None:
                logger.info("Terminating tracked llama-server process (PID %s)...", proc.pid)
                try:
                    proc.terminate()
                    for _ in range(30):
                        if proc.poll() is not None:
                            break
                        await asyncio.sleep(0.1)
                    else:
                        proc.kill()
                        proc.wait()
                except Exception as e:
                    logger.debug("Error terminating tracked process: %s", e)

        # 2. Sweep all llama-server instances ONLY if explicitly requested
        if sweep_all:
            logger.warning("Emergency process sweep requested: terminating all system-wide llama-server processes.")
            import psutil
            try:
                for p in psutil.process_iter(['pid', 'name']):
                    try:
                        p_name = (p.info.get('name') or "").lower()
                        if "llama-server" in p_name and p.pid not in PROTECTED_PIDS:
                            logger.info("Terminating orphaned llama-server process (PID %s)...", p.pid)
                            p.terminate()
                            try:
                                p.wait(timeout=3)
                            except psutil.TimeoutExpired:
                                p.kill()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
            except Exception as e:
                logger.debug("Error scanning for llama-server processes: %s", e)

        logger.info("llama-server stop routine complete. GPU VRAM released.")
        return True

    async def reload(self, model_kind: str = "main") -> bool:
        """
        Restart llama-server on ``model_kind``, even when the requested kind is the one already
        running -- which ``ensure_running`` deliberately will not do, since its health check
        short-circuits on a healthy server of the same kind. Changing which *file* a slot points
        at leaves the kind unchanged, so switching models needs this explicit path.

        When the running server was started outside Jarvis, stopping only the tracked child would
        leave it serving the old weights and the caller would see a successful switch that
        changed nothing. In that case the sweep is the only way to actually free the port, so it
        is used rather than reported as success.
        """
        # ``_externally_managed`` is only learned by a health check, so a backend that has not
        # served a turn yet does not know a foreign server owns the port. Ask the port directly:
        # anything healthy there that is not our own live child is foreign. (On Windows a second
        # llama-server can bind an occupied port without error and sit unreachable behind the
        # first, so skipping this makes a switch report success while the old weights keep serving.)
        own_child_alive = self._process is not None and self._process.poll() is None
        sweep = self._externally_managed or (not own_child_alive and await self.health_check(timeout=2.0))
        if sweep:
            logger.info(
                "Reloading an externally-managed llama-server; sweeping llama-server processes "
                "so the port is actually released for the new model."
            )
        await self.stop(sweep_all=sweep)
        return await self.ensure_running(model_kind)

    async def stop(self, sweep_all: bool = False) -> bool:
        """
        Gracefully terminate or kill the llama-server process.
        This provides deterministic 100% GPU VRAM release.
        """
        async with self._lock:
            return await self._stop_internal(sweep_all=sweep_all)


    async def switch_model(self, model_kind: str) -> bool:
        """
        Stop current running model and switch to requested model_kind.
        """
        async with self._lock:
            needs_more_fast_context = (
                model_kind == "fast" and self._served_ctx_size is not None
                and self._served_ctx_size < self.fast_context_floor
            )
            if self.is_running() and self._current_model_kind == model_kind and not needs_more_fast_context:
                return True
            await self._stop_internal()
            # Release lock before ensure_running to avoid deadlocks
        return await self.ensure_running(model_kind)


_process_manager_instance: Optional[RuntimeProcessManager] = None


def get_runtime_process_manager() -> RuntimeProcessManager:
    global _process_manager_instance
    if _process_manager_instance is None:
        _process_manager_instance = RuntimeProcessManager()
    return _process_manager_instance


def context_window_for(slot: str) -> int:
    """The context window a turn on ``slot`` ("main" / "fast") can use -- the served one when that slot is running
    (``RuntimeProcessManager.context_window``), else the configured one. Turn fitting, compaction and the context
    budget read this, so a launch that got half the context, or a profile with its own, is budgeted for."""
    slot = "fast" if slot == "fast" else "main"
    try:
        return int(get_runtime_process_manager().context_window(slot))
    except Exception:  # a stand-in manager in tests, or anything else odd: the .env value, as before
        return int(settings.llama_ctx_size_fast if slot == "fast" else settings.llama_ctx_size_main)


def reset_runtime_process_manager() -> None:
    global _process_manager_instance
    _process_manager_instance = None
