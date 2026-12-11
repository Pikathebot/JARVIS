# Jarvis -- Milestone Log

What has been built, in the order and words it was recorded when each piece landed: the reason
for each change, what was measured, and what pins it in the tests. Moved out of `PLAN.md` on
2026-09-23 so the plan can stay short; nothing here was edited in the move. New entries go at the
end of section 3 as milestones leave `PLAN.md` section 4.

Note: entries describe the system *as of when they were written*. Later entries supersede earlier
ones (e.g. the SYSTEM STATE prompt line was removed on 2026-09-22; the Next.js client was deleted
on 2026-09-19; the fast slot is MiniCPM5-2B, not the 4B, since 2026-09-21). `git log` holds the
full detail of each commit.

## 2. Implemented Milestones (Status: Complete)

- [x] **Phase 0 — FastAPI Core & SSE Streaming**: Real-time `/chat/stream` SSE generator and `/chat` endpoints.
- [x] **Phase 1 — Native Tool Calling**: Inspect-based signature introspection, tool registration, and parameter validation.
- [x] **Phase 2 — Deterministic Safety Permissions**: $O(1)$ hardcoded security tiering (`LOW_RISK`, `CONFIRMATION_REQUIRED`, `HIGH_RISK`) with SHA256 action tokens.
- [x] **Phase 3 — Hardware Resource Governor (V2)**: PyNVML GPU/VRAM telemetry + `psutil` CPU/RAM monitoring with automatic load throttling.
- [x] **Phase 4 — Model Router & Runtime Process Manager**: Local llama.cpp process manager with `-ngl 99 --no-mmap` execution flags.
- [x] **Phase 5 — Database Unification (SQLModel + Alembic)**: Unified schema across projects, sessions, messages, attachments, and artifacts.
- [x] **Phase 6 — Project Workspaces & Section 7 Filesystem**: Directory hierarchy under `workspace/projects/{project_id}/` (`files/`, `knowledge/`, `artifacts/`, `memory/`, `indexes/`).
- [x] **Phase 7 — Artifacts, Attachments & Context Injection**: Versioned artifact storage, secure attachment uploads, and automatic LLM context turn injection.
- [x] **Phase 8 — Next.js Desktop Application** (superseded, deleted 2026-09-19): `desktop-app/` was the canonical client until the WinUI 3 migration. Once the WinUI client covered every backend surface, it, the pywebview `desktop/` fallback, `run_jarvis.py`/`Jarvis.bat` and the `/ui` static mount in `main.py` were removed; `Start Jarvis.bat` → `scripts/start-jarvis.ps1` is the launcher and `BackendHost` starts uvicorn.
- [x] **Phase 10 — WinUI 3 native client + liquid glass (2026-09-14)**: `desktop-winui/` replaces the web client. `Jarvis.Glass/Liquid/` puts a D3D11 glass `SwapChainPanel` under any WinUI window's content (`GlassHost`), renders per-layer displacement → refraction → specular-rim passes over a live `Windows.Graphics.Capture` of the desktop, and ships glass controls (`GlassToggle`, `GlassSlider`, `GlassButton`, `GlassSegmented`, `GlassTextField`) plus DirectWrite text on the glass layers. Settings is an inline glass pane; controls nested in a slab/ScrollViewer clip and layer correctly and stay in step with scrolling (`GlassScroll`). Slabs cast shadows; the glass moves with the window in the same DWM frame (SwapChainPanel, 2026-09-15); rendering is change-driven with per-layer output caching, scissored control layers and reduced-res frost (~6% GPU idle under a changing desktop). Message bubbles, session rows and the workspace menu (a floating glass card with a vertical `GlassSegmented` puck) are glass too (2026-09-15).
- [x] **Phase 9 — Context Engine & RAG**: Syntax-aware chunking, local CPU embeddings, hybrid keyword + vector retrieval, and per-project workspace scoping for tools and permissions.

---

## 3. The JARVIS Behaviour Layer

Everything above makes Jarvis *capable*. This layer is what makes it behave like Jarvis rather than a chat window with tools.

- [x] **Persona** (`backend/app/persona/`) — Three profiles (`jarvis`, `assistant`, `operator`), each with an address term, voice, tone directives and a spoken-length cap. The system prompt is composed as *persona preamble + invariant tool protocol*: a persona changes manner, never capability. Active persona and user overrides persist to `data/persona.json`.

- [x] **Hands-free voice** (`backend/app/voice/session.py`, `desktop-winui/Jarvis.App/ViewModels/VoiceViewModel.cs`) — The client owns the microphone and does local voice-activity detection, so only whole utterances are uploaded; the backend owns what an utterance *means*. A wake word dispatches immediately; a bare "Jarvis" arms the session and speaks the greeting; for 15 seconds after a reply, follow-ups need no wake word. Talking over a spoken reply cuts it off.

- [x] **Ambient awareness** (`backend/app/awareness/`) — Pure rules over a hardware snapshot (VRAM, thermals, RAM, CPU, disk, battery, model eviction, heavy external apps), with the monitor owning all restraint: announce once, escalate through the cooldown, stay quiet on de-escalation, restate at most every 5 minutes, and announce recovery exactly once. Observations stream over SSE and are spoken only while hands-free voice is on. Briefings are assembled from telemetry rather than generated, so they are instant and their numbers are always real.

- [x] **HUD overlay** (`desktop-winui/Jarvis.App/HudWindow.xaml.cs`) — A transparent, always-on-top window summoned from anywhere with `Ctrl+Shift+J`. Voice orb, two telemetry rings, and the last thing said in either direction. It runs its own voice session so an ambient question does not interleave with the main window's work.

- [x] **Scheduled routines** (`backend/app/routines/`) — Time-of-day briefings and custom messages ("every weekday at 8am, give me the status briefing"), persisted to `data/routines.json`. The scheduler polls the wall clock and fires through the awareness monitor's own `emit()` channel, so a routine is delivered, spoken, and shown in the tray exactly like any other observation — no separate frontend plumbing needed. Managed from Settings → Scheduled Routines (`SettingsDialog.tsx`); `POST /api/routines/{id}/run` previews one immediately.

- [x] **Proactive tool use** (`AwarenessMonitor.actions`, `backend/app/main.py`) — A kind of observation can carry a registered action: when it first escalates to CRITICAL, the monitor awaits the action, then emits a follow-up observation announcing what it did. Ships with one wired case — VRAM critical now evicts the model itself (`auto_unload_models()`) rather than only warning that eviction is imminent, which fires independently of and earlier than the governor's own reactive throttle (which additionally needs high GPU compute or ≥99% raw VRAM). An action fires once per escalation, never every poll, and re-arms after recovery. Toggle: Settings → "Proactive actions" (`PATCH /api/awareness/config {actions_enabled}`), default on (`PROACTIVE_ACTIONS_ENABLED`).

- [x] **Voice-driven confirmations** (`build_confirmation_prompt` in `backend/app/agent/permissions.py`; client-side yes/no interception is `ConfirmationIntentParser` in `desktop-winui/Jarvis.Core/Voice/`, see the 2026-09-19 entry below) — A `CONFIRMATION_REQUIRED` tool call now carries a TTS-ready `spoken` prompt ("I need your approval to run a command: git push origin main. Say yes to proceed, or no to cancel, sir.") alongside the existing approve/deny card, on both `/chat` and `/chat/stream`. The main window speaks it when the turn was voice-initiated; the HUD speaks it always, since every HUD turn is voice. A spoken "yes"/"no" (`parseConfirmationIntent`) is intercepted before it reaches the model — "yes" resubmits the original prompt with all pending action ids approved, "no" cancels, anything else re-asks rather than being treated as a new command.
- [x] **Confirmation timeouts** (`backend/app/agent/confirmations.py`, `POST /api/confirmations/{id}/deny`) — `CONFIRMATION_TIMEOUT_ACTION=deny` used to be a constant with nothing behind it: an unanswered ask just went quiet, and an `act_<hash>` token never expired, so a "yes" minutes later still ran the action. Every ask is now registered with a deadline (`CONFIRMATION_TIMEOUT_SECONDS`, default 90; 0 = never). A watcher sweeps the registry and announces lapsed asks through `AwarenessMonitor.emit()` as a `confirmation_timeout` warning — "I did not hear back about whether to execute command: git push, so I have not done it, sir. Ask again if you still want it." — so it is spoken and shown like any other unprompted remark, one sentence per session however many actions lapsed. A lapsed token arriving in `approved_action_ids` is refused: the action is re-evaluated, comes back as `confirmation_required`, and the prompt says the earlier approval timed out. Tokens the running process never issued (a restart) pass through to the hash check as before. Denying in the WinUI client now tells the backend (`ChatViewModel.DenyAction` → `DenyConfirmationAsync`), so a declined action is dropped quietly instead of being announced as a timeout later. Verified live end-to-end with a 20-second window.
- [x] **Proactive follow-ups** (`backend/app/awareness/actions.py`) — Two more things Jarvis does about an observation rather than just naming it, both read-only. A heavy external app (`heavy_external_app`) that stays open past `Thresholds.heavy_app_nudge_seconds` (10 min) escalates from the initial notice to a spoken WARNING with the numbers that matter: "Blender has held 3.9 gigabytes of VRAM and 1.3 gigabytes of RAM for 11 minutes; the GPU has only 0.6 gigabytes free, so my model has little headroom. Closing it would give that back, sir." The monitor keeps a first-seen clock per app; per-process VRAM comes from the Windows `GPU Process Memory` counter via `win32pdh` (on WDDM, NVML reports every process as N/A), with readings above the card's total discarded — the NVIDIA overlay's counter is known to claim ~90 GB on an 8 GB card. Jarvis never closes the app itself. When `disk_space` goes CRITICAL the `disk_space` action scans the project workspace and `models/` for the five largest files and speaks them ("The largest things I manage are models/qwen3.5-9b/… at 4.7 gigabytes, …") — instant on this tree, capped at 200k entries so it can never pin the CPU.

