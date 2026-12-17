import os
from pathlib import Path
from typing import Any, Optional, List, Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(BASE_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True
    )

    # Engine
    llama_server_exe: str = Field(default="tools/llama-cpp/llama-server.exe", alias="LLAMA_SERVER_EXE")
    llama_base_url: str = Field(default="http://localhost:18001/v1", alias="LLAMA_BASE_URL")
    llama_main_model_path: str = Field(default="models/Spark-X2.6-4B-GGUF/Spark-X2.6-4B-Q4_K_M.gguf", alias="LLAMA_MAIN_MODEL_PATH")
    llama_fast_model_path: str = Field(default="models/Qwen3.5-4B-Q4_K_M.gguf", alias="LLAMA_FAST_MODEL_PATH")
    llama_host: str = Field(default="127.0.0.1", alias="LLAMA_HOST")
    llama_port: int = Field(default=18001, alias="LLAMA_PORT")
    llama_startup_timeout_seconds: float = Field(default=90.0, alias="LLAMA_STARTUP_TIMEOUT")
    llama_warm_on_startup: Optional[bool] = Field(default=None, alias="LLAMA_WARM_ON_STARTUP")
    llama_extra_args: list[str] = Field(default_factory=list, alias="LLAMA_EXTRA_ARGS")
    # Passed through to the llama-server child's environment, not onto its command line: the
    # chat-template kwargs (e.g. Qwen3.5's {"enable_thinking":true}) are only read from the
    # environment by llama-server, so a .env entry alone would never reach it -- pydantic-settings
    # reads .env into Settings, it does not export anything into os.environ.
    llama_chat_template_kwargs: Optional[str] = Field(default=None, alias="LLAMA_CHAT_TEMPLATE_KWARGS")
    # The main model reasons on every turn, including the ones the router calls quick. Off, a "fast"
    # verdict served on main switched thinking off for that request (19.3 s -> 0.4 s on Qwen3.5 9B);
    # with Ornith (a reasoning model) those quick turns were the careless ones -- "forget the previous
    # topic" answered "forgotten" with no call (device 2026-10-20) -- so the user chose thinking always.
    main_thinking_every_turn: bool = Field(default=True, alias="MAIN_THINKING_EVERY_TURN")
    llama_reasoning_by_model: dict[str, Literal["effort", "toggle", "none"]] = Field(
        default_factory=lambda: {"Spark-X2.6": "effort", "Qwen3.5": "toggle"},
        alias="LLAMA_REASONING_BY_MODEL",
    )
    # Per-slot override: the fast (4B) slot rambles more in its thinking block than the main (9B)
    # one does at the same setting, so it defaults to thinking off while main keeps it on. Falls
    # back to llama_chat_template_kwargs if unset.
    llama_chat_template_kwargs_fast: Optional[str] = Field(
        default='{"enable_thinking":false}', alias="LLAMA_CHAT_TEMPLATE_KWARGS_FAST"
    )
    # Sampling from the model's maker, by file-name substring, in place of the Qwen3.5 values every
    # other model gets (llamacpp_provider._get_sampling_parameters). An entry may instead hold one
    # set per profile: "coding" (tools offered) and "general" (no tools).
    llama_sampling_by_model: dict[str, dict[str, Any]] = Field(
        default_factory=lambda: {
            # XHToken/Spark-X2.6-4B card: one setting for everything, top_k off.
            "Spark-X2.6": {"temperature": 1.0, "top_p": 0.95, "top_k": 0, "min_p": 0.0, "presence_penalty": 0.0},
        },
        alias="LLAMA_SAMPLING_BY_MODEL",
    )

    # Debug aid: when set, every chat-completions payload sent to llama-server is written to this
    # directory as JSON (one file per request, image data elided) so a "the model ignored its
    # tools" report can be replayed against the server with curl. Off by default.
    llama_payload_dump_dir: Optional[str] = Field(default=None, alias="LLAMA_PAYLOAD_DUMP_DIR")

    # Execution Flags (Amendment 1)
    llama_n_gpu_layers: int = Field(default=99, alias="LLAMA_N_GPU_LAYERS")
    llama_use_mmap: bool = Field(default=False, alias="LLAMA_USE_MMAP")
    # Vision: when the selected model has an mmproj-*.gguf beside it (see model_catalog) it is
    # passed as --mmproj so image attachments are actually seen. Off = text-only even if a
    # projector exists (saves its VRAM); offload=False keeps the projector on the CPU.
    llama_mmproj_enabled: bool = Field(default=True, alias="LLAMA_MMPROJ_ENABLED")
    # VRAM a launch leaves untouched on top of its own estimate, so the desktop can grow a
    # little without pushing the model into shared memory. The launch ladder
    # (RuntimeProcessManager._launch_rungs) drops the projector, then context, then the model.
    llama_launch_vram_reserve_mb: float = Field(default=384.0, alias="LLAMA_LAUNCH_VRAM_RESERVE_MB")
    # VRAM a launch leaves untouched on top of its own estimate, so the desktop can grow a
    # little without pushing the model into shared memory. The launch ladder
    # (RuntimeProcessManager._launch_rungs) drops the projector, then context, then the model.
    llama_launch_vram_reserve_mb: float = Field(default=384.0, alias="LLAMA_LAUNCH_VRAM_RESERVE_MB")
    llama_mmproj_offload: bool = Field(default=True, alias="LLAMA_MMPROJ_OFFLOAD")
    # Image captioner sidecar (app/agent/captioner.py): a small CPU-only vision model that
    # describes image attachments for any model that cannot see them itself. Always cold;
    # started on the first image, stopped after captioner_idle_seconds without one.
    captioner_enabled: bool = Field(default=True, alias="CAPTIONER_ENABLED")
    captioner_model_path: str = Field(
        default="models/captioner/Qwen3VL-2B-Instruct-Q4_K_M.gguf", alias="CAPTIONER_MODEL_PATH"
    )
    captioner_port: int = Field(default=18002, alias="CAPTIONER_PORT")
    captioner_idle_seconds: float = Field(default=300.0, alias="CAPTIONER_IDLE_SECONDS")
    captioner_threads: int = Field(default=0, alias="CAPTIONER_THREADS")  # 0 = llama-server default
    # GPU when the card has room (PLAN 4.30: Qwen3-VL-2B Q4 is 1-3 s/image there vs 14-43 s on the CPU,
    # and +2544 MiB measured beside Spark), else the CPU. Never in voice mode; stopped before a main launch.
    captioner_gpu: bool = Field(default=True, alias="CAPTIONER_GPU")
    # Free VRAM needed on top of the launch reserve (measured 2544 MiB after an image; 2800 kept it off the
    # GPU beside Spark, whose desktop left 2708 after the reserve).
    captioner_gpu_need_mb: float = Field(default=2600.0, alias="CAPTIONER_GPU_NEED_MB")
    captioner_gpu_idle_seconds: float = Field(default=60.0, alias="CAPTIONER_GPU_IDLE_SECONDS")

    # Context Limits (Amendment 2)
    llama_ctx_size_main: int = Field(default=16384, alias="LLAMA_CTX_SIZE_MAIN")
    llama_ctx_size_fast: int = Field(default=8192, alias="LLAMA_CTX_SIZE_FAST")
    # Tokens per model reply (thinking included); 0 = no cap.
    llama_max_tokens: int = Field(default=8192, alias="LLAMA_MAX_TOKENS")
    # Tokens of thinking per reply before llama-server ends it (--reasoning-budget); 0 = no limit.
    llama_reasoning_budget: int = Field(default=4096, alias="LLAMA_REASONING_BUDGET")
    llama_review_write_budget: Optional[int] = Field(default=None, ge=1, alias="LLAMA_REVIEW_WRITE_BUDGET")
    narrow_review_tools: bool = Field(default=False, alias="NARROW_REVIEW_TOOLS")
    # llama-server slots. Every chat request is pinned to slot 0 (its cached prefix); slot 1 is the
    # thinking narrator's (PLAN 4.23). The KV pool is unified across slots, so 2 costs no VRAM.
    llama_parallel: int = Field(default=2, alias="LLAMA_PARALLEL")
    # llama-server's host prompt cache (--cache-ram, MiB; 0 = off). Its default, 8192, filled up as the
    # two slots swapped prompts (~320 MB a swap): 14.8 GB committed, 98.5% RAM, the governor unloading
    # the model every few seconds (2026-10-25). A small cache still brings back the chat's prefix
    # after a side request (memory capture, titles) took slot 0.
    llama_cache_ram_mb: int = Field(default=2048, alias="LLAMA_CACHE_RAM_MB")
    # A few words on what the model is doing while it thinks, from slot 1 (app/agent/thinking_narrator.py).
    thinking_narrator_enabled: bool = Field(default=True, alias="THINKING_NARRATOR_ENABLED")
    thinking_narrator_interval_s: float = Field(default=3.0, alias="THINKING_NARRATOR_INTERVAL_S")
    # In-app compare (PLAN 4.13 #8): share of eligible replies that get a second take; 0 = off.
    compare_rate: float = Field(default=1 / 15, alias="COMPARE_RATE")
    # Where Freeform's file tools work (relative paths resolve here); empty = the user's home folder.
    freeform_files_root: str = Field(default="", alias="FREEFORM_FILES_ROOT")
    # The notes + tasks.md folder (PLAN 4.16); empty = "Jarvis Notes" in the real Documents folder.
    notes_dir: str = Field(default="", alias="JARVIS_NOTES_DIR")

    # Model Routing (Section 2 of Build plan)
    vision_model: Optional[str] = Field(default=None, alias="VISION_MODEL")

    # Server & App Configuration
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=18000, alias="APP_PORT")
    # The phone/iPad port (PLAN 4.19, app/remote.py): loopback only, reached through `tailscale
    # serve`; whatever arrives here is remote. 0 = no remote listener (tests).
    remote_port: int = Field(default=18005, alias="REMOTE_PORT")
    # Random per launch, set by the desktop app's BackendHost (app/api_token.py). Empty = the desktop port is open to local clients.
    api_token: str = Field(default="", alias="JARVIS_API_TOKEN")
    # A relative sqlite path is anchored to the backend directory (see ``database_url_resolved``),
    # not to the process cwd: the app runs with cwd=backend, pytest with cwd=repo root, and the
    # two would otherwise quietly use two different database files.
    database_url: str = Field(default="sqlite:///./data/jarvis_memory.db", alias="DATABASE_URL")
    workspace_path: str = Field(default="./workspace", alias="WORKSPACE_PATH")
    allowed_cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:18000",
            "http://127.0.0.1:18000",
        ],
        alias="ALLOWED_CORS_ORIGINS"
    )
    # Host header names the desktop port answers (app/api_token.py; blocks DNS rebinding, audit F-007).
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["127.0.0.1", "localhost", "[::1]"], alias="ALLOWED_HOSTS"
    )
    max_upload_size_mb: int = Field(default=50, alias="MAX_UPLOAD_SIZE_MB")

    # Persona (how Jarvis speaks; tool protocol is invariant)
    persona_id: str = Field(default="jarvis", alias="PERSONA_ID")

    # Ambient awareness (proactive hardware observations)
    awareness_enabled: bool = Field(default=True, alias="AWARENESS_ENABLED")
    awareness_poll_seconds: float = Field(default=20.0, alias="AWARENESS_POLL_SECONDS")
    awareness_restate_cooldown_seconds: float = Field(
        default=300.0, alias="AWARENESS_RESTATE_COOLDOWN_SECONDS"
    )
    # Proactive tool use: let awareness observations trigger real actions
    # (e.g. evict the model before VRAM is exhausted) rather than only report.
    proactive_actions_enabled: bool = Field(default=True, alias="PROACTIVE_ACTIONS_ENABLED")

    # Scheduled routines (time-triggered briefings/messages)
    routines_enabled: bool = Field(default=True, alias="ROUTINES_ENABLED")
    routines_check_seconds: float = Field(default=20.0, alias="ROUTINES_CHECK_SECONDS")

    # Cloud Routing & Heavy Mode Settings
    cloud_routing_enabled: bool = Field(default=False, alias="CLOUD_ROUTING_ENABLED")
    openrouter_enabled: bool = Field(default=False, alias="OPENROUTER_ENABLED")
    openrouter_api_key: Optional[str] = Field(default=None, alias="OPENROUTER_API_KEY")
    openrouter_heavy_model: str = Field(default="meta-llama/llama-3.3-70b-instruct:free", alias="OPENROUTER_HEAVY_MODEL")
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL")
    default_routing_mode: str = Field(default="auto", alias="DEFAULT_ROUTING_MODE")

    # Resource Governor V2 Settings
    governor_enabled: bool = Field(default=True, alias="GOVERNOR_ENABLED")
    governor_poll_interval: float = Field(default=1.0, alias="GOVERNOR_POLL_INTERVAL")
    governor_gpu_threshold: float = Field(default=88.0, alias="GOVERNOR_GPU_THRESHOLD")
    governor_vram_threshold: float = Field(default=92.0, alias="GOVERNOR_VRAM_THRESHOLD")
    governor_cpu_threshold: float = Field(default=95.0, alias="GOVERNOR_CPU_THRESHOLD")
    governor_ram_threshold: float = Field(default=98.5, alias="GOVERNOR_RAM_THRESHOLD")
    governor_sustained_breach_polls: int = Field(default=3, alias="GOVERNOR_SUSTAINED_BREACH_POLLS")
    governor_recovery_polls: int = Field(default=2, alias="GOVERNOR_RECOVERY_POLLS")
    governor_startup_grace_seconds: float = Field(default=20.0, alias="GOVERNOR_STARTUP_GRACE_SECONDS")
    # VRAM in use beyond Jarvis's own model before the governor treats it as an external
    # workload worth yielding to (a game, a renderer). A normal desktop is 1-2 GB.
    governor_external_vram_floor_mb: float = Field(default=2048.0, alias="GOVERNOR_EXTERNAL_VRAM_FLOOR_MB")
    # How far the external share may grow *beyond what it was when the model launched* before
    # the governor yields. Relative, because a desktop that already holds 2.3 GB is not a game.
    governor_external_vram_growth_mb: float = Field(default=1024.0, alias="GOVERNOR_EXTERNAL_VRAM_GROWTH_MB")
    # How far the external share may grow *beyond what it was when the model launched* before
    # the governor yields. Relative, because a desktop that already holds 2.3 GB is not a game.
    governor_external_vram_growth_mb: float = Field(default=1024.0, alias="GOVERNOR_EXTERNAL_VRAM_GROWTH_MB")
    governor_queue_timeout_seconds: float = Field(default=3.0, alias="GOVERNOR_QUEUE_TIMEOUT_SECONDS")
    governor_watchlist_path: str = Field(default=os.path.join(BASE_DIR.parent, "governor_watchlist.json"), alias="GOVERNOR_WATCHLIST_PATH")
    governor_process_poll_interval: float = Field(default=2.0, alias="GOVERNOR_PROCESS_POLL_INTERVAL")
    governor_process_launch_debounce: float = Field(default=4.0, alias="GOVERNOR_PROCESS_LAUNCH_DEBOUNCE")
    governor_process_recovery_debounce: float = Field(default=3.0, alias="GOVERNOR_PROCESS_RECOVERY_DEBOUNCE")

    # Memory & Context Compaction Settings
    memory_db_path: str = Field(default=os.path.join(BASE_DIR, "data", "jarvis_memory.db"), alias="MEMORY_DB_PATH")
    memory_max_context_tokens: int = Field(default=8192, alias="MEMORY_MAX_CONTEXT_TOKENS")
    memory_max_message_count: int = Field(default=20, alias="MEMORY_MAX_MESSAGE_COUNT")
    memory_tool_pruning_char_threshold: int = Field(default=200, alias="MEMORY_TOOL_PRUNING_CHAR_THRESHOLD")

    # Safety & Tool Limits Settings (Stage A)
    max_tool_calls_per_turn: int = Field(default=15, alias="MAX_TOOL_CALLS_PER_TURN")
    # Tool execution pipeline (app/agent/tool_pipeline.py): every tool runs off the event loop
    # under a timeout, and oversized results are trimmed (head + tail) before the model sees them.
    tool_default_timeout_seconds: float = Field(default=60.0, alias="TOOL_DEFAULT_TIMEOUT_SECONDS")
    # The user's public handles for the `coding` tool (PLAN 4.23b). Empty = the model asks, and passes user= per call.
    codeforces_handle: str = Field(default="", alias="CODEFORCES_HANDLE")
    leetcode_username: str = Field(default="", alias="LEETCODE_USERNAME")
    atcoder_user: str = Field(default="", alias="ATCODER_USER")
    tool_result_max_chars: int = Field(default=12000, alias="TOOL_RESULT_MAX_CHARS")
    confirmation_timeout_action: str = Field(default="deny", alias="CONFIRMATION_TIMEOUT_ACTION")
    # How long an unanswered CONFIRMATION_REQUIRED ask stays valid. When it lapses Jarvis says
    # so (through the awareness monitor) and a late "yes" is refused and re-asked. 0 = never.
    confirmation_timeout_seconds: float = Field(default=90.0, alias="CONFIRMATION_TIMEOUT_SECONDS")
    # The same for a turn asked from the phone or iPad: switching apps there suspends the page, so the
    # card can't be seen until the user is back (2026-11-09: a write_file ask lapsed unseen).
    remote_confirmation_timeout_seconds: float = Field(default=600.0, alias="REMOTE_CONFIRMATION_TIMEOUT_SECONDS")
    # chat_mode=SYSTEM (writes anywhere outside the protected folders without asking) is honoured only
    # when this is on. No client sends it; a request asking for it gets WORKSPACE (audit F-006).
    system_mode_enabled: bool = Field(default=False, alias="SYSTEM_MODE_ENABLED")

    # Spoken replies (/api/voice/say). "kokoro" = Kokoro-82M on the CPU, fully local (default);
    # "edge" = Microsoft's edge-tts cloud voices. With kokoro selected and its files missing,
    # speech is skipped unless the cloud fallback is explicitly allowed.
    voice_tts_backend: str = Field(default="kokoro", alias="VOICE_TTS_BACKEND")
    voice_tts_cloud_fallback: bool = Field(default=False, alias="VOICE_TTS_CLOUD_FALLBACK")
    kokoro_model_path: str = Field(
        default=os.path.join(BASE_DIR.parent, "models", "tts", "kokoro", "kokoro-v1.0.onnx"),
        alias="KOKORO_MODEL_PATH",
    )
    kokoro_voices_path: str = Field(
        default=os.path.join(BASE_DIR.parent, "models", "tts", "kokoro", "voices-v1.0.bin"),
        alias="KOKORO_VOICES_PATH",
    )
    kokoro_speed: float = Field(default=1.0, alias="KOKORO_SPEED")

    # Voice mode (app/voice/voice_mode.py, PLAN 4.9): Laya picks a command's action and
    # arguments, code runs it, MiniCPM (the fast slot) handles talk, doubt and writing. Laya is a
    # GPU sidecar in its own venv (torch stays out of this one), alive while voice mode is on.
    laya_python: str = Field(default="tools/laya-venv/Scripts/python.exe", alias="LAYA_PYTHON")
    laya_server_script: str = Field(default="scripts/laya_server.py", alias="LAYA_SERVER_SCRIPT")
    laya_model_dir: str = Field(default="tools/laya-voice", alias="LAYA_MODEL_DIR")
    laya_port: int = Field(default=18004, alias="LAYA_PORT")
    # A plan below this (min over the answers it used) goes to MiniCPM with tools instead.
    voice_mode_min_confidence: float = Field(default=0.5, alias="VOICE_MODE_MIN_CONFIDENCE")

    # Speech to text (faster-whisper). Measured 2026-10-03 on 24 Kokoro-spoken commands, word
    # error rate / p50 per utterance: tiny.en CPU 5.2% / 220 ms (25% when the word onset is
    # clipped), small.en CPU 4.0% / 1.3 s, large-v3-turbo CPU 1.2% / 7 s, large-v3-turbo GPU
    # int8_float16 1.2% / 234 ms at ~1.2 GB VRAM. The GPU model only fits next to the fast model,
    # so it is loaded while voice mode is on and the CPU model serves the rest of the time.
    whisper_cpu_model: str = Field(default="small.en", alias="WHISPER_CPU_MODEL")
    whisper_gpu_model: str = Field(default="large-v3-turbo", alias="WHISPER_GPU_MODEL")
    # Optional cuBLAS 12 / cuDNN 9 directory for faster-whisper on CUDA.
    whisper_cuda_dll_dir: str = Field(default="", alias="WHISPER_CUDA_DLL_DIR")

    # CPU Whisper is the default. Existing installs can still opt in to the Bark sidecar.
    stt_engine: str = Field(default="whisper", alias="STT_ENGINE")  # "whisper" | "bark"
    bark_python: str = Field(default="tools/laya-venv/Scripts/python.exe", alias="BARK_PYTHON")
    bark_server_script: str = Field(default="scripts/bark_server.py", alias="BARK_SERVER_SCRIPT")
    bark_model_dir: str = Field(default="tools/bark-pro", alias="BARK_MODEL_DIR")
    bark_port: int = Field(default=18006, alias="BARK_PORT")
    # Stopped after this long unused on the CPU (~3.4 GB of RAM while it runs); 0 = never.
    bark_idle_seconds: float = Field(default=300.0, alias="BARK_IDLE_SECONDS")

    # The local model runtime. llama.cpp is the only one; routing decisions carry this name.
    model_runtime: str = Field(default="llama_cpp", alias="MODEL_RUNTIME")

    # Context Engine & RAG Settings (CPU-Only)
    # Embedding sidecar (app/rag/embedding_sidecar.py): a small embedding GGUF served by
    # llama-server on the CPU, started on the first vector and stopped after the idle window.
    # Without it (disabled, or no model file) vectors come from a hashed bag of words, which
    # has no semantic signal and cannot be thresholded.
    rag_embedding_sidecar_enabled: bool = Field(default=True, alias="RAG_EMBEDDING_SIDECAR_ENABLED")
    rag_embedding_model_path: str = Field(
        default="models/embeddings/nomic-embed-text-v1.5.Q8_0.gguf", alias="RAG_EMBEDDING_MODEL_PATH"
    )
    rag_embedding_port: int = Field(default=18003, alias="RAG_EMBEDDING_PORT")
    rag_embedding_idle_seconds: float = Field(default=300.0, alias="RAG_EMBEDDING_IDLE_SECONDS")
    rag_embedding_threads: int = Field(default=8, alias="RAG_EMBEDDING_THREADS")  # 0 = all cores; 8 keeps a first index off the 95% CPU mark on the 20-thread laptop
    rag_embedding_pooling: str = Field(default="mean", alias="RAG_EMBEDDING_POOLING")
    # nomic-embed is trained with these task prefixes; other models want others (or none).
    rag_embedding_query_prefix: str = Field(default="search_query: ", alias="RAG_EMBEDDING_QUERY_PREFIX")
    rag_embedding_document_prefix: str = Field(default="search_document: ", alias="RAG_EMBEDDING_DOCUMENT_PREFIX")
    # Three cuts on the reranked cosine score, measured on nomic-embed against this repo's own
    # code (497 chunks): a real question peaks at 0.71-0.97 while everything unrelated sits at
    # 0.52-0.65. Nothing below the floor reaches the prompt; nothing more than the gap below
    # the best chunk does either; and when the top six are within the peak of each other the
    # query has no target in the workspace ("why?", "what is the weather" all score 0.55-0.63
    # flat) and nothing is injected at all.
    rag_min_relevance: float = Field(default=0.62, alias="RAG_MIN_RELEVANCE")
    rag_relevance_gap: float = Field(default=0.15, alias="RAG_RELEVANCE_GAP")
    rag_min_peak: float = Field(default=0.04, alias="RAG_MIN_PEAK")
    rag_device: str = Field(default="cpu", alias="RAG_DEVICE")
    rag_chunk_size: int = Field(default=1024, alias="RAG_CHUNK_SIZE")
    rag_chunk_overlap: int = Field(default=128, alias="RAG_CHUNK_OVERLAP")

    # Context Manager Budgeting & KV Cache Safeguards
    context_reserved_output_tokens: int = Field(default=2048, alias="CONTEXT_RESERVED_OUTPUT_TOKENS")
    context_tier2_max_attachment_tokens: int = Field(default=8000, alias="CONTEXT_TIER2_MAX_ATTACHMENT_TOKENS")
    context_tier3_max_chunks: int = Field(default=5, alias="CONTEXT_TIER3_MAX_CHUNKS")
    context_tier4_max_messages: int = Field(default=20, alias="CONTEXT_TIER4_MAX_MESSAGES")
    # The one continuing Freeform thread (PLAN 4.18, app/memory/thread.py): a gap this long opens
    # a new episode; an episode's history past this many tokens folds its oldest half once, mid-turn
    # -- only the safety net now: compaction (app/memory/compaction.py, PLAN 4.25) summarizes first,
    # after a turn that passes 80% of the window (~18k tokens of history beside the head and tools).
    thread_episode_gap_hours: float = Field(default=3.0, alias="THREAD_EPISODE_GAP_HOURS")
    thread_episode_budget_tokens: int = Field(default=22000, alias="THREAD_EPISODE_BUDGET_TOKENS")
    context_include_summary: bool = Field(default=True, alias="CONTEXT_INCLUDE_SUMMARY")

    # Backward compatibility properties
    @property
    def llamacpp_server_exe(self) -> str:
        return self.llama_server_exe

    @property
    def llamacpp_main_model_path(self) -> str:
        return self.llama_main_model_path

    @property
    def llamacpp_fast_model_path(self) -> str:
        return self.llama_fast_model_path

    @property
    def llamacpp_host(self) -> str:
        return self.llama_host

    @property
    def llamacpp_port(self) -> int:
        return self.llama_port

    @property
    def llamacpp_ctx_size(self) -> int:
        return self.llama_ctx_size_main

    @property
    def llamacpp_gpu_layers(self) -> int:
        return self.llama_n_gpu_layers

    @property
    def llamacpp_extra_args(self) -> list[str]:
        return self.llama_extra_args

    @property
    def llamacpp_startup_timeout_seconds(self) -> float:
        return self.llama_startup_timeout_seconds

    @property
    def database_url_resolved(self) -> str:
        """``database_url`` with a relative sqlite path made absolute under the backend directory."""
        url = self.database_url
        for prefix in ("sqlite:///./", "sqlite:///"):
            if url.startswith(prefix):
                rest = url[len(prefix):]
                if not os.path.isabs(rest) and not rest.startswith(("/", ":memory:")):
                    return "sqlite:///" + os.path.join(BASE_DIR, rest).replace("\\", "/")
                break
        return url


settings = Settings()
MAX_TOOL_CALLS_PER_TURN: int = settings.max_tool_calls_per_turn