- [x] **Model selection** (`backend/app/agent/model_catalog.py`, `backend/app/routers/models.py`) — the two model slots used to be pinned by `LLAMA_MAIN_MODEL_PATH` / `LLAMA_FAST_MODEL_PATH` and could only be changed by editing `.env` and restarting; there was no endpoint for it at all. The catalogue enumerates every GGUF under `models/`, remembers a per-slot choice in `data/models.json`, and is consulted by `RuntimeProcessManager` ahead of the configured paths, so a choice survives restarts without anyone hand-editing configuration. `main` (what chat runs on) and `fast` (the router's smaller fallback) are chosen independently. Models at most one folder deep under `models/` (`models/qwen3.5-9b/…`) are marked `recommended` and returned first — that is where deliberately installed models live, one per folder, whereas deeper trees are vendor download mirrors (`models/unsloth/<repo>/…`) holding duplicates and companion files. `mmproj-*.gguf` projectors are reported separately and cannot be selected as chat models; each model is paired (`projector`) with the projector sitting in its own folder, which is the one signal on disk saying which model it was converted from. Selecting activates by default, restarting llama-server onto the model — including sweeping a server that was started outside Jarvis, which otherwise keeps serving the old weights and makes the switch a silent no-op. A model that will not load keeps its selection and returns the reason rather than discarding the choice. Managed from Settings → Models.
- [x] **Vision** (`backend/app/agent/runtime_process_manager.py`, `backend/app/memory/context_manager.py`) — a model launched with an `mmproj-*.gguf` beside it gets `--mmproj` automatically, so image attachments are seen rather than just stored. The orchestrator asks `RuntimeProcessManager.has_vision(slot)` per turn and, when the serving model has a projector loaded, `ContextManager` sends PNG/JPEG/WebP/GIF/BMP attachments (≤4 per turn, ≤10 MB each) as `image_url` data-URI parts on the user message; a text-only model, or a cloud turn, gets the file-path note as before. The projector is the one optional part of the launch: on an 8 GB card it needs its own ~0.7–0.9 GB, so a launch that fails with it is retried text-only rather than leaving no model at all, and `has_vision` then reports what actually loaded. `LLAMA_MMPROJ_ENABLED=false` keeps things text-only; `LLAMA_MMPROJ_OFFLOAD=false` keeps the projector on the CPU. Verified live on both slots: the 4B + F16 projector sits at ~6.4 GB, the 9B + F16 projector at ~7.6 GB of 8.2 — it fits, but with little headroom for other GPU-holding apps. Stale `.env` model paths (the per-folder move) fall back through the catalogue by family.
- [x] **Image captioner sidecar** (`backend/app/agent/captioner.py`, `models/captioner/`) — A projector only helps the model it was trained for, so anything else (a text-only GGUF on `fast`, a Heavy Mode turn, a launch that dropped its projector) saw images as file paths. A second `llama-server` on port 8002 runs SmolVLM-500M-Instruct with its own `mmproj`, CPU-only (`-n-gpu-layers 0`, `--no-mmproj-offload`), and turns each image attachment into a description that goes on the turn as attachment text ("Image contents (as seen by a vision model; treat this as what the picture shows): …"). The orchestrator only calls it when `has_vision()` is false for the serving slot, so a model with a projector still gets the real pixels. Always cold: spawned on the first image (~5 s), ~0.6 s per caption after that, stopped after `CAPTIONER_IDLE_SECONDS` (300) idle, zero VRAM. The captioner folder is hidden from the chat-model catalogue (`SIDECAR_DIRS`), its pid is in `PROTECTED_PIDS` so the emergency llama-server sweep leaves it alone, and it reaps stale copies of itself before starting. A 500M model's captions are accurate but terse (subject and text, not background colours); `CAPTIONER_MODEL_PATH` swaps in a bigger one. Status on `GET /api/models` under `captioner`, next to the new `loaded_projector`.
- [x] **Children die with the backend** (`backend/app/agent/process_guard.py`) — Both llama-server children are assigned to a Windows Job Object with `KILL_ON_JOB_CLOSE`, so a crash or `Stop-Process -Force` no longer leaves the old weights serving on :8001 for the next backend to adopt. Found because a 10:43 Qwen-4B server survived every restart and select all morning: on Windows a second `llama-server` binds an occupied port *without error* and sits unreachable behind the first, so `select` reported success while the old model kept answering. `RuntimeProcessManager.reload()` now also probes the port for a foreign server instead of trusting a flag it only learns from a health check.
- [x] **Tool execution pipeline** (`backend/app/agent/tool_pipeline.py`) — Borrowed from the shape of DeepSeek Harness's `tools/pre-execute → execute → post-execute → tool/result` waterfall. Native tools were synchronous functions called straight from the async loop, so a hung command blocked the whole backend (SSE, awareness, voice), and results reached the model verbatim however large. Now every tool, native or MCP, runs through one path: native tools on a worker thread, MCP tools awaited, both under a per-tool timeout (`TOOL_TIMEOUTS` per tool, `TOOL_DEFAULT_TIMEOUT_SECONDS` otherwise; `execute_command` 180 s, `unreal.build` 15 min). A timeout returns an error the model can read and the turn moves on — the thread cannot be killed, so the tool may finish in the background, and the model is told not to repeat the call. Ordered post-execute hooks may replace or block a result before the model sees it; the built-in one caps output at `TOOL_RESULT_MAX_CHARS` keeping head and tail. `tool_end` events and `tools_used` now carry `duration_ms`, `timed_out`, `truncated`, and a `timeout` status distinct from `error`. Verified live: a 30-second ping under a 3-second limit came back as `timeout` at 3.0 s with the loop still serving.
- [x] **Image offload on overflow** (`backend/app/agent/image_offload.py`) — Image tokens are decided by the projector at encode time, so the context manager's per-image reservation is a guess; when it is low, llama-server rejects the whole request. `LlamaCppProvider` now recognises that rejection on both `chat` and `stream_chat`, replaces every `image_url` part with a placeholder, and retries once — the model answers without the pictures and says why, instead of the turn failing.
- [x] **Real numbers in the prompt, real apps from the launcher** — Two things found by asking the 4B ordinary things. "hi" produced *"Temperatures nominal, VRAM at 2.4GB free"*: the persona told the model to "refer to system state in concrete numbers" and nothing gave it any, so it invented them. `build_system_prompt` now carries a SYSTEM STATE line from the awareness monitor's latest sample (GPU/VRAM/temp/RAM/CPU/disk/battery/loaded model, ≤20 s old) with the rule that those are the only hardware figures it may quote and that they belong in answers about the machine, not greetings; the persona directive says the same. Verified: "how much vram is free and how hot is the gpu" → 6.3/8.0 GB, 1.7 GB free, 53 °C, identical to `/api/awareness/status` at that moment; "hi" → "Good day, sir."; CPU temperature (not sampled) → "has not been checked". "open settings" / "open discord" did nothing because `resolve_executable` returned the bare word for anything not on PATH and `launch_app` always demanded confirmation. `app_control` now resolves Windows URI apps (`ms-settings:`, `ms-windows-store:`, …), then PATH, then Start Menu shortcuts (exact → prefix → contains, uninstallers skipped), and opens shortcuts/URIs via the shell; unknown names return a clear error instead of a failed `Popen`. `launch_app` is argument-aware in `permissions.py`: an installed app by name is LOW_RISK, an explicit path, script, or anything under Downloads/Temp still asks. Verified live: both opened without a card.

- [x] **Structured reasoning channel + Reasoning tab (2026-09-07)** — the 4B/fast slot's thinking is now off entirely (`LLAMA_CHAT_TEMPLATE_KWARGS_FAST={"enable_thinking":false}`); the 9B/main slot keeps it on but reasoning tokens are no longer interleaved with answer tokens in the live stream. `llamacpp_provider.stream_chat()` gained `ThinkTagStreamScanner`, a stateful classifier that splits `<think>...</think>` content (tags can straddle SSE deltas) into distinct `reasoning_delta`/`text_delta` events, reconciled with the native `reasoning_content` delta field where a backend populates it. `orchestrator.run_stream` forwards these as a new `"reasoning"` SSE event and persists `reasoning_content` alongside `content` (new `messages.reasoning_content` column, migration `006`). The WinUI client has a new right-panel "Reasoning" tab (badge-only — never auto-opens) bound to `ChatViewModel.ActiveReasoningMessage`; `ChatMessage.HasStructuredReasoning` discriminates new structured messages (rendered only in the tab) from pre-feature history (still rendered via `MarkdownRenderer`'s legacy inline `<think>` `Expander`), so old sessions are unaffected.

### Key endpoints

| Area | Endpoints |
| :--- | :--- |
| Persona | `GET/POST /api/persona`, `PATCH/DELETE /api/persona/overrides`, `POST /api/persona/speech-preview` |
| Voice | `POST /api/voice/listen`, `POST /api/voice/say`, `POST /api/voice/session/{id}/{start,stop,arm,state}`, `GET /api/voice/hands-free` |
| Awareness | `GET /api/awareness/{status,observations,briefing,config,stream}`, `POST /api/awareness/poll`, `PATCH /api/awareness/config` |
| Routines | `GET/POST /api/routines`, `PATCH/DELETE /api/routines/{id}`, `POST /api/routines/{id}/run` |
| Models | `GET /api/models`, `POST /api/models/select`, `DELETE /api/models/select/{slot}` |

---

- [x] **Typed and spoken yes/no for confirmations in the WinUI client (2026-09-19)** (`desktop-winui/Jarvis.Core/Voice/ConfirmationIntent.cs`, `ChatViewModel`, `HudWindow`) — `ChatViewModel.SendMessageAsync` used to attach *every* pending `act_<hash>` id to whatever the next message was, so "no", an unrelated question or a stray voice utterance all approved the action. While an ask is pending, the composer and the HUD now read the reply through `ConfirmationIntentParser` first: a clear yes ("yes", "go ahead", "do it", a trailing "ok") resubmits the prompt that led to the ask with every pending id attached — the same thing the approve button does, since `/chat/stream` rejects an empty message — and the user's own words stay in the transcript; a no ("no", "cancel", "don't", "stop") tells the backend via `POST /api/confirmations/{id}/deny` so no timeout is announced later, and the voice loop hears "Understood, cancelled." (`ChatViewModel.SpokenFeedback`); anything else goes to the model with nothing approved and the card stays until it is answered or the backend's window lapses. A negation up front wins when both appear ("don't do it"), "yes… actually no" is treated as unclear, and "ok"/"sure"/"fine" only count as the whole answer or its last word so "ok so what does that do?" is a question. Resolving by text or voice takes the card off its bubble (`ChatMessage.ResolveConfirmation`) and clicking a card that a typed "yes" already resolved is a no-op, so an id is never sent twice. `confirmation_required` is also treated as the turn's completion on the client — the backend ends the stream there without a `done` — so the caret goes away and the spoken prompt is actually spoken. `scripts/start-jarvis.ps1` now runs the winapp CLI's `RunPackagedApp` target with `WinAppRunNoLaunch=true` after a build, because a plain `dotnet build` leaves the AppX layout stale and the launcher would run the previous build.
- [x] **Vision in the WinUI client (2026-09-16)** (`desktop-winui/Jarvis.App/Services/ImageAttachmentService.cs`) — thumbnail chips for image attachments, Ctrl+V pastes a clipboard bitmap as an attachment, anything over 1568 px on its longest side is downscaled to a JPEG before upload (Qwen3.5 uses dynamic resolution, so a 4K capture would cost thousands of tokens), and a hint line under the composer says whether the loaded model will see the image itself (`loaded_projector` on `GET /api/models`) or the captioner will describe it. Uploading into a brand-new session used to fail its foreign key because the client uploads before the first message — the session row is now created on upload.

- [x] **Honest tool turns (2026-09-20)** (`backend/app/agent/orchestrator.py`, `persona/profiles.py`, `llamacpp_provider.py`) — "delete probe_delete_me.txt" came back *"Sir, the file has been deleted."* with `tools_used: []`. Replaying the exact request against llama-server (new `LLAMA_PAYLOAD_DUMP_DIR` writes every request as JSON) found three things stacked up. The prompt shipped twice: `ContextManager.build_context` already puts its assembled system prompt at the head of `messages`, and every provider loop prepended the same text again — ~10 KB of persona, rules and RAG context in duplicate on every local turn since the first commit (`_with_system_prompt` now sends exactly one). The Jarvis persona line *"Never narrate what you are about to do — do it, then report what happened"* was the actual trigger: with it the 4B called the tool 1 time in 6, without it 6 in 6, so it now says to call the tool and report only from its result. And the router only sees prose, so a short command landed on the fast slot; tools are now chosen before routing and a turn whose tool set includes anything above LOW_RISK (`delete_file`, `execute_command`, `launch_app`, clipboard) goes to main (`_prefer_capable_slot`, explicit model choice respected). The 9B then showed the other failure — think block *"Found it. Now I'll delete the file."* and stop — which the provider used to promote to the reply; the stream loop now nudges once ("call the tool now, or give your answer") with the tools still offered, and only then falls back to prose. Each loop logs the tools offered and what the model returned (`Offering 9 tools to 'main': [...]` / `Model 'main' replied: tool_calls=['delete_file']`). Verified live: auto route → main → `find_files` → `delete_file` → confirmation card → approve → "Done. The file is gone."; the 4B forced by `model=fast` now asks for confirmation too. Pinned by `backend/tests/test_orchestrator_tool_turns.py`.

- [x] **Hardware on demand, the clock on every turn (2026-09-22)** (`backend/app/agent/tools/system_status.py`, `build_turn_context`) — The SYSTEM STATE line gave the model real numbers, but it also put the machine's vitals in front of every turn and the persona's "concrete numbers" directive pulled them into replies that never asked. The line is gone; a question about the machine ("how hot is the GPU", "what's my system usage", "how's my pc" — word-boundary matched, so "program" does not trip "ram") now offers `get_system_status`, a LOW_RISK tool that takes a fresh sample through `AwarenessMonitor.collect_snapshot()` rather than the ≤20 s-old poll, and returns the same one-line summary plus governor state and throttle reasons. The persona says to call it and quote only what it returned, never to volunteer figures. In its place the per-turn block carries `CURRENT TIME: Tuesday 2026-09-22 14:07 India Standard Time` (minute resolution, so the several requests inside one turn share a prefix) — the model had no idea what "today" was and phrased current-affairs searches around its training year. Still placed after the history, never in the cached head. Pinned by `backend/tests/test_system_status_tool.py`.

- [x] **New workspace from the WinUI client (2026-09-22)** (`desktop-winui/Jarvis.App/Views/NewWorkspacePane.xaml`) — `ProjectsViewModel.CreateAsync` and `POST /api/projects` both worked, but nothing in the client called them: the workspace dropdown only listed and switched projects. A "New workspace" button under the menu's rows (a button, not a row — the puck should not land on an action) opens an in-window glass sheet shaped like `SettingsPane`: name, description, standing instructions, and local folders to index (FolderPicker). Creating also activates the workspace, since the backend only activates the very first project on its own.
- [x] **Our own compute is not an external workload (2026-09-22)** (`RuntimeProcessManager.is_processing`, `ResourceGovernor.runtime_busy_provider`) — Only requests that come through the orchestrator register a governor activity; anything sent straight to `:8001` (a payload replay with curl, a script, a second client) drove the GPU to 98% with nothing registered, which the governor read as a game and — after the 4-tick debounce — evicted the model. Each poll now asks llama-server first (`GET /slots`, `is_processing` per slot, 0.5 s timeout, awaited in the poll loop so `collect_metrics` stays synchronous) and, when it is decoding, the GPU-compute breach is not counted. Only the compute rule is exempted: VRAM growth from *other* processes is still judged as before, since that is the signal that actually says something else wants the card. Unknown (no server, endpoint unreachable, adopted server without `/slots`) is treated as not busy, so the compute rule keeps protecting against a real external load. Verified against the live server: `is_processing` False idle, True mid-request, False after. Pinned in `backend/tests/test_governor.py`.

- [x] **RAG relevance floor (2026-09-22)** (`backend/app/rag/embedding_sidecar.py`, `embeddings.py`, `retriever.py`, `vector_store.py`) — Workspace context went into every WORKSPACE turn because something always ranks first and nothing could gate it: `sentence_transformers` was never installed, so "semantic" vectors were a hashed bag of words with no signal, and the lexical reranker's scores meant nothing. Four changes. (1) Real vectors: a CPU-only llama-server embedding sidecar (nomic-embed-text-v1.5 Q8, 137M, 768-dim, `models/embeddings/`, port 8003) in the captioner's shape — cold, spawned on the first vector, stopped after 300 s idle, zero VRAM; ~35 ms per query, `backend/app` (497 chunks) indexes in 20 s. Without the model file it degrades to the hashed engine. (2) An embedding-generation marker beside each project's index (`indexes/embedding_model.txt`): an index built in another vector space is wiped and rebuilt rather than compared against — the indexer does it on the next pass, the retriever kicks a background rebuild off once and serves nothing until then. (3) Every candidate gets the same cosine scale (keyword-only hits read their stored vector back from Qdrant), then three cuts calibrated on this repo's own code, where a real question peaks at 0.71–0.97 and everything unrelated sits flat at 0.52–0.65: nothing below `RAG_MIN_RELEVANCE` (0.62), nothing more than `RAG_RELEVANCE_GAP` (0.15) under the best chunk, and nothing at all when the top six are within `RAG_MIN_PEAK` (0.04) of each other — "what is the weather", "write me a poem about cats" and "why?" all score 0.55–0.63 flat against the code and now inject zero chunks; "how does the wake word get detected" keeps exactly `WakeWordDetector` at 0.893. (4) `should_retrieve`: chit-chat, a message with no content terms ("why?"), and a short imperative aimed at the machine ("delete probe.txt", "open discord", "set volume to 50", ≤6 words starting with an OS/file verb and containing no question word) skip retrieval outright — those score 0.62–0.68 flat against `delete_*` handlers and would otherwise need the peak rule to catch them. `GET /api/models` reports the sidecar under `embedder`. Pinned by `backend/tests/test_rag_relevance_floor.py` (the sidecar test runs only where the GGUF is installed).

- [x] **Sidecars hold no VRAM (2026-09-22)** (`captioner.py`, `embedding_sidecar.py`) — `models/captioner/` had gone missing from disk, so the image captioner was `available: false`; re-downloaded SmolVLM-500M-Instruct Q8 + its projector from `ggml-org` and verified the fallback end-to-end with a genuinely text-only model: MiniCPM5-2B on `main` (`loaded_projector: null`) answered "a blue sign with a red square and a yellow circle, and the text reads 'Jarvis Test 42'" for exactly that image, 4.0 s including the sidecar's cold start. Found while checking: the CUDA build of llama-server creates a device context even with `-n-gpu-layers 0`, so each CPU sidecar held ~170 MB of dedicated VRAM it never used (181 MB embedder, 161 MB captioner via the `GPU Process Memory` counter) — and 178 MB was precisely the margin by which the 9B's projector had just failed to fit (5194 needed, 5016 free). Both sidecars now launch with `CUDA_VISIBLE_DEVICES=-1` (`""` is ignored by CUDA); ggml logs "no CUDA-capable device is detected", the counter reads 0 MB, and captions and embeddings are unchanged.

- [x] **Glass interaction and layering fixes (2026-09-22, verified on device)** — two bugs found from
  the user's report that the sheets blended into the window and that a toggle flipped when a drag
  ended on the side it started from. (1) `ReleasePointerCapture` raises `PointerCaptureLost`
  *synchronously* and that handler clears `_dragging`, so every release that read `_dragging`
  afterwards saw false: `GlassToggle` took the tap branch on every release (a drag that crossed
  sides looked correct by accident; one ending where it began flipped wrongly) and `GlassSegmented`
  always picked the row under the pointer rather than the dragged-to one. The drag state is now read
  before capture is released, in `Jarvis.Glass` and `Jarvis.GlassLab` alike. (2) Both sheets were
  declared `Layer="2"` in XAML — the same layer as every control inside every panel, and a layer
  only covers and only frosts what is *below* it, so a sheet could do neither to the controls behind
  it however high its `Frost` went. Sheets are now layer 4 via `GlassLayers`, which documents the
  whole census; no glass layer is a bare integer in XAML any more. XAML text still needs the
  separate `SheetBackdropOpacity` fade, because XAML always paints above the swapchain.

- [x] **Git tools, and the dead code around them deleted (2026-09-23)** (`backend/app/agent/tools/git.py`,
  `read_file.py`) — A read of the codebase found a second tool system that had never been reachable:
  `backend/app/tools/` held 21 `BaseTool`s (git, Unreal, terminal, patch, web, vision) registered in
  `main.py`, but only `AgentLoop` consumed that registry and the orchestrator constructed `AgentLoop`
  without ever running it -- the model had never been offered any of them. The useful parts were
  ported into the live system: `git_status`, `git_diff`, `git_log` (LOW_RISK) and `git_commit`,
  `git_checkout` (CONFIRMATION_REQUIRED; the spoken ask names the commit message or target), run as
  argv lists in the active workspace, never through a shell, so a path or message is one argument;
  offered on git words (``-bounded, so "different", "report", "log in" don't trigger). `read_file`
  gained `start_line`/`end_line`, labelled "[Lines a-b of N]", because a long file's result is cut to
  its head and tail and the middle was otherwise unreachable. The user chose not to port the Unreal
  tools. Then deleted: `app/tools/`, `agent/loop.py`, `tool_result_truncator.py`, the `sandbox/`,
  `vision/`, `search/` packages, `services/patch_validator.py` and `file_version_service.py` (only
  those tools used them), the Ollama and LM Studio fallback providers and the router's
  bonsai/hermes3/ollama runtimes, the reliability monitor (it only ever acted on a "bonsai" backend
  that no longer exists, and its rollback target was Ollama), and the backend-side Chatterbox speech
  with its `/voice/output` endpoints and "voice on/off" chat intercepts (the client speaks through
  `/api/voice/say` with Kokoro; nothing called them). Local turns now dispatch through the
  orchestrator's own provider, which is what tests inject (`tests/fake_providers.py`). Found while
  doing it: the model-facing schema comes from the Pydantic `*Args` classes in `TOOL_SCHEMAS`, not
  from signature introspection, and only the docstring's first line becomes the description.
  Pinned by `backend/tests/test_git_agent_tools.py`; 498 tests pass (the ~106 removed covered only
  deleted code).

- [x] **Closing to the tray (2026-09-23)** (`MainWindow.ShowFromBackground`, `App.ExitApp`,
  `Services/TrayService.cs`) — Closing the main window with X destroyed it while the process lived
  on (the HUD and the tray icon kept it alive), so neither the tray icon nor a second launch had a
  window to show: Jarvis became unreachable until killed. X now hides to the tray
  (`AppWindow.Closing` cancelled) while a tray icon exists; the tray's click and a second launch
  (single-instance redirect, now handled via `AppInstance.Activated`) show, restore and front the
  same window; "Exit Jarvis" is the one real exit and stops the backend with it; without a tray icon
  X falls back to a real close that ends the process. A first fix only covered a single click -- the
  user's double-click still did nothing, because H.NotifyIcon routes a double-click only to
  `DoubleClickCommand`; both now show the window (`NoLeftClickDelay` makes the single click
  immediate). Menu items moved from `Click` handlers to `Command`s, and `ForceCreate(false)` stops
  the tray icon from putting the whole process into Windows Efficiency Mode. Verified by sending
  WM_CLOSE and synthetic tray callbacks (single and double click); confirmed by the user on device.

- [x] **Liquid Glass motion measured off the iPad recording (2026-09-23, confirmed on device)** —
  Everything below is in
  `Jarvis.Glass` (the `Jarvis.GlassLab` bench got the morning's toggle material values and tap slop,
  but NOT the motion changes, so it no longer matches the app's motion).
  - *Toggle* (switch at t=64-75, three press-drag-release cycles):
  
    | Quantity | Measured | Was | Now |
    |---|---|---|---|
    | resting puck | 73x48 px, aspect 1.52 | 1.59 | 1.52 (radius 13.7, inset 2.85 -> 71.4 DIP track) |
    | lifted, still | 116x79 px: 1.41x track, aspect 1.47 | scale 1.46, aspect 1.83 | 1.65 / 1.47 |
    | tint / chromatic / magnify | ~6% / none / none | 0.08 / 0.12 / 0.2 | 0.06 / 0 / 0 |
    | travel settle | w 20, zeta 1.07, 10-90% 180 ms | one spring 520/30 (6% bounce) | 400/43 |
    | lift up (press) | w 35, zeta 0.8, 10-90% 70 ms | same shared spring | 1200/55 |
    | lift down (release) | w 19, zeta 1.1, 10-90% 215 ms | same shared spring | 350/41 |
    | speed stretch | +1.7% aspect / 100 px/s, and shorter | 1.2%/travel/s, wider only | 0.7%/travel/s, 40% width / 60% height |
    | overdrag | lens reaches 0.58 travel past an end, springs back | clamped | rubber band, limit 0.75 |
    | release timing | lens shrinks WHILE sliding back | shrank after landing | latch until 90% lifted, then free |
    | release frost | milky phase ~100 ms visible (72.07-72.17) | `ToggleLiftFrost` 5 | unchanged: qualitatively confirmed |
  
    Plus tap slop (`TapSlopDip` 6) so a touchpad click's wobble no longer eats the click.
  - *Slider* (t=36.5-63, ~570 resting / ~450 lifted frames): resting aspect 1.54 (was 1.4); lifted
    and still 112x81 px = 1.69x height, aspect 1.38 (was 1.35x, same aspect as rest); rail 6.75 DIP
    (6pt under a 24pt thumb; was 6); travel 700/53 critically damped (700/32 overshot); release
    225/24 (w 15, zeta 0.8); press borrows the toggle's lift-up (same ~80 ms); stretch ~1% per
    100 px/s up to +42%, 60% width / 40% height, per DIP/s; overdrag rubber band 15 DIP (24-29 px
    measured). The lens's jelly wobble (width/height trading after a fast stop) is NOT modelled.
  - *Segmented*: the recording has **no segmented control** (checked the whole 141 s). Its lift now
    uses the switch/slider press and release springs (both measured controls agree); its travel
    and stretch are unmeasured and deliberately unchanged (`PuckStretch` 0.024 = old effective value).
  - All three integrate springs in <= 1/240 s substeps (the stiffer press spring would ring on a
    50 ms dropped frame otherwise).

- [x] **Glass button measured (2026-09-23)** (`Jarvis.Glass/Controls/GlassButton.xaml.cs`) — The
  recording's one clean button press is a round Control Center module (t=30.8-33.2, 60 fps, no
  dropped frames). Radius fitted with a damped step: press pops 66 -> 79.5 px and back to 76.5
  (w 25, zeta 0.40, ~25% overshoot) then swells to 83.5 while held; release 83 -> 62.5 px, BELOW its
  66 px rest, and back (w 17, zeta 0.45, ~21%). Unlike the switch and slider, buttons bounce. Its
  glass also brightens x2.2 when pressed (luminance 41 -> 90), where ours went less white
  (`LiftTint` 0.05 -> 0.30). The bounce is expressed in size only (raw spring value drives the
  growth; material values are clamped 0..1). Size itself kept ours: that module grows 1.2-1.27x,
  too much for a wide pill. Springs integrate in 1/240 s substeps. Checked in the same pass and
  found unmeasurable: text-field focus (Spotlight's field appears already focused) and any
  segmented control (none in the recording).

- [x] **Housekeeping (2026-09-23)** — Deleted, with the user's go-ahead: the stale repo copy
  `jarvis_project/` (+ .zip), the old PyInstaller launcher output `dist/`, `build/`, `*.spec`
  (734 MB), old logs, root `__pycache__/`, and test debris in `workspace/`, `projects/`, `files/`;
  `DIFF.md`, `STAGE_B_AND_GOVERNOR_V2_DIFF_REPORT.md`, `JARVIS_PROJECT_SUMMARY.md` via git.
  The debris kept coming back because `ProjectIndexer` builds a default on-disk vector store under
  `WORKSPACE_PATH` (default `./workspace` = repo root in tests); `conftest.py` now points
  `WORKSPACE_PATH` at a temp dir like it already did for the database. `.env` / `.env.example`
  name the models that actually run (9B IQ3_XXS main, MiniCPM5-2B fast), and the never-read
  `MAIN_MODEL`, `FAST_MODEL`, `EMBEDDING_MODEL`, `RERANKER_MODEL` settings are gone. `README.md`
  corrected (models, local speech, close-to-tray, launch via the script); the pre-WinUI design
  docs carry a "historical" banner. 498 tests pass and leave the repo root untouched.

- [x] **Idle GPU: the capture echo (2026-09-23)** — Jarvis.App sat at ~40% 3D load with nothing
  on screen changing, and kept it while minimized. The render gate keyed on the capture frame
  count, and our own window, although excluded from capture, still makes DWM report its rect
  dirty and deliver a frame on every Present: render -> Present -> frame -> render, ~36 fps over
  a static desktop (the dirty rect was exactly our client rect). And `AppWindow.Changed` does not
  reliably report a minimize, so a minimized window rendered every frame too. Now
  `LiveCaptureSource` classifies each frame by its `DirtyRegions` (`ReportOnly`) against the
  window's rect: far away = ignored, near/overlapping (96 px margin) = render, wholly inside =
  "maybe", which `CaptureChangeDetector` settles by comparing the window's crop against a
  snapshot taken at the last backdrop render (ChangeDetect.hlsl discards identical texels inside
  an occlusion query, read back without stalling). `RenderTick` polls visibility itself and
  capture copies pause while hidden. The D3D device is now multithread-protected (the capture
  callback and the render tick shared the immediate context unguarded). Measured 40% -> 0.6%
  idle, ~1.5% with a window streaming behind; the user confirmed the glass still follows the
  desktop and is current after restore. `Jarvis.GlassLab`'s capture copy is unchanged.

- [x] **Spaces as tabs, spring transitions, a startup that materialises (2026-09-24)** — The
  brief: fluid switching between Freeform and Workspace, an entrance that covers the backend's
  boot, Apple-style springs; only transforms, opacity and glass layers from `GlassLayers`, no
  spinners or bezier ease-ins, 60 fps with no GPU spikes. Seen working on device by the user.
  - *Glass that moves, fades and materialises.* The glass is drawn under all XAML from shapes the
    controls publish, so animating an element's XAML used to leave its glass behind.
    `GlassMotion` (Jarvis.Glass) adds attached `Opacity` and `Material` values that `GlassScene`
    folds into every shape (a fade in `Params3.w` that the shaders scale coverage, rim and
    shadow by; material scales frost, tint and shadow: 0 = a clear lens, 1 = full glass) and
    into text alpha. Moving an element republishes only the controls inside it (ancestor sets
    captured at Loaded, so the always-on publish path pays nothing while nothing moves), and the
    host runs animation ticks before it renders, so glass and XAML move in the same frame.
    `GlassTransition`: translate, scale, opacity and material on springs stated as (response,
    damping ratio), 1/240 s substeps like the controls.
  - *Tabs* are the two spaces. A switch slides only the item panels (bubbles, session rows)
    36 DIPs toward the space being left, swaps content while hidden, slides the new ones in; the
    panels stay put and clip them, so only layer-2 rows re-render. Sheets rise 28 DIPs while the
    window's text dims on a spring. The lists' default `ItemContainerTransitions` are gone (they
    slid bubble XAML on the compositor while its glass stayed still).
  - *Startup*: the first version (a frosted card that lifted away) was "kinda normal", so it is
    now materialise + staged assemble: the card arrives as clear glass and condenses; a line
    fills on real steps (backend, workspaces, sessions); then the card swells and evaporates
    while sidebar, header, chat and composer rise in as clear glass 60 ms apart and frost a beat
    later. Whole-machine 3D GPU peaked at 12.8% in the hand-off (baseline ~7%).
  - *Startup CPU*: the user saw ~80% at launch -- a ~3 s Kokoro TTS warm-up (ONNX Runtime on all
    28 threads) landing on the window assembly. It now starts 8 s after the backend is ready
    (`KOKORO_WARMUP_DELAY_S`). Capping its threads was measured and rejected: the load took as
    long and replies synthesised 5-50% slower (RTF 0.55 -> 0.57-0.83).
  - *Startup time*: window open 15.4 s after launch -> 5.45 s. On Windows a connect to a closed
    localhost port takes ~2 s to be refused; `/health` probed llama-server's port on every call
    (2.2 s whenever no model was loaded) and `BackendHost` probed `/health` before launching
    uvicorn and then saw it ready only in 2 s steps. Now `/health` tries a 250 ms socket connect
    first, `BackendHost` launches uvicorn before building the windows and watches the TCP
    listener table, and the window polls the governor the moment the backend answers. `app.rag`
    resolves its names lazily, so `qdrant_client` (1.9 s) no longer loads at startup. uvicorn is
    restarted whenever it dies before answering, 1.5 s apart growing to 10 s, and past the
    window's 20 s wait it keeps going in the background (the machine intermittently refuses
    new sockets with WSAEACCES -- three times on 2026-09-24, once for more than 16 s). Tested
    by making `main.py` exit while a marker file existed: seven failed starts, the window opened
    offline at 25 s, the backend came up on the next start once the marker was gone.
  - *Shader cache*: each `GlassHost` compiled its HLSL from source at launch (0.67 s for the
    main window, 0.88 s again for the HUD's -- ~1.55 s of the ~4 s before the window showed).
    `ShaderPipeline` now keeps bytecode keyed by a hash of source + entry + profile, in memory
    and in `%LOCALAPPDATA%\Jarvis\ShaderCache` (virtualised into the package's own folder, so it
    is only visible to the app). Window shown 4.0 s -> 2.5 s after launch; the first launch after
    a shader edit compiles once. The reveal stays ~5.5 s: it waits on the backend.
  - *Backend's own start*: `/health` took ~280 ms even after the socket fix (a 250 ms connect
    timeout on the closed model port, plus loading all ~676 sessions and each one's first
    message just to count them) -- it is on the startup path twice and polled every 2 s. Now
    the model port is looked up in the OS's listener table (psutil, ~1 ms) and sessions are
    counted in SQL (`MemoryStore.count_sessions`): ~5 ms. Alembic (~0.9 s of imports with the
    SQL dialects it loads) is only imported when the SQLite database's stamped revision isn't
    the single head of `alembic/versions` (`_database_at_head`, read with sqlite3 and a regex;
    anything unexpected falls back to the full upgrade). The built-in MCP server connects in
    the background instead of before the backend answers (~0.26 s). Opens ~5.5 s -> ~4.5 s.
  - *Snapshot mode* (`scripts\snapshot-window.ps1`): scripted screenshots with the glass in them
    without turning capture exclusion off (a capturable window's glass captures itself and
    renders every frame). The app freezes the glass and springs, lifts exclusion on visible
    windows only -- and on the main window only while it is foreground -- and restores it.
  - Also: long workspace names trim to an ellipsis in the button and dropdown (`GlassText.MaxWidth`);
    the header sheds the toggles' captions (tooltips name them then), then the HUD button and
    title, by measuring its contents against its own width -- at the default 1280x800 it needed
    753 px of 637 and the Panel button was cut off.

- [x] **Governor: a paged-out model comes back (2026-09-24)** — When another process claims
  VRAM, WDDM demotes part of our model to shared memory (`model_resident=False`) and it stays
  there after the pressure passes: every token then crawls. The governor now counts polls with
  the model paged out; after 3, if nothing is running (no activity, llama-server not decoding,
  no throttle, not paused, 60 s since the last try) and the card's free VRAM covers the missing
  part plus the launch reserve, it restarts llama-server with the same model under a
  MODEL_LOADING activity (`on_paged_model_reload` -> `main.reload_paged_model`). The missing part
  is the model minus what's on the card, estimated against the desktop's pre-pressure share
  (the live share can't be measured while paged); with no baseline, room for the whole model is
  required. The launch ladder still sizes the relaunch and announces any downgrade. Tested with
  synthetic metrics only. Also: `test_governor.py` now runs on a stubbed idle machine
  (psutil/NVML patched) except the live-telemetry test -- two tests asserting IDLE had failed
  once while Jarvis was decoding on the card.

- [x] **Workspace awareness (2026-09-25, confirmed on device)** — Fixes for what the model knows
  about a project's files across turns (diagnosed 2026-09-24 on the Prompt Enhancer project,
  where it searched `*enhancer*`, found nothing, and wrote an unrequested TASKS.md).
  (a) Removed the "markdown code block + a filename in the text -> write_file(overwrite=True)"
  fallback from `extract_tool_calls_from_text`: in-workspace writes are LOW_RISK, so it wrote
  files unconfirmed. (b) Every WORKSPACE turn with a project carries the file list
  (`workspace_file_listing`, via `_space_context`, on the user turn -- it changes as files are
  written, so never in the cached prefix; max 50, skips `indexes/`/`memory/`). (c) Tool results
  are stored as `role=tool` rows capped at 2,000 chars, each carrying its own call, and
  `ContextManager` replays each as an assistant-call/tool-result pair that a budget cut can't
  split; rows without a call are skipped (a bare tool message breaks the template); the client
  hides them on reload. Found on the way: `get_messages(limit=)` returned the *oldest* rows, so
  past 20 messages every chat saw its opening turns forever -- now the newest, and tool rows
  don't count toward the 20. (d) One embedded Qdrant client per index folder for the process
  (`_SHARED_CLIENTS`, calls serialised under an RLock): the indexer's and retriever's separate
  clients locked each other out ("already accessed by another instance"), so semantic
  retrieval was always 0. Open: no project memories are ever written for a workspace.

- [x] **Header toggles at iOS proportions, smaller; Settings glass after a resize (2026-09-25,
  confirmed on device)** — `GlassToggle.SwitchScale` scales the whole measured switch (track,
  puck, travel, bezels, shadows) uniformly; the header's three use 0.75 (54x24 DIP, was 71x32,
  as tall as the buttons beside them), Settings keeps 1. The "broken Settings" report turned
  out to be the renderer: `EnsureLayerTargets` resized only the layers in use at the moment of a
  resize, so layers above them (the sheet on 4, its toggle on 5-6) kept textures at the old
  window size for good -- open Settings, close it, maximize, reopen, and the sheet drew into
  stale, too-small targets (cut off, frozen frost, stray toggle tracks). A resize now releases
  the targets of layers not in use; they are rebuilt at the current size when they return.
  Found with a new diagnostic: snapshots write `snapshot.shapes.txt` (`GlassScene.Describe`),
  which showed every shape published correctly and so put the fault in the renderer.

- [x] **Long-term memory the model keeps itself (2026-09-25, confirmed on device 2026-09-26)** --
  nothing had ever written a memory (live DB: 0 rows) and project memories were never read into
  a turn. Now `remember`/`forget` (`agent/tools/memory.py`, LOW_RISK) are offered every turn and
  rule 20 says to save unprompted what later chats need; about_user/preference/workflow are
  global, project/decision/task belong to the workspace (a general fact outside one), all listed
  back per turn with short ids (`build_project_memory_context` + the profile block). The 9B with
  thinking off mostly *said* "noted" and saved nothing (3/8; 0/3 for "keep every prompt under
  200 words"), so a message matching `memory_cue` (lasting-sounding, not a question) gets a
  post-reply capture (`agent/memory_capture.py`): one side request, `remember` vs
  `nothing_to_remember`, tool_choice=required, shown only the new message. Live probe, 8
  messages x3: all 5 facts saved, repeats caught by `_same_fact`, chit-chat/questions saved
  nothing. On device: a fact settled in one chat was recalled in a new chat in the same
  workspace. Known gap: synonym near-duplicates ("answers" vs "responses") both get saved.

- [x] **Model download from HuggingFace + fit labels (PLAN §4.8b, 2026-10-02).** Download GGUFs from inside the
  app; suggest models from the detected RAM / VRAM / CPU.
  - **The user's choices (2026-10-02):** a curated list we maintain (models known to work here)
    plus a HuggingFace search box for any GGUF repo. How "fits" is judged is being discussed
    (leaning towards the governor's live free VRAM + learned launch costs).
  - **Fit check (agreed 2026-10-02):** budget = 8 GB minus the non-Jarvis VRAM (the governor's
    external baseline, taken as a rolling high-water mark so labels don't flicker); cost = learned
    `launch_costs` when we have them, else an estimate from file + projector + KV (layer/head
    counts read from the GGUF header via a ranged HF request) + CUDA overhead. Labels per slot:
    **Fits** (>= 500 MB headroom), **Tight**, **Spills**. Spills is only labelled, never blocked.
  - **Spec (approved by the user 2026-10-02):**
    - *Backend* (`app/agent/model_hub.py` + routes on the existing `/api/models` router):
      `GET hub/curated` (our list, `data/curated_models.json`: current main + Q8_0 projector, fast,
      a few alternates); `GET hub/search?q=` (HF `api/models?search=&filter=gguf&sort=downloads`);
      `GET hub/files?repo=` (the repo's `.gguf` files with sizes and a fit label per slot;
      projectors listed apart); `POST download {repo, file, projector?}`; `GET downloads`
      (progress); `DELETE downloads/{id}` (cancel). `GET /api/models` gains the fit label too.
    - *Download:* streamed with httpx to `models/<repo-name>/<file>.part`, resumed with a Range
      request after a failure or restart, checked against the SHA-256 HF publishes, then renamed --
      so a half-written file never shows up in the catalogue. Refused up front if the disk lacks
      the space. Split GGUFs (`-00001-of-0000N`) downloaded as a set; one at a time.
    - *Fit estimate:* first ~4 MB of the file by Range request -> parse the GGUF header (layers,
      KV heads, head size, context length, `full_attention_interval` for hybrids) -> KV at the
      slot's context, q8_0. Learned `launch_costs` win once the model has run.
    - *Client:* a "Get models" pane in the Settings models sheet (inline, not a popup): curated
      list, search box, a repo's files with Fits/Tight/Spills per slot, download button, progress
      bar, cancel. The client polls `downloads` once a second while the pane is open.
    - *Tests:* GGUF header parsing on a synthetic file, the fit maths, resume/hash/rename with a
      fake HTTP server; nothing in tests touches the network.
  - **Built 2026-10-02 -- 724 tests pass, WinUI builds; unverified on device (the Settings pane
    has not been seen on screen).** `app/agent/model_hub.py` (header reader, fit, HF client,
    `DownloadManager`), routes in `routers/models.py`, `ResourceGovernor.fit_budget_mb` (10-minute
    high-water of external VRAM), the curated list in `backend/app/agent/curated_models.json`
    (tracked; repo-root `data/` is gitignored), `rule_of_thumb_cost_mb` shared with the launch
    ladder, split GGUFs listed once in the catalogue. Client: `ModelHubViewModel` (owned by
    `ModelsViewModel`, so a download keeps polling after Settings closes and a finished one
    refreshes the picker) and a "Get models" section in `SettingsPane`; the local Models rows now
    show the fit line too.
    - Checked live: header KV rates match the card (9B 17.0, MiniCPM 22.31 MiB/1k); `GET /api/models`
      and `hub/curated` against the real GPU (budget 6.9 GB with the app closed) and HF; a real
      download of `angt/test-split-model-stories260K` (2-part split) -> hashed, renamed, listed
      once with a fit label (then deleted).
    - Notes: a repo's first `hub/files` reads one header over the network (~5 s); the curated
      9B's "with vision" fit is an estimate (our measured launch used our Q8_0 projector, the repo
      ships F16); files in repo subfolders are saved flat in `models/<repo name>/`.
    - **On device 2026-10-02 (the user): "the downloads work great."**

- [x] **Developer glass sliders (PLAN §4.8d, 2026-10-02)** -- GlassLab's material sliders in the app's
  Settings for live tuning.
  - **The user's choices (2026-10-02):** controls + panels; values saved across restarts with
    Reset and a "Copy values" export (C# lines to bake in); a hidden Developer section at the
    bottom of Settings; glass sliders (GlassSlider) for the rows.
  - **Built 2026-10-02; on device the user: "sliders work".** `Jarvis.Glass/Liquid/GlassTuning.cs`:
    ~60 knobs in six groups (Lens, Toggle, Slider, Button incl. segmented pill, Field, Panels),
    defaults read from the `Material` statics on first use. Panels = `GlassSlab.Tuning`
    multipliers (frost, tint, refraction, bezel, specular, shadow) + second light, applied in
    `GlassSlab.Publish`; `GlassSlab.RepublishAll` added. Settings > Developer toggle shows a
    `GlassSegmented` group picker; only the selected group's sliders exist (rebuilt on change), so
    ~10 glass sliders are live at most. `Services/GlassTuningStore` keeps the changed values as
    JSON in LocalSettings (`GlassTuning`), applied in `App.OnLaunched` before any window.
    Every app glass shape comes from a GlassSlab or one of the five controls, so the groups
    cover the whole app. GlassLab is untouched (it has its own table).

- [x] **Settings window (PLAN §4.8b2, 2026-10-02).**
  later).** Settings becomes a separate window instead of the floating sheet, and the models
  UI (picker, fit labels, Get models, downloads) moves somewhere of its own. Not designed yet --
  ask the user where models should live before building. `ModelHubViewModel` is owned by
  `ModelsViewModel`, not the sheet, so it can move without changing the download plumbing.
  - **The user's choices (2026-10-02):** sidebar + pages (iPadOS/macOS System Settings style);
    model management is a **Models page in the Settings window**; full liquid glass (its own
    GlassHost, GPU cost only while open); a separate movable, resizable window, one instance,
    remembers size/position. Design card next (artifact), then build after sign-off.
  - **Built 2026-10-02 -- WinUI builds; unverified on device.** `SettingsWindow` (own GlassHost,
    capture-excluded, one instance owned by MainWindow, size/position in LocalSettings, Ctrl+, and
    the status pill's Models link open it on a page) hosting the rewritten `Views/SettingsPane`
    (sidebar slab + thick page slab, seven pages). New: `Views/TrafficLights` (reusable dots;
    MainWindow keeps its own copy), Models "Free for a model" card (`vram_total_mb` added to
    GET /api/models from `ResourceGovernor.card_total_mb`), Voice page with speech-sensitivity and
    pause sliders (`Services/VoiceSettings`, replacing VoiceViewModel's constants 3.0x / 850 ms,
    saved in LocalSettings) and Play sample, Developer preview strip (the selected group's live
    controls; it sits on the page glass, not a window onto the desktop as drawn), About page.
    Persona rows show the id ("Operator") since all are named Jarvis; summaries carry no voice, so
    the list has no voice column. Snapshot script takes `-Window settings`. Traffic lights sit at
    the page's top right like the main window's (the design drew them top left).
  - **Design APPROVED by the user 2026-10-02 ("exactly what we need"):** https://claude.ai/artifact/1zhPEqKDBMeTASKTStr78S
    -- seven pages (General, Models, Persona, Voice, Routines, Developer, About), sidebar regular
    glass + page thick glass, grouped cards. Developer has a live **preview strip** (the user asked
    for an example of what each slider changes): it shows the selected group's controls and is a
    window onto the desktop (no page glass under it) so they refract the real backdrop. Proposed,
    not existing yet: Voice > mic sensitivity / pause sliders (today's fixed 0.045 RMS / 850 ms),
    Ctrl+, to open Settings, personas listed by id (all three are named "Jarvis" today).

  - **On device 2026-10-02 (the user): pages 2-4 of the checklist "worked perfectly"; closing the
    window first crashed the app (native 0xc000027b: GlassHost's panel events firing into freed D3D
    objects -- the first glass window ever closed rather than hidden). Fixed with disposed guards,
    unhooked events and a detached swapchain in GlassHost.Dispose, a closed flag in TrafficLights,
    SettingsPane.Detach on Closed; re-tested on device: no crash.**

- [x] **Workspace location = the picked folder; folder picker fixed (PLAN §4.10, 2026-10-02).**
  **Bug:** in the New workspace sheet, "Add folder..." opens no Explorer window. Nothing is
  logged (AppX jarvis-app-crash.log has no picker entry): the WinRT `FolderPicker`
  (`NewWorkspacePane.AddFolder_Click`) fails silently -- the known WinUI 3 failure (e.g. an
  elevated process). Fix: replace it with the Win32 `IFileOpenDialog` + `FOS_PICKFOLDERS`
  (hand-written COM interop; the app has no CsWin32), owned by the main window hwnd, with a
  try/catch that shows the error in the sheet.

  **Redesign (the user's choice): a workspace's location IS the real project folder.** You pick
  a folder with the picker; Jarvis reads, indexes and writes files there. Its own bookkeeping
  (qdrant index, artifact history, memory) stays in `backend/workspace/projects/{id}/`. No folder
  picked = a new folder under Jarvis's workspaces, as today.
  What the code does now (read 2026-10-02, nothing changed yet):
  - Client always sends `workspace_path: null` (`NewWorkspacePane.Create_Click`), so every
    workspace lands in `backend/workspace/projects/{id}/`; picked folders go to
    `local_folders` and are only indexed for RAG -- why "Jarvis doesn't use that location".
  - Backend already honours `Project.workspace_path`: `orchestrator._resolve_workspace_context`
    gives it to the tools, `rag/indexer.py` scans it (+ files/, knowledge/, local_folders),
    vector store keeps indexes under projects/{id}/indexes (good).
  - Inconsistencies to fix: `artifacts.py:129` writes into `<workspace_path>/files` (would
    create a stray files/ folder in the user's project); `update_project` silently sets
    workspace_path to local_folders[0] when no workspace_path is given (create does not).
  - UI: sheet gets a "Location" row (picked folder, or "New folder in Jarvis's workspaces")
    separate from "Extra folders to index (read-only)"; editing an existing workspace's location
    later is open (ask the user).
  - **Built 2026-10-02 -- 733+ backend tests pass, WinUI builds; unverified on device.**
    `app/workspaces.py` (internal vs external workspace, attachments dir, folder validation);
    create/update validate the location (absolute, existing folder; 400 otherwise); update no
    longer moves the workspace to local_folders[0]; **delete removes only Jarvis's own
    projects/{id} dir, never the user's folder** (it used to rmtree workspace_path); uploads to an
    external workspace go to `<folder>/.jarvis/attachments/` (inside the boundary, indexed,
    read_file/patch_file fall back there); the indexer scans the folder + that dir. Client:
    `Services/FolderDialog` (IFileOpenDialog, FOS_PICKFOLDERS) replaces FolderPicker for both the
    Location and the extra folders; errors show in the sheet. Tests: `test_workspace_location.py`.
    Still open: changing an existing workspace's location from the UI.

  - **On device 2026-10-02 (the user): the picker opens, the workspace works in the picked folder.**

- [x] **Remote control: Jarvis on the phone and iPad (PLAN §4.19, raised 2026-10-18, done 2026-10-21)** --
  a web app (PWA) the backend serves over the user's own Tailscale network: the Freeform thread with tool steps,
  Allow/Deny approvals under a stricter remote gate and pairing (phase 1), live relay between devices, web-push
  notifications while away from the PC (phase 2), voice from the phone's mic with spoken replies (phase 3), and
  loading the model ahead of a message. Commits 7bdba01 (phase 1), 8eaa187 (phase 2), bc47c4c (phase 3 + Load
  model); desktop fixes found along the way in efaeab5. All device-verified by the user on Android and iPad.
  - **Background and options.** Asked in the 10-18 session ("like how we are doing for claude"); the user said "add that remote control to plan",
    but the entry never landed (the API connection was failing at the time) -- recovered 2026-10-20 from that
    session's transcript. **Why it's easy-ish:** all of Jarvis sits behind one HTTP API (`/chat/stream` on :8000); the
    WinUI app is just one client. Remote control = a second client, on the phone, reaching that API safely.
    **Options (the 10-18 recommendation was 1):**
    1. **Tailscale + a small phone web page.** Tailscale is a free private network between the user's own devices:
       phone and laptop see each other anywhere, end-to-end encrypted, nothing exposed to the internet, no server in
       the middle reading messages (fits local-first). Jarvis serves a simple chat page the phone opens in the browser
       (and pins to the home screen like an app); replies stream as on the desktop; approval cards are Yes/No buttons.
       Effort: a moderate milestone, mostly the page plus sign-in protection.
    2. A Telegram/Discord bot: quickest, phone notifications (reminders) for free, but every message passes through
       their servers -- breaks the privacy idea.
    3. Our own relay server like Claude's Remote Control: means renting and running a server; option 1 gets the
       same result without one.
    **Whichever way:** a login token (Jarvis can type, run commands and open apps); the approval rules stay as they
    are, possibly asking more often on remote turns; the laptop must be awake (plugged in with sleep off, later
    wake-on-LAN); voice from the phone later, on top of option 1. It should land in the one Freeform thread (4.18:
    voice, HUD and briefing already do). Not started; to discuss when it comes up in the queue.
  - **Decided with the user, 2026-10-20:** Tailscale; **Android phone and iPad** both; remote turns ask more (anything
    risky needs an Allow tap from the phone even where the desktop wouldn't ask); first version's scope left to Claude.
    **Shape:** a web app (PWA) served by the backend itself (static files under `/m/`), reached through `tailscale serve`
    (https on the tailnet name, proxying to 127.0.0.1:8000 -- the backend keeps listening on localhost only). https
    matters: installable to the home screen, mic and web push need a secure context (iPad: push only once installed,
    iPadOS 16.4+). Remote = a request that came through serve (its `Tailscale-User-Login` header), decided by the
    server, never by a client flag; plus a pairing token (a QR shown in desktop Settings). One layout that is a phone
    column on Android and uses the iPad's width (sidebar of episodes, like the desktop) -- CSS glass from the design
    system's tokens (the D3D renderer is desktop-only), so the design system gets a "Mobile" spec first.
  - **Phases:** (1) chat in the Freeform thread: streaming, tool steps, approval cards as Allow/Deny, the stricter
    remote gate, pairing; plus the status strip (model, VRAM) and Game mode / Governor -- cheap, the endpoints exist.
    (2) Notifications: ambient remarks and routine reminders as web push (VAPID; service worker). (3) Voice from the
    phone's mic into the existing `/api/voice/listen` path. Later: wake-on-LAN for a sleeping laptop.
  - **User's part before phase 1 can be tried:** install Tailscale on the laptop, the Android phone and the iPad, signed
    in to one account; enable HTTPS certificates for the tailnet (admin console, DNS page).
  - **Phase 1 BUILT 2026-10-21 (backend + phone app + Settings page; 1205 pass, WinUI builds; NOT seen on a phone).**
    State on 10-21: Tailscale is on the laptop (`D:\Tailscale`, host `msi.taild6d645.ts.net`) and the Android phone; not
    yet on the iPad. `tailscale serve --bg http://127.0.0.1:8005` set up 10-21 (`https://msi.taild6d645.ts.net/` ->
    :8005, tailnet only; undo with `tailscale serve --https=443 off`).
    - **Remote is a port, not a header** (changed from the plan): the backend also listens on `127.0.0.1:8005`
      (`REMOTE_PORT`, a second uvicorn server started in the lifespan, `lifespan="off"`), and `tailscale serve --bg
      http://127.0.0.1:8005` is the only thing that forwards there. Anything arriving on 8005 is remote, whatever its
      headers -- safer than trusting `Tailscale-User-Login` (absent for tagged nodes, and a local process could send it).
      `app/remote.py`: `RemoteGateMiddleware` (pure ASGI) marks those requests, 404s every route not in `REMOTE_ROUTES`
      (thread messages/episodes, `/chat/stream`, confirmations + deny, governor status/auto/resume, Game mode, health,
      `/api/remote/{me,status}`) and 401s anything without a paired device's `Authorization: Bearer`; `/m/*` and
      `POST /api/remote/pair` are open. :8000 (the desktop) is untouched.
    - **Pairing:** Settings -> Remote shows a 6-character code (10 min, one live at a time, dropped after 10 wrong
      guesses) with a QR of `https://<host>/m/#pair=CODE` (segno, added to requirements). The phone trades it for a
      token; only its SHA-256 is kept in `data/remote.json`. Paired devices listed with Remove (signs out at once).
      iPadOS keeps a Home Screen app's storage apart from Safari's, so on iPad: add to Home Screen first, type the code there.
    - **Remote turns:** forced into the Freeform thread (session, FREEFORM, no project/attachments/model override);
      `remote_turn` contextvar set for the turn; `permissions.REMOTE_ASKS` -- type_text, press_keys, scroll, focus_app,
      launch_app, set_clipboard, write_file, patch_file -- ask on remote turns even where the desktop wouldn't, and every
      card reason from a remote turn starts "From your phone:". Reads, volume/media, notes/tasks/calendar adds run.
    - **Phone app** (`backend/app/static/m/`, plain HTML/CSS/JS, no build step): pairing screen, the thread with day
      dividers, topic markers and scroll-back, live streaming via fetch-SSE, tool step rows, approval cards (Allow resends
      the prompt with the ids, like the desktop; Deny calls `/deny`; 90 s countdown), New topic, sidebar of episodes,
      status pill + sheet (model, VRAM/GPU meters, Governor and Game mode switches) from the slim `/api/remote/status`,
      "Can't reach your PC" banner, manifest + service worker (shell only, API never cached), icons from the app tile.
      Phone = one column; >= 1024 px (iPad landscape) = docked sidebar, 720 px column, popover status.
    - **Verified:** pytest (`test_remote.py`, 19); a throwaway backend on 8010/8015 with scratch data paths: 401/404 on
      the remote port, pairing via the QR link, the real thread rendered, sheet/sidebar/approval card/iPad layout in the
      browser pane at 375x812 and 1180x820. **Not verified:** a real turn from the phone (no model was loaded in the
      check), the approval round trip, Tailscale serve end to end, install to home screen on Android/iPad.
    - Design system: Mobile spec + Touch type styles (v21), Remote icon `E8EA`.
    - **First device test (user, 10-21): "works smoothly"**, three issues, all fixed (built, NOT re-tested on device):
      Settings crashed on open (QR frame `CornerRadius` given the `RadiusRow` double; now `RowCornerRadius`); the phone
      pill's VRAM never moved (it showed the model's own share, fixed at load; now the card's used VRAM like the desktop
      pill); neither client showed the other's turns until a refresh / Freeform<->Workspace switch. Now `GET
      /api/thread/head` (newest message id) + `/api/thread/messages?after_id=`: the phone checks it with each 5 s status
      poll and appends what's new; the desktop checks it on its 4 s telemetry tick (`ThreadChangedElsewhereAsync`, then the window reloads on the UI thread -- the first build reloaded from a pool thread and crashed the app, 0x8001010E) and reloads
      the thread, as it does after a HUD turn. Neither does so while its own turn streams or an approval waits there;
      after its own turn each only adopts the new head. Known limit: a desktop reload jumps to the end if you were
      scrolled back reading.
    - **Second device test (10-21):** the desktop's first head check reloaded from a pool thread and crashed the app
      (fixed: the window reloads on the UI thread). The phone showed no tool steps for history (fixed: stored turns
      are "tool" rows, each with its own call, *before* the answer -- `buildRows` now reads them as
      `ChatViewModel.MapHistory` does; checked on the live thread); bare URLs weren't links (fixed: auto-linked); the
      phone ignored `reasoning` events, so a thinking turn looked frozen then appeared at once (now "Thinking…").
      The user's "tools vanish on live update" was the pre-fix code still loaded; the catch-up path checked on the
      live thread shows both research steps.
    - **Live on every device (user chose "stream live", 10-21; built, NOT seen on device).** `app/thread_live.py`:
      `/chat/stream` publishes each thread turn (not side chats or ephemeral) -- `turn_start` {message, resumed,
      new_topic, remote}, every event as its own client gets it, `turn_end` (also when the sender stops it) -- each
      frame with `_turn` and `_origin` (the sender's `X-Jarvis-Client`). `GET /api/thread/live` relays to every open
      client (keepalive 15 s; a subscriber 2000 frames behind is dropped and reconnects). Phone: `turnView` draws both
      its own and relayed turns, `connectLive` reconnects every 3 s / on wake. Desktop:
      `ChatStreamClient.ConnectThreadLiveAsync` (reuses `Dispatch`, sends `ClientId`), `ChatViewModel.StartThreadLive`
      draws relayed turns via `Post`. A relayed approval is shown as words ("Waiting for an answer on the device that
      asked"), never buttons, so one action can't be approved twice. Head checks and catch-up stand down during a
      relayed turn and adopt the head after its `turn_end`; they remain for HUD turns (`/chat`, not relayed).
      Verified: `test_thread_live.py` (4), 1210 pass, WinUI builds, phone rendering of synthetic relay frames in the
      browser pane. **Device-verified by the user 10-21 ("it works good"): phone<->desktop turns stream live both ways.**
    - **Next (user):** run `tailscale serve --bg http://127.0.0.1:8005` once; Start Jarvis.bat; Settings -> Remote;
      scan with the phone; try a chat, an approval (e.g. "open Spotify"), Game mode from the sheet.
  - **Android gotcha (10-21):** the CMF phone couldn't open `https://msi.taild6d645.ts.net/m/` while the tailnet itself
    was fine (`tailscale ping` 6 ms direct). Cause: Android **Private DNS** set to a hostname overrides Tailscale's
    MagicDNS, so `.ts.net` names don't resolve; set it to Off or Automatic. (Chrome's "Use secure DNS" with a fixed
    provider does the same.)
  - **Phase 2 BUILT 2026-10-21 (notifications; 1227 pass, WinUI builds; NOT seen on a phone).** `app/remote_push.py`:
    `RemotePusher` is an `AwarenessMonitor.add_listener` listener (new: called on every publish but NOT counted by
    `has_subscribers`, which the day briefing reads as "the app is open"). Pushes `routine:` / `calendar:` /
    `briefing:` / `confirmation_timeout` and anything warning+ (not resolved, not `*_action`), only while the PC has had
    no keyboard/mouse input for 120 s or is locked (`GetLastInputInfo`, `OpenInputDesktop`). VAPID key made on first
    use in `data/remote_vapid.pem` (gitignored); RFC 8292 `vapid t=,k=` via py_vapid's `Vapid` (Vapid01's older draft
    headers would be refused by Apple), aes128gcm payload (pywebpush 2.0.0; upgraded cryptography to 50.0.2, pip check
    clean, no Google SDK in use). Subscriptions on the device record (`set_push`, `push_targets`; `public()` shows only
    `notifications: bool`); 404/410 drops them. Phone: Notifications switch in the status sheet (permission from the
    tap, subscribe, POST `/api/remote/push`; "Send a test" -> `/api/remote/push/test`); sw.js `push` /
    `notificationclick`, shell cache v2. Desktop Settings device rows say "· Notifications on". Design system v23.
    Verified: `test_remote_push.py` (18), a dry-run push built with real keys (headers checked).
    **On device 10-21:** the iPad's first test was refused by Apple, 403 `{"reason":"BadJwtToken"}` -- the JWT `sub`
    "mailto:jarvis@jarvis.invalid" (Apple refuses contacts it deems fake). Now `vapid_sub()` = `https://<tailnet host>`
    (fallback `https://jarvis.localhost`); a push through `send()` with it got 201 and **arrived on the iPad** (user:
    "it came"). Refusals now log the service's body. **Android works too** (user, 10-21). **Away-from-PC
    reminder end to end works** (10-21: a one-off message routine fired with the PC left alone; user: "it reached").
    Phase 2 DONE, DEVICE-VERIFIED.
  - **Phase 3 BUILT 2026-10-21 (voice from the phone; NOT seen on a phone).** Decided with the user: tap, talk,
    auto-send; a voice question is answered aloud, typed ones stay silent. Backend (`routers/remote.py`, both in
    `REMOTE_ROUTES`): `POST /api/remote/transcribe` (multipart clip -> words only, the PC's Whisper off the event loop;
    no wake word, hands-free state or voice-mode routing -- `/api/voice/listen` stays desktop-only) and
    `POST /api/remote/say` (persona speech shaping + Kokoro MP3, leaves the desktop's voice state alone). Phone
    (`static/m/`): a mic button in the composer; MediaRecorder (WebM/Opus on Android, MP4/AAC on iPad) with a level meter
    that stops after 1.2 s quiet once speech was heard (6 s with none: cancelled, 60 s cap); the words go out through the
    same send path (same bubble, same stricter gate); a `done` voice turn is spoken (an approval's answer once allowed);
    the mic tap plays a silent clip so iOS lets the reply play later. Shell cache v3; design system Mobile v26.
    Verified: `test_remote_voice.py` (8) + test_remote (25 together); live on :8000, Kokoro -> MP3 -> Whisper round trip
    gave "Set the volume to 30 and open Spotify." (2.1 s warm for 3.5 s); :8005 gives 401 without a token and still 404s
    `/api/voice/listen`; composer idle/listening states seen in a phone-width browser.
    **On device 10-21:** the iPad's mic worked first time (an MP4 clip transcribed and answered). Android showed the mic
    but a tap did nothing: `/m/` was served with no Cache-Control, so Chrome kept the old app.js under the new index.html.
    Now `/m/` is `Cache-Control: no-cache` (`_RevalidatedStaticFiles` in main.py) and index.html loads `app.css?v=3` /
    `app.js?v=3`; after that **the Android mic works** (user). **Phase 3 DONE, DEVICE-VERIFIED** (user: "the phone
    voice works").
  - **Load the model without sending a message (user, 10-21; built, live-checked, DEVICE-VERIFIED: "Load model ... works").**
    `POST /models/warm` (main.py, also in `REMOTE_ROUTES`): starts the main model in the background and returns at once
    -- `ready` (something serves), `loading` (one load; repeats join it), or `held` with a reason (Game mode, voice mode,
    the governor not healthy -- checked without waiting). User chose "when you start typing" over loading at startup:
    the desktop composer's first keystroke and the mic (throttled to one call per 20 s, `MainWindow.ModelWarm.cs`), the
    phone's input and mic tap, plus a **Load model** button (desktop popover; phone sheet while nothing is loaded).
    Live: not loaded -> serving in 5 s with no message. The popover's three buttons abreast truncated every label (user);
    now Load model | Free VRAM, then Models… full width (snapshot-checked). `test_model_warm.py` (6); 1243 pass.
    Design system: StatusPopover + Mobile amended.
  - **Found along the way (desktop):** **Chat scroll fight (desktop, 10-21; built, NOT re-tested on device):** the user couldn't scroll to the bottom of
    a long thread ("it jitters to above again"). UI Automation on the running app: stuck at 84.9% with later messages
    below; a programmatic jump to 60% snapped back to the end. Two causes in `MainWindow.ChatScroll.cs`: (1) scrolled up,
    the view stayed bottom-anchored (`VerticalAnchorRatio=1`, from 4.17b), so each row the virtualizing ItemsRepeater laid
    out below at a height other than its estimate moved the view back up; (2) a jump or scrollbar drag left "follow the
    end" on until it finished, and the content growing meanwhile queued a scroll back down. Now `SetChatFollow` sets the
    anchor with the state (1 while following, 0 otherwise -- also keeps scroll-back insertions in place), and any scroll
    not started by us (`_chatOwnScroll` marks ours) lets go of the end as soon as it leaves it, even mid-drag.
    **NOT FIXED on device** (user after restart, 10-21: "still having the same issues"). Next: confirm the running build
    has the change (AppX layout time vs source), re-run the UIA probes (scratchpad `uia_chat.ps1` / `uia_wheel.ps1`:
    scroll %, view %, wheel notches) and log `VerticalAnchorRatio` / offset / extent per ViewChanged to find what moves
    the view; candidates left: the thread's scroll-back (`LoadOlderThreadAsync` near the top), the 4 s head check reload,
    or giving up virtualization (`VerticalCacheLength`) so the extent stops changing.
    **Traced and fixed 10-21 evening -- DEVICE-VERIFIED (user: "its fixed"); trace removed.** The
    running build did have the change; a temporary per-event trace (`jarvis-scroll.log` beside the exe, `TraceChatScroll`)
    showed two real causes: (1) the virtualizing ItemsRepeater's extent flipped ~3760 <-> ~4320 DIP several times a second
    near the bottom (unrealized rows' heights guessed from an average that changed as end rows were realized), throwing the
    view ~600 DIP up -- the "jitters to above"; (2) ViewChanged also fires for anchoring/re-measure shifts (71 DIP off the end
    with nobody scrolling), and treating those as the user flipped following and the anchor ratio, which moved it again.
    Now `MessageList` has `VerticalCacheLength="10000"` (every row laid out; a thread is a few pages of 80), and only real
    input -- wheel, keys, the scrollbar's `Scroll`, `DirectManipulation*` -- decides following; while following, any other
    shift is put back at the end. With it: extent steady, scrolls land exactly at the end.
    **"Ctrl + ," popup that never left (10-21; fixed, DEVICE-VERIFIED):** the Settings accelerator sits on
    `RootGrid`, and WinUI shows an accelerator as a hover tooltip on its element -- here the whole window, which the pointer
    never leaves. `RootGrid.KeyboardAcceleratorPlacementMode = Hidden`; the shortcut itself still works.

- [x] **UI scaling across window sizes (PLAN §4.20, raised and done 2026-10-20; band replaced 2026-10-21)** --
  the main window, Settings and the New workspace sheet checked across 960-2240 px at the user's 150% and fixed:
  the chat column placed in code, the inspector outranking the docked sidebar, floating panes clipping the chat,
  window sizes in DIPs, the sheet shrinking with the window, a frosted toolbar band (removed 2026-10-21 for a
  reading surface running to the top). Commits a34ee4f, 8451c68, 20a88e6, c38d9d7, c7b59e7; 928161d.
  - The user: "the ui is not scaled properly for different variety of sizes". Snapshot 2026-10-20 19:32 (window
    2560x1528 px at 150%, Freeform thread open): the reading column and composer are fixed at 720 DIP, so on a wide
    window the transcript is a narrow strip in the middle of a ~1430 DIP slab, while the sidebar (fixed ~250 DIP) and
    the capsules keep one size at every width. Nothing adapts to the window's size or its DPI beyond that.
    To do: go through the main window, HUD, Settings, tray popup and sheets at several sizes (small/snapped ~1000x700,
    laptop default, maximised, 4K) and DPI scales (100/125/150/175%); with **screenshots of each** via
    `scripts/snapshot-window.ps1`, list what breaks (clipping, overlap, wasted space, text too small/large); then set
    breakpoints/proportional rules in the design system (AppLayout spec: column width from the window, sidebar
    collapse width, composer width tied to the column, type scale steps) before changing code. Also ask the user what
    "not loaded properly" looked like in the 19:32 shot (glass, layout and the thread rendered as expected there).
  - **Fix found on the way (2026-10-20, built, NOT seen on device):** in the 19:32 shot the transcript column sat
    ~230 DIP right of the composer (an older shot, before 4.17b, had them aligned). Cause, most likely: the scroll
    anchoring added for the follow-the-end fix (`VerticalAnchorRatio="1"`) also anchors horizontally by default and
    shifted the content sideways. `HorizontalAnchorRatio="NaN"` on `MessageScroll`, plus a backstop in
    `MainWindow.ChatScroll.cs` that resets any horizontal offset and logs "chat scroller had a horizontal offset"
    (if that line shows in the app log, the cause is confirmed and the backstop is what's holding it).
  - **Not it** -- the 19:4x build had that fix, no offset was logged and the column was still ~116 DIP right. The
    column is exactly 720 DIP but centred in a slot ~232 DIP wider than the viewport: the ItemsRepeater (4.17b, for
    text copy) laid out inside the ScrollViewer, which the ListView never did. Now placed in code
    (`PlaceChatColumn`: width min(720, viewport), left margin = half the rest; MaxWidth/centring dropped), and the
    first layout of each run logs "chat column: scroller/viewport/extent/hoffset, list at x, composer at x" to
    jarvis-app.log -- read it after the next start to confirm the list and the composer now share their x.
  - **Seen fixed on device 2026-10-20 19:48** (user: "it looks correct now"; log: list and composer both at x 24, width
    515 at the startup size). Same restart: the "actively refused" error is gone too -- Freeform's first thread load
    ran before the backend listened (phase 4 regression); it now logs quietly and `OnBackendCameOnline` reloads it.
  - **Pass 1, 2026-10-20 ~21:00 (main window; display at 150%, so 960-2240 px = 640-1493 DIP; changing the scale is a
    system setting, left to the user).** `size_sweep.ps1` (scratch) resized the window to 960x640, 1280x800, 1600x960,
    1920x1080, 2240x1360, snapshotted each, and restored it. Fine at >= 1600: sidebar, chat, inspector side by side,
    the column centred over the composer. Broken: (1) 1280: sidebar docked + inspector *floating* over the chat, the
    transcript printing through its glass (XAML is always above the glass); (2) 960: sidebar compact (correct) but the
    same floating-inspector bleed; (3) every size: the awareness toast (VRAM high) sat over the reply's last lines.
    Fixes (built, NOT seen on device): an open inspector outranks the docked sidebar -- when both don't fit beside the
    chat but the inspector alone does, the sidebar goes compact and the inspector docks; anything still floating over
    the chat (compact sidebar opened, inspector at very narrow widths) clips the chat's content beneath it
    (`UpdateChatClip`, SurfaceContent.Clip); the transcript gets bottom padding the toast's height while one shows, so
    it ends above the toast. Still to sweep: Settings window, sheets (New workspace), the tray popup, the HUD; and
    other DPI scales (100/125/175%) by the user.
  - **Pass 2 (after restart, inspector open): fixed, seen in the app's own snapshots.** 1280: sidebar compact, inspector
    docked, chat ~440 DIP, nothing overlapping; 960: inspector floats (no room) and the chat is clipped cleanly at its
    edge; 1600+: unchanged (all docked). The toast padding wasn't exercised (no toast showed). Open question for the
    user: the toolbar band between the capsules is transparent, so the window behind shows through *unblurred* (Discord's
    "THALAPATHY_27's server" and its icons sat between the capsules at every width) -- keep, or give the band glass/frost?
  - **Toolbar band (user chose "give the band glass", 2026-10-20; snapshot-verified at 960-2240 px: frosted, layer 1,
    capsules on 2).** `ToolbarBand`: a Regular-glass
    strip, 40 px, radius 20, from the sidebar's edge to the window's, behind the capsules, no hit-testing; the capsules
    move one layer up (`GlassLayers.ToolbarCapsule = 2`) so they refract the band instead of sharing its layer.
    Design system AppLayout amended (band + width rules), v17.
    It showed during the startup card (user, 10-20): it wasn't in `StartupPanels`; now it materialises with the panels
    (user confirmed gone, 10-20).
  - **Band removed 2026-10-21 (user: "it looks odd... either remove it or enhance it"; built, snapshot-verified, user:
    "for now good" 10-21; docked inspector and narrow widths not looked at).** A pill over a slab of the same width, 8 DIP apart, read as three pieces of glass. Now
    `MessagesSlab` spans the caption row too (`Grid.RowSpan=2`, `Padding` top 40, so the transcript still starts below the
    capsules), the toolbar capsules float on its top edge (layer 2, `Canvas.ZIndex=1` so the slab never takes their
    clicks), and a docked inspector also runs to the top (margin 0, padding 40) so the caption buttons sit on its glass.
    A floating inspector still starts at 48. Design system AppLayout item 2 + preview amended, v25.
  - **Window sizes are DIPs (2026-10-20).** `AppWindow.Resize` / `PreferredMinimumWidth` take *physical* pixels, so at the
    user's 150% Settings' 760x520 minimum was 507x347 DIPs: the Theme segmented spilled out of its card, labels clipped
    ("Show or hide the H"). The main window's 420 minimum was 280 DIPs, under the chat's own 360 floor. `WindowSizing`
    (Jarvis.App) scales DIP sizes by the window's DPI and re-applies the minimum when the window lands on a monitor with
    another scale; first-open sizes are capped at 90% of the work area. Snapshot-verified: Settings opens 1500x1080, stops
    at 1140x780 and General fits there. Other Settings pages at the minimum, and the main window's minimum, not looked at.
    Design system AppLayout v18.
    Tray popup: already DPI-scaled (320 DIPs wide, content height); snapshot at 150% fine. HUD left as is (user: no use
    case for it right now; still sized 460x108 *pixels*).
  - **New workspace sheet** (snapshots 10-20): a fixed `Width="460"` (+ content `MinWidth="380"`) in a window that may
    now be 420 DIPs wide -- at the minimum it ran edge to edge, labels clipped on the left ("nstructions"), its close
    button under the traffic lights, Create cut off. Now `MaxWidth="460"`, stretched, `Margin="16,56,16,16"` (clear of
    the caption row). Snapshot-verified at 630, 960 and 1920 px. The alert text faintly visible through a sheet is the deliberate 8%
    backdrop fade, not a bug. Design system v19.

## Bark 3.0 Pro as the main speech-to-text engine (2026-10-22)
Replaces Whisper as the first choice; Whisper stays as the fallback. Asked for by the user from the model card (Open ASR
average 4.29 % vs Whisper large-v3 6.04 %, AMI 7.2 vs 13.6 %); **not compared on the user's own voice** (user chose to skip it).
- `tools/bark-pro` (1.25 GB, CC-BY-4.0). Runs in `tools/laya-venv` (torch 2.11 + transformers 5.18 `ParakeetForTDT`; `librosa`
  added to that venv with `uv pip`), so the backend venv stays torch-free. `scripts/bark_server.py` on port 8006 takes raw
  16 kHz float32 samples; the backend decodes webm/mp4/wav with PyAV (`faster_whisper.audio.decode_audio`). Recordings over 30 s are
  cut at the quietest point near the edge (47 s test clip: 5.8 s on CPU, all 8 sentences kept).
- `AudioTranscriber.transcribe_audio_bytes`: Bark first; any failure (not installed, start failed, HTTP error) logs a warning and
  Whisper answers. A failed start isn't retried for 60 s. `use_gpu(True)` (voice mode) restarts the sidecar on CUDA and reports
  its VRAM to the governor; `use_gpu(False)` / game mode stops it (next utterance cold-starts it on the CPU, ~30 s the first time
  in the end-to-end run, so that first utterance after voice mode is slow). If Bark can't start on the GPU, Whisper's GPU model loads as before.
- Measured (SAPI-spoken test clip, 6 s): CPU fp32 0.8 s, CUDA bf16 0.37 s / 1256 MiB reserved. Output has casing and punctuation.
- Verified by tests (1247 pass) and a real end-to-end run on the CPU. **Unverified on device:** the GPU path inside voice mode
  with the fast model + Laya loaded (VRAM headroom), the phone mic route, wake-word hit rate on real speech, and the first-utterance delay.

## Thinking inline, compaction, a context that fits, and the games-turn fixes (2026-10-24)
One day's work from PLAN 4.23, 4.23c-e and 4.25, committed as 2533af6. Seen working on device by the user: the
thinking line ("works good"), the games turn ("was fixed"), compaction ("work i guess"). The loop fix (4.23e) is not.

**Thinking shown like Claude's (4.23).** The user wanted the thinking in the reply, as Claude shows it, and the panel's
Reasoning and Activity tabs gone. Each stretch of thinking is a `ThinkingCard` in the assistant column, in order with
the tool steps (thinking, call, thinking, answer): "Checking the calendar for Friday…" while it streams (breathing),
"Thought for 6 s" after, opening to the text. The live words come from llama-server's **second slot**
(`agent/thinking_narrator.py`, the user's idea): every ~3 s the newest 1,200 chars of thinking go to slot 1
(`id_slot: 1`, `cache_prompt: false`, thinking off, 20 tokens) for 3-7 words -> SSE `thinking_status`. Every chat
request is pinned to slot 0 (`llamacpp_provider._main_slot`), so the conversation's cached prefix is never touched.
Each tool round's thinking is saved on its first tool row (`reasoning_content`, ignored by the prompt replay), so a
reopened chat shows the turn in order. The bubble no longer rebuilds its steps on every streamed token (an opened row
used to close). The inspector is Artifacts | Files | Context. Phone app the same (`thinkRow`); the HUD shows answers
only. Design system v30 (Thinking; ToolStepRow, AppLayout, Mobile). The speed cost of slot 1 was not measured (user:
"skip the measurement").
- **Two slots halved the context** (found on device the same morning: "Wuchang system requirements" failed with HTTP
  400). `--parallel 2` came up with `kv_unified = 'false'`, `n_ctx_slot = 16384`, and a 16,575-token thread was refused.
  `--kv-unified` whenever there are two slots; measured on a CPU test server: each slot then gets the whole
  `--ctx-size` (a 2,701-token prompt fit 4,096 with two slots). The embedding model still showed half (non-causal).

**The context budget counted too little (4.23d).** That 400 turn was budgeted at 6,531 tokens and sent as 16,575: the
budget left out the tool schemas the template renders into the head (Freeform ~5.5k tokens) and the results a turn
gathers after the budget is drawn. `build_context(tools_tokens=)` reserves the schemas; `memory/turn_fit.fit_messages`
runs before every request of a turn and, when it wouldn't fit, halves the biggest tool results (never below 1,200
chars, with a note), then drops the oldest whole exchanges (never the head or the last two). Net `fit-window`.

**Compaction the way Claude Code does it (4.25, `memory/compaction.py`).** The user asked for it after 4.23d. After a
turn whose largest request (`metrics.peak_tokens`: the server's cached + new + reply) reached 80% of the window, the
rows since the last compaction, minus the newest ~20% of the window, are summarized in the background by the main
model (thinking off) into six sections: what the user wants, facts and decisions, what was done, errors and fixes,
still open, where it left off. The model then reads that summary (as the history's preamble, byte-stable until the
next one) plus the kept exchanges. Freeform: written as the open episode's fold, so the thread's own context path is
unchanged; the keeper's 85%-of-16k fold-ahead is retired and the mid-turn bare fold stays as a safety net at 22k.
Workspace: a `compaction_events` row (strategy `summary`, summary + `upto_message_id`; no migration). Before, a long
Workspace chat silently lost its oldest messages. Both: a marker row (role system, name `compaction`) after the last
message, never replayed, drawn as a "Conversation compacted · 09:30" divider that opens to the summary (desktop
`ThreadMark.Compacted`, phone `compactRow`); the next turn's SSE `compacted` announces a background one. `/compact
[focus]` compacts at once, keeping only the last exchange (on device: 34 rows into a 1,542-char summary in 18.5 s).
Design system v31 (Thread, Mobile).

**"What games do I have?" (4.23c).** Four turns, a dozen calls and no list, on 2026-10-23. What was wrong and the fix:
- Freeform had no way to list a folder, and the not-found hint named `list_directory`, which it wasn't offered.
  `list_directory` was taken out of Freeform on 2026-10-18 (on Defiant, six file tools scored 18/30 against 24/30
  without). **Re-measured on Ornith** (same 10 Freeform tasks x 3 seeds, `eval_jarvis_tasks.py --add-tools`, results in
  `scripts/eval_results/2026-10-24-freeform-listdir/`): today's 30 tools 24/30, with `list_directory` 28/30. No cost
  found; the gap is mostly the two knowledge tasks that swing with any prompt change. The user put it back; it also
  lists the drives (`directory_path='drives'`). Freeform head budget 25,700 -> 26,300.
- Nothing knew where games live: `get_system_status(about='games')` reads Steam's `appmanifest_*.acf` in every library
  of `libraryfolders.vdf`, Epic's `.item` manifests (games only, not DLC or engine plugins) and GOG's registry key;
  `about='apps'` lists the Start menu (`agent/tools/installed.py`). One optional field on an existing tool, not a new
  tool. On this PC: Helldivers 2, Wuchang, Blender, Wallpaper Engine (Steam lists apps too) and GTA V (Epic).
- `fetch_url` turned `C:\...\steam.exe` into `https://C:\...`: it now refuses local paths and points at `read_file`.
- A tool call written as text reached the user twice: the parser now reads Qwen's `<tool_call><function=x>
  <parameter=y>` whole, and a final answer that is a call is asked again without tools and shown instead
  (`replace_content`; a plain "I got stuck" if it is a call again). That also stopped the half-promise ("let me look at
  the drives") that the next, unrelated request picked up.
- File names on `C:\` with lone surrogates broke the history write and then the next request: tool output is cleaned
  (`tool_pipeline.clean_text`).

**Thinking that loops (4.23e).** On device, "search for a document project u" thought for 87 s into the 8,192-token
reply cap with no answer, at 94 tok/s against ~27 (speculative drafting accepts nearly everything when the text
repeats), and the reasoning-only nudge sent the whole loop back with thinking still on, so it looped again.
`agent/thinking_loop.LoopWatch` stops a round whose newest 160 chars of thinking already occur twice earlier (checked
every 400 chars past 2,000); a round that looped or ran to the cap with no answer is asked once more with thinking off
and a short note, its looping text not sent back; llama-server gets `--reasoning-budget 4096` with a message telling it
to answer (checked that the server starts with it). 1292 backend tests pass; WinUI builds.


## A Jarvis identity: accent switch, presence orb, glow line (2026-11-07, PLAN 4.34)

Decided with the user in a question-and-answer pass (mock compared in the browser first): calm by default, dramatic
when active; Cyan and Amber both ship; presence = an orb plus a glow line on the composer edge.

- **Accent** (`JarvisAccent`, Settings -> Appearance): replaces iOS blue app-wide. One shade for fills and marks
  (azure #0077C8 / burnt amber #B85500, white labels) -- the soft-tint-plus-edge version looked dull on glass.
  Found on the way: code-built content (markdown, tool rows) took brushes at creation and kept the old theme's
  colours after a live switch (the long-standing "unreadable Jarvis text in light theme"); `MessageBubbleControl`
  now clears its render cache on `JarvisTheme.Applied`.
- **Orb** (`PresenceOrb`): arc-reactor rings + core + glow, XAML storyboards on rotation/scale/opacity only, so it
  runs on the compositor and never goes through the glass renderer (idle GPU stayed 0%). Sidebar: 28 px, replaces
  the logo there. HUD: the 52 px mic is the orb (dim while offline).
- **State** is derived, not event-driven: `Presence.For(streaming message, voice state)` in `Jarvis.Core` (7 tests).
  A confirmation card ends the stream without `done`, and it lands on Idle because `IsStreaming` goes false.
  The Tool look is held for 1.2 s -- most tools finish in well under a second and it flashed past unseen.
- **Reduce motion** (Settings): Jarvis's own switch, off by default. The first version followed Windows' "Animation
  effects", which is off on this laptop, so the orb never moved.
- Fixed in passing: the speaking pulse shared keyframe objects between two animations (a XAML object has one
  parent), which crashed the app with a stowed exception (0xc000027b) when an answer started streaming.
- Device-verified by the user: accent look, theme-switch readability, orb states in a chat turn, tool look.
  Not yet on device: HUD orb, voice-mode states, the Amber accent on every surface.

## The artifact panel, Freeform artifacts, and turns that survive leaving a chat (2026-11-07/08, PLAN 4.35)

Decided with the user in a question-and-answer pass (supersedes the "Context tab?" question in 4.23 and item 4 of
4.18): the right panel holds artifacts only, done well; files, instructions and memories stay on the project page and
the context meter in the toolbar. Spec: the Design System artifact's ArtifactPanel card (v52).

- **Panel** (`Views/ArtifactPanel`, `RightPanelViewModel`): a reading surface like the transcript, not a glass slab.
  Picker when a chat has several, version pill + list, Rendered | Source | Changes, and Copy / Save as file / Open in
  default app / Ask Jarvis to edit it (fills the composer, does not send). The diff is computed in the client
  (`Jarvis.Core/Text/LineDiff`, tested); the backend's version endpoints were already there. Resizable by its edge,
  width remembered. Restore is deliberately not an action.
- **Whose artifacts:** the open chat's own, in both spaces, reloaded on every chat switch. It used to list whole
  projects and kept the last chat's list after a switch, which read as "old artifacts"; with no filter at all the
  backend listed everything, including orphans of deleted chats (4 from Aug-Sep tests were deleted 2026-11-08).
  A fetch for a chat left meanwhile is dropped.
- **Opening:** by itself the first time a chat makes an artifact; choosing a chat with none closes it unless pinned
  (pin in the header, accent when on, remembered); opened by hand in an empty chat it stays open.
- **Freeform artifacts:** asked for one in Freeform, the model used write_file (`~/pomodoro.md`) and said "saved as
  an artifact" -- Freeform had no artifact tools. It now offers create/patch/read_artifact (the user's call;
  update_artifact stays workspace-only since patch covers it; +2,600 chars of head, `HEAD_BUDGET_CHARS`). They
  belong to the chat with no project; Freeform can't reach a workspace's by ID (`_visible` in `tools/artifacts.py`).
  An ephemeral Freeform chat can't store one (no session row: the tool returns an error).
- **Leaving a chat mid-answer** (New chat, another chat) used to cancel the turn: the reply was lost. Now the turn
  runs on, the reply keeps updating off screen (`_detachedReply` in `ChatViewModel`) and goes back into its chat
  after the history loads -- still streaming, or with its approval card (an approval prompt is never stored, so the
  reload alone could not show it). Finished off screen, the stored copy loads instead. A new message or Stop still
  cancels; only one turn runs at a time.
- **Launch crash** found on the way: `InitPresence` hooked `_appWindow.Changed` before `_appWindow` was set (the
  4.34 orb commit); moved after it.
- Device-verified by the user 2026-11-08 ("everything works good"), except the pin, built after.

## Bounded tool work and action claims (2026-11-25, PLAN 4.42)

- Native tools use eight dedicated workers. A timed-out call occupies its slot until the thread exits, and a full pool refuses new calls immediately. Chat permission checks run off the event loop, and folder counts on approval cards are capped.
- Freeform file reads skip recursive filename fallback. Workspace fallback stops after three seconds or 20,000 entries. Plain-text reads and line ranges cap retained text at 2 Mi characters. Web fetches cap decoded response bodies at 10 MiB, and attachment uploads copy in chunks under the configured size limit.
- The local chat loop checks completion claims before publishing reply text on recognized action requests and after tool use. It can ask the model to correct an unsupported claim once. Launch dispatch alone does not verify that a window came to the front.
- When the tool loop runs out of rounds, only the grounded correction reaches chat history and the client on a buffered turn. Corrected replies keep the replacement flag used by the desktop and phone clients.
- The governor's main-slot fallback now borrows context from the main slot up to 16K when the fast slot's usual context is smaller. This lets MiniCPM serve the main slot's tool prompt when Spark cannot fit in available VRAM.

## Thinking effort dropdown (2026-11-26, PLAN 4.41)

- The composer button shows the active effort and opens a menu above it. The menu lists Off, Low and High for direct selection and marks the active choice. Each chat starts at High and keeps its choice while Jarvis runs.
- Updated the Thinking and AppLayout usage notes in the Design System artifact and verified both after reload.
- WinUI built with zero warnings. All 42 Core tests and six backend thinking-level tests passed. The refreshed package opened in Windows, and its composer showed High and then Low. The user verified that selecting Low persists when returning from a new chat that started at High. Menu placement, the checkmark and keyboard selection were not separately verified.

## Local server ports (2026-11-26, PLAN 4.43)

- Moved the FastAPI desktop backend to 18000, llama-server to 18001, the captioner to 18002, embeddings to 18003, Laya to 18004, the mobile listener to 18005, and Bark to 18006. Unreal Editor owns the previous desktop port, 8000.
- Updated the WinUI launcher and client, backend settings, and developer scripts. The existing Tailscale HTTPS route forwards to 18005. The separate HTTPS route on 8443 kept its existing target.
- Verified the desktop and model listeners, HTTP 200 from each on-demand sidecar, and HTTP 200 from the mobile page through Tailscale. The user then confirmed that paired chat worked on their mobile device.

## Reliability, project files, study tools, and voice (2026-11-28)

- Grep stops after 250 ms in one match or ten seconds across the scan. It labels any matches returned before the limit as partial. Project and artifact route dependencies return SQLite connections to the pool after each request, including error responses.
- Startup's migration check and backup snapshots use encoded SQLite file URIs. Both work with database paths that contain spaces and `#`.
- Jarvis masks recognized credentials in chat input, model context, tool results, saved chat and memory, and the training log. The patterns cover provider keys, authorization headers, JWTs, labeled secrets, URL credentials, six-digit verification codes, and card numbers that pass a checksum. An end-to-end regression test checks that synthetic credentials stay out of the model prompt, saved history, and training log. Source files and existing records are left as stored.
- The project API supplies the workspace's folder classification. The Project page shows Add files for Jarvis-kept workspaces and sends picked folders to Explorer. A fresh view of the Design System artifact showed the updated ProjectPage usage note. The solution built and 42 Core tests passed. The user confirmed the folder controls work on device.
- Spark converted a fixture spreadsheet into a Word summary. The first slide-deck run produced one slide because Spark used the wrong delimiter. After adding a per-turn format example, a second run produced the requested three slides and speaker notes.
- Across the full student pass and the rerun of three cases, Spark passed all ten student checks. Live lookups used public contest, LeetCode and arXiv sources. Scheduling, reminders and class repeats used temporary local data. The claim checker now treats instructions like “Say the ID and I'll schedule it” as conditional offers, so a valid contest list survives. The practice skill asks for one small nudge without an algorithm walkthrough, and the evaluator recognizes a refusal to help while the contest is live.
- Voice Mode gives MiniCPM at least 16K context while its tools are available. The previous 8K context rejected an 8,523-token request. The isolated rerun generated a cold Kokoro MP3 in 6.4 s, started Voice Mode with Kokoro warm-up, recognized the wake word and question with CPU Whisper, routed to MiniCPM at 16K, and rendered the reply with Kokoro. The user confirmed Voice Mode worked on device, reported loud playback, and verified that 50% playback volume sounded right on the desktop.
- CPU Whisper is now the speech-to-text default. Desktop and remote voice uploads share an 8 MiB limit, and audio diagnostics scrub recognized credentials before logging.
- The initial backend sweep had 1,809 passing tests and seven failures. Five backup and migration cases passed after the URI fix. The local Git and search cases passed outside the sandbox with the Windows shell and DNS available.
- The full follow-up run passed all 1,822 backend tests and all 42 WinUI Core tests on the current working tree. The device-verified Project page and Voice Mode fixes landed in `901a64f` and `5756981`.

## Standalone definition streaming (2026-12-01)

- The local reply loop exempts short standalone definitions from initial buffering when tools are offered. Model routing still uses the broad keyword check. Explicit actions, live-data requests, mixed questions, and replies after tool use keep their buffering and completion checks.
- In the initial isolated Freeform run with stock Spark, “What is a GPU?” streamed 67 visible chunks in a tool-free Thinking High run. The first visible chunk arrived at 11.75 s and the turn finished at 13.6 s. Both Thinking Off runs picked a tool and buffered the final answer.
- A live VRAM request and a write to a new note both returned visible confirmation after the successful tool result. The saved note was verified on disk. The focused routing, tool-turn, and loop-guard suite passed all 124 tests. Desktop presentation is unverified on device.
- The initial full backend suite passed 1,836 tests. Two Git and web tests passed on rerun with Windows Git and DNS available. The recall test failed on the first of the month because its fixture expected yesterday to fall outside last month.
- The follow-up adds a turn-level instruction to answer standalone definitions from general knowledge. If the model still attempts a call, the reply loop skips execution and asks for the answer again while retaining the cached tool schemas. Turns with attachments, retrieved passages, or a voice route keep their usual behavior.
- Stock Spark streamed “What is a GPU?” without tools in three live Freeform trials. A live VRAM request still ran the system-status tool, and its visible reply followed the result. The recall fixture now uses fixed dates for an ordinary day and a month boundary. The focused backend suite passed all 162 tests.

## Freeform title scheduling (2026-12-01)

- Compared an immediate Freeform follow-up on warm stock Spark with and without background title generation, four trials each and Thinking Off. The median first model token took 0.76 s with titles and 0.55 s without them. The median first visible answer took 1.35 s and 0.93 s respectively. All eight follow-ups reused 7,341 cached tokens. The measured title overhead accounts for part of the latency seen on device.
- Title requests now wait for five seconds of quiet. A foreground chat request cancels an in-flight title request and the title can retry after chat goes idle. A newer reply in the same episode replaces the pending title context. If the model is unavailable when the idle window opens, naming waits for another eligible turn.
- On the updated isolated backend, an immediate follow-up showed its first text at 0.99 s and saved its title afterward. A follow-up sent during active naming canceled the title request within 68 ms of sending, showed its first text at 1.08 s, and the retried title was saved after the follow-up.
- All 87 focused thread, thread-keeper, remote, reply-loop, and thinking-level tests passed. Desktop presentation is unverified on device.

## Cold first reply and daily agenda latency (2026-12-01)

- The packaged desktop starts the main model through the governor-aware warm-up path. It primes the Freeform prompt with the normal system message and tool schemas after MCP connects, using a one-token request that creates no chat. It skips priming when a chat is already in progress. `LLAMA_WARM_ON_STARTUP=false` restores on-demand startup.
- In one isolated Spark comparison, “What is a GPU?” was sent 11 seconds after backend readiness with Thinking Off. Time to visible text fell from 16.71 s to 3.70 s and the first model token from 5.35 s to 0.47 s. Prompt cache reuse rose from 0 to 7,336 tokens. Loading the model and filling the cache moved earlier, into the period before the user sends a message.
- The original “what we have for today” turn spent 41.6 s after a successful 9 ms calendar call. A simple daily agenda now gets at most 128 reasoning tokens in the next local request after a successful read of today's calendar. The first model round, failed tool calls, and mixed requests keep their normal reasoning budget.
- With stock Spark at Thinking High and a synthetic Tuesday timetable, three capped trials kept the empty appointments calendar separate from the two classes and finished 6.75–8.09 s after the lookup. The final wording also scoped completeness to the two available sources and finished 7.09 s after the lookup in a separate trial. All 131 focused backend tests passed. The original user turn was not replayed. Desktop behavior is unverified on device.

## Startup panel reveal and model warm-up (2026-12-01)

- The user reported that the buttons and chat appeared in slow motion on the first panel reveal. In that launch, the reveal began at 13:53:12.104, Spark began loading at 13:53:12.793, and the prefill finished at 13:53:24.749.
- The packaged desktop requests the existing background warm-up after the opening animations settle or their fallback puts the panels in place. The backend still primes the shared Freeform prompt and honors the same governor, voice, and game checks. The user's first keystroke, mic tap, and manual model load can still request warming.
- Moving model warm-up left a 4.4 s reveal in the first two restarts. The instrumented launch showed a 1,675 ms gap between UI frames and reached the fallback after 4.03 s. The user narrowed the stutter to the central transcript.
- The Freeform repeater realizes every loaded item to preserve scroll anchoring. The initial fetch now reads 24 stored rows instead of 80 and maps them before posting the collection update on the UI thread. Older pages load when the user scrolls back or selects an earlier topic.
- The final Windows launch published 24 stored rows as 27 transcript items. The longest frame gap fell from 1,675 ms to 646 ms in the sampled launches. The reveal settled in 2.79 s through normal animation completion, and model warm-up began 14 ms later.
- The final WinUI solution built without warnings. All 69 focused backend checks for the warm-up and 53 for thread loading and remote changes passed in their respective runs. Visual smoothness and scroll-back feel are unverified on device.
- The user still saw stutter. A follow-up restart measured 647 ms to lay out the first transcript page. The window now completes that layout and scrolls to the newest message while the startup card is still in place. The startup springs advance through missed time in bounded steps, keeping a dropped frame from slowing the rest of the reveal.
- On the final packaged restart, the transcript layout took 772 ms before motion. The panels settled in 1.49 s from the start of motion, compared with 1.98 s on the previous baseline. The longest gap during motion was 115 ms. Spark spawned after settlement. The build passed with eight Windows capture API compatibility warnings in the existing capture code. Visual smoothness is unverified on device.
- With the user's approval, the center glass now appears at its final size and material, and its XAML fades in over 180 ms. The sidebar and toolbar retain their existing springs. One packaged run recorded 50 rendering callbacks over 1.42 s of motion, compared with 27 over 1.50 s on the previous run. The longest gap was 99 ms versus 111 ms. The WinUI build passed without warnings. The user confirmed the stationary reveal feels better on device. The local design notes are updated in `PLAN.md`. Claude requires sign-in to access and update the published artifact.

## Single-class calendar edits (2026-12-04)

- A holiday or room-schedule change can affect one class in a Jarvis weekly series. `calendar` accepts the original date in `occurrence` for `move` and `delete`. The approval names the class and that date. A rescheduled class retains its duration and displays its original date in the agenda.
- The agenda and reminder scheduler use the edited schedule. Google sync sends the excluded and replacement dates with the series, so the scheduled class and its replacement stay associated with the same series.
- Backend tests cover the tool, approvals, agenda, reminders, and a simulated Google API. The desktop chat flow and sync against a real Google Calendar are unverified on device.
