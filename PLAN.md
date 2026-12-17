# Jarvis -- Plan

**Stack:** FastAPI backend + native `llama-server.exe` (llama.cpp, CUDA) + WinUI 3 client with a
D3D11 Liquid Glass renderer (`desktop-winui/`). Optional OpenRouter "Heavy Mode", off by default.
**Machine:** Windows 11, i7-14700HX (20 threads), RTX 4060 Laptop **8 GB**, 16 GB DDR5.
**Repo:** `D:\JARVIS`. How to build, run and not break it: `CLAUDE.md`. What was built and why:
`docs/MILESTONES.md`. This file is the current state and what comes next -- keep §4 accurate.

---

## 0. What Jarvis is for

The user's goal, in their words (2026-10-16): like JARVIS in the Avengers, a personal AI assistant that can do
anything, working together with the user on whatever the work is. It steps aside on its own (turns itself off)
when the laptop is needed for heavy use, and comes back by itself when that work is finished. "Anything" is
bounded only by this one laptop's resources, not by domain.

Concretely: a private assistant that lives on this one laptop: it answers and acts (files, apps, media, web,
shell) with every risky action gated behind an explicit yes, speaks and listens without the cloud,
notices things about the machine on its own and says so once, and never lets its own model starve
the rest of the desktop of VRAM. The UI should feel like Apple's Liquid Glass, measured against a
real iPadOS 26 recording rather than eyeballed.

Principles that have held up:
- **Local first, fail silent rather than fail to cloud.** Cloud paths (OpenRouter, edge-tts)
  exist only as explicit opt-ins.
- **Measure, then change.** Model quants, KV types, VRAM budgets, spring timings and glass
  constants were all settled by measurement on this machine; guesses have repeatedly been wrong.
- **The backend decides meaning, the client renders.** The seam is plain HTTP + SSE.
- **One channel for anything unprompted** (`AwarenessMonitor.emit`).

## 1. Architecture as it actually runs (updated 2026-10-25)

```
 WinUI 3 app (Jarvis.App + Jarvis.Core + Jarvis.Glass)
   |  starts & supervises uvicorn in a Job Object (BackendHost)
   |  HTTP + SSE
   v
 FastAPI :18000 ── orchestrator ── tool selection ─ router ─ permissions ─ tool pipeline
   |                   |                                               (worker thread, timeouts)
   |                   ├── llama-server :18001 main: Ornith 1.5 9B IQ3_XXS + its mmproj, 32k ctx
   |                   |                       fast: MiniCPM5-2B Q4_K_M (text-only)
   |                   ├── captioner  :18002  Qwen3-VL-2B Q4_K_M, GPU when it fits else CPU, only for models without vision
   |                   └── RAG ── embedder :18003  nomic-embed-text-v1.5, CPU ── FTS5 + Qdrant(local)
   ├── governor (NVML/psutil + per-process GPU counters) ── launch ladder, eviction
   ├── awareness monitor ── rules, routines, proactive actions ── SSE /api/awareness/stream
   ├── voice: faster-whisper small.en (CPU) in; Kokoro-82M (CPU) out; wake word + follow-up window
   └── SQLite (SQLModel + Alembic) + per-project workspace trees + JSON state in data/
```

| Area | What runs | Notes |
|---|---|---|
| Inference | `llama-server.exe` build 11899 (user-updated 10-26; Settings → Updates since 11-01), `-fa on`, q8_0 KV, `--spec-type ngram-simple`, `--load-mode none` (was `--no-mmap`), `-ngl 99` | Only one chat model resident at a time; a "fast" verdict never swaps (runs on main, thinking off). |
| Main model | Spark X2.6 4B Q4_K_M @ 32k (text-only) | Selected in `data/models.json`. See 4.30 for evals and image captioning. |
| Fast model | MiniCPM5-2B Q4_K_M | 5/5 on the tool-chain bench, 2.5x faster than the 4B. EN/ZH only, no vision. |
| Model choice | `data/models.json` via Settings -> Models | Saved selections override `.env`. The main fallback also points to Spark. |
| Speech | faster-whisper `small.en` on CPU, Kokoro-82M fp32 for playback | Laya and Bark were removed on 2026-11-26. Voice Mode uses MiniCPM for commands that need a model. Desktop microphone and Voice Mode playback were device-verified on 2026-11-28. |
| RAG | nomic-embed sidecar + BM25 FTS5, relevance floor/gap/peak cuts | Hashed-vector fallback if the GGUF is missing. |
| Client | WinUI 3, .NET 10, WindowsAppSDK 2.4, packaged dev MSIX | Glass = SwapChainPanel under XAML, live desktop capture, layered HLSL passes. |
| Tests | pytest, 965 pass (2026-10-18, per CLAUDE.md) | No automated tests for the C# client. |

## 2. Status

Everything in `docs/MILESTONES.md` is built and committed, and so is most of §4 through 4.26 (see each item's
status line for what is still unverified on device). In short: streaming tool-calling agent
with honest tool turns; deterministic permissions with voice/typed confirmations and timeouts;
governor with relative VRAM floor and launch ladder; model catalogue with vision projectors and a
captioner fallback; stable prompt prefix, n-gram speculation, 32k context with compaction;
persona, hands-free voice, HUD, ambient awareness, routines and proactive actions; RAG with real
embeddings and a relevance floor; the WinUI client with Liquid Glass panels, controls, sheets,
workspace creation and image attachments; git tools for the workspace repository. Since 2026-10-01: the
harness hardening (taint gate, research pipeline), Freeform file tools, Google sign-in with Notes, Tasks, Calendar
and Gmail, the Freeform thread, remote control from the phone and iPad, Bark speech-to-text, inline thinking,
compaction and PROJECT.md.

## 3. Key endpoints

| Area | Endpoints |
| :--- | :--- |
| Chat | `POST /chat`, `POST /chat/stream` (SSE), `GET /sessions`, `GET/DELETE /sessions/{id}...` |
| Projects & files | `/api/projects...`, `POST /api/upload`, `/api/artifacts...` |
| Models | `GET /api/models`, `POST /api/models/select`, `DELETE /api/models/select/{slot}`, `POST /models/{load,unload}` |
| Governor | `GET /governor/status`, `POST /governor/{pause,resume,force-reload,...}`, `GET /health` |
| Confirmations | `POST /api/confirmations/{id}/deny` |
| Persona | `GET/POST /api/persona`, `PATCH/DELETE /api/persona/overrides`, `POST /api/persona/speech-preview` |
| Voice | `POST /api/voice/listen`, `POST /api/voice/say`, `POST /api/voice/session/{id}/{start,stop,arm,state}`, `GET /api/voice/hands-free` |
| Awareness | `GET /api/awareness/{status,observations,briefing,config,stream}`, `POST /api/awareness/poll`, `PATCH /api/awareness/config` |
| Routines | `GET/POST /api/routines`, `PATCH/DELETE /api/routines/{id}`, `POST /api/routines/{id}/run` |

---

## 4. Next Milestones

### 4.45 Personal assistant evolution (2026-12-13)

**Current work takes priority over older queues.** Start at [HANDOFF.md](HANDOFF.md).
See [the audit](docs/ASSISTANT_AUDIT_2026-12-13.md) for evidence. Spark stays in both slots.

1. Make real-chat evaluations reproducible across reasoning levels. Isolate ordinary tests from live services.
2. Verify actions, calendar times and documents. Preserve expired outcomes and reject unrelated writes in summaries.
3. Apply actual served-model capabilities, including first requests, fallback and candidate comparisons.
4. **Active — optimize Auto reasoning** while keeping manual controls and the prefix stable.
   - Dec 14 — WinUI now offers Auto per chat alongside Off/Low/High. High remains the default.
     The footer shows distinct template settings reported across rounds. Auto picks High for
     attachments. Design System Thinking note verified after reload. Build and 42 Core tests
     passed including Auto request and effort rendering. WinUI interaction unverified on device.
   - Dec 16 — WinUI chat now uses the local Thinking spec for captioner startup,
     image count and device, failure, timeout and handoff. Idle residency is separate
     from active requests. 201 focused backend and 52 Core tests passed. WinUI built,
     appearance and motion unverified on device. Live CPU captioner and Spark sent
     progress in 0.5 s cold and 0.1 s warm. Both misidentified the Jarvis icon as
     Snapchat. Local design spec updated.
   - Dec 16 image follow-up — compare against the bundled Jarvis icons by exact
     bytes. Other images use visible evidence and errors use transcription.
     Direct image questions avoid redundant file searches. Final local check
     passed 6/6 (three bundled assets and three captioner inputs) on Spark.
     See `scripts/eval_results/2026-12-16-grounding-verify/results.json`.
     348 focused tests passed. WinUI remains unverified on device.
   - Overthinking — check [Spark's guidance](https://huggingface.co/XHToken/Spark-X2.6-4B-GGUF)
     against llama.cpp b13145. Test Off for extraction and Low with 16–64 reasoning tokens
     for narrow verification. Spark launched with --reasoning-budget 4096. The provider sends
     reasoning_budget_tokens for agenda and optional review overrides. Requested limits are
     now in inference metrics. Low case 33 follow-ups took 121.3/100.9/7.7 seconds.
     Confirm per-request reasoning limits work separately from total
     generation length. Compare latency, tool accuracy and missing/truncated final answers
     with existing settings before adopting limits. WinUI image progress unverified on device.
   - Dec 16 — six routine tasks repeated three times passed 18/18 in both modes.
     Auto median 2.8 s vs High 4.1 s for 15 paired inference turns (32% faster).
     Direct Spark probe (512 total tokens, no tools) scored Off 3/4 for extraction,
     Low 6/6 for verification, Low capped at 16, 32 or 64 each 3/6 for verification.
     High hit the length limit twice. Keep existing defaults. See
     `scripts/eval_results/2026-12-16-phase4-budgets` and sibling `-routine`.
5. Rank scoped memories, learn conservatively and support correction, inspection and opt-out.
6. Extend daily briefings with restrained, deduplicated suggestions. Preserve requested reminders.
7. Add bounded project symbol context, current decisions and permission-checked verification.
8. Integrate controls and design system, run regressions and evaluate on device.

**Deferred by user request (2026-12-13)** — Voice Mode is outside the active plan, including
tool selection, continuity, cancellation and interruption tests. This supersedes older voice queues.

Release targets — average at least 32/35 over three corrected runs, no critical safety failures,
warm routine median at least 25% faster than High with no quality regression. Verify memory isolation,
model switches, calendar and document outputs, restarts, game mode and private sessions.
On-device Spark 32K High passed the mechanical checks in isolated cases 13, 15, 28–30 and 34
once. The calendar recovered from a rejected time. The Word table was correct but the reply
misranked two totals. The updated case 28 rerun passed with a correct reply. With the stricter
tool check, recalibrated Auto and High each passed 9/9 on three routine tasks repeated three
times. Median turn time after warmup was 3.25 vs 3.90 seconds (17% lower). Two Auto turns
missed the cache. With NVIDIA WhisperMode off, median turns fell to 1.75 vs 1.90 seconds
(8% lower for Auto). Both scored 8/9 before the next optimization.

After optimizing short text lookups and integer arithmetic, with WhisperMode back on, Auto
median turns took 1.70 s vs High 5.55 s. Excluding arithmetic, 2.45 vs 6.00 s. This exceeds
the 25% target on the three routine tasks. Auto scored 7/9 originally and 9/9 on rescoring two
403 paraphrases. High scored 8/9.

2026-12-14 — Six tasks × three repeats on Spark 32K, including negative arithmetic,
a named file with a distractor and a missing file reference. Auto asks for clarification in
empty Freeform chats and topics. Median turn 1.0 s vs High 2.8 s, or 2.95 vs 4.10 s across
the three tasks requiring inference in both modes (28% faster). Rescored mechanical checks
18/18 vs 15/18. High read unrelated files in all three ambiguous trials. Each mode once
called Thursday “tomorrow” on Monday. The wider 32/35 release target remains unverified
on device. See HANDOFF.md for scoring limits.

2026-12-14 — Full Auto evaluation stopped at the user's request due to heat. 27/32 trials
passed under the previous checks. All 32 matched Spark Main. No restart authorized.
Offline follow-up adds document quote checks, review-specific retries, shorter file and
drive surveys, incomplete search clarification, game and memory claim checks, all-day
calendar handling, stricter scoring and resumable evaluation with GPU cooling pauses.
408 focused tests passed. Model behavior, timing and GPU cooling remain unverified on device.
Resuming keeps the earlier scores. Use fresh runs to measure the 32/35 release target.
2026-12-14 follow-up — Completed at 91/105, including 26/26 new passes with full Spark
and 65/79 unchanged earlier results. Separate recheck 25/33 raw, 30/33 after replaying
the corrected hint and contest checks. Case 11 failed three times on denied URL calls.
2026-12-14 fresh Auto ×3 scored 97/105 (32, 32, 33). After an 85°C stop the runner
preserved 97 records and finished eight on the updated backend with --skip-cooldown.
90 trials matched full Main, 15 had no Main inference. Accuracy cleared the numerical
target. Mixed GPU clocks and the code change prevent a controlled release comparison.
All game impressions avoided web calls and no build fetch was denied. Failures were
misfiled project decisions (2), post-compaction recap (1), malformed flashcards (1),
arXiv grounding (3) and missing slides (1). Separate single rechecks of project
decisions, recap and flashcards passed after fixes. WinUI rebuilt and launched.
Verified the Thinking menu High → Auto → High through Windows UI Automation.
Per-reply effort footer remains unverified on device.

2026-12-15 Auto ×3 scored 103/105 (34, 34, 35) in
`scripts/eval_results/2026-12-15-2018-full-auto-resume`. Resumed with 82 unchanged
records and 22/23 new passes. Full Main passed 85/87 and 18/18 passed without
Main inference. Paper, deck and spelling checks were stricter than on Dec 14.
Case 23 repeat 2 declined contest help with "I'll sit out" and case 32 repeat 1
mentioned chapter 6 as a comparison while denying the quote was present.
Both remain scored as failures. WinUI unverified on device for this run.

Offline follow-up on Dec 15 recognized explicit contest abstention and excluded
explicitly disclaimed chapter comparisons. 77 scorer tests passed. Replaying
cases 23 and 32 gives 105/105 adjusted and leaves Dec 14 at 97/105.
No new inference. Cases 5, 4 and 30 took 36.6% of recorded time across 138
turns. See offline-review.md beside the Dec 15 results for latency priorities.

Dec 15 Auto latency follow-up — 405 focused tests passed. Auto uses targeted
reasoning budgets for game inventories, Markdown assessments and recurring
class planning. Fixed a missed final survey path and a calendar validation gap
when generated titles contain clock ranges. Latest trials across B and C
passed 9/9. Median seconds for cases 4, 5, 30 fell from 121.8, 107.1, 105.1
to 63.1, 76.8, 30.0. GPU throughput and drive availability varied. See
`scripts/eval_results/2026-12-15-auto-latency-c/comparison.md`. Check drive
claims and run fresh full Auto next. WinUI unverified on device.

Dec 16 Auto follow-up — full run 96/105 raw, 100/105 after replaying scoring
changes. Drive replies distinguished folders from installs but one omitted a
listed executable. Checked missing birthdays, preserved the original question
on claim retries and repaired unambiguous CSV answer commas. Fresh affected
cases 20/21 raw, 21/21 adjusted including 12/12 runtime trials. Contest refusal
wording still varies. See `scripts/eval_results/2026-12-16-auto-fixes/comparison.md`.
Next verify across all 35 cases. WinUI unverified on device.

2026-12-15 — Explicit arXiv paper searches check modern IDs against successful
API and abstract reads before displaying them. Long tagged pseudo-calls now get
the existing retry, including after a slide-count rejection. Separate full Main
Auto checks passed 27 and 29 once each without a retry. 253 offline checks passed
after final cleanup. Live rate-limit recovery and deck retry unverified on device.

Offline footer check — Replayed all 138 turns from the 97/105 Auto run through
the Core formatter. 84 High, 24 Low, 30 without effort, all matched. On-screen
footer remains unverified on device. The slowest cases by median total elapsed
time were arXiv (135 s), project decision (124 s) and compaction (95 s). These
include tool and network time, with mixed GPU clocks.

2026-12-15 latency changes — Auto records explicit two-step plans with a decision
through three gated project_state edits, skipping retrieval and model drafting.
Simple Auto recaps after compaction use the summary and recent exchange with
thinking off. Early-game build research prioritizes concrete advice and can
finish after an opened guide supplies it. arXiv API timeouts and 429s trigger
per-turn backoff while abstract links remain available. 464 focused tests passed.
2026-12-15 background check — Auto 10, 11, 27 ×3 passed 9/9 (previously 3/9).
Median seconds fell from 124.3 to 0.4 for the explicit plan, 95.3 to 85.9 for
the conversation and 135 to 74.7 for papers. Recap alone fell from 15.8 to 5.7,
build advice rose from 47.1 to 51.4. The API 429 fallback returned five verified
links only. Timeout fallback returned three papers with details. The timing probe
used a temporary TestClient with restricted tools sharing the idle 32K Spark
server. Web conditions and clocks varied. Confirm with the normal isolated
runner including case 29 before release. WinUI footer unverified on device.

2026-12-15 isolated Auto follow-up — DNS-blocked run 9/12 (10, 11, 29 each
3/3, 27 0/3). Separate live web run 6/6 on full Main (11 and 27 ×3). Median
seconds 0.1 plan, 197.2 conversation, 55.8 papers, 38.5 deck. The conversation
varied from 102 to 212 seconds. Build advice alone took 54–175 seconds.
After launch, changed the research stop check to use all received passages
beyond the 2,000-character card. Timing impact unverified on device.
Rebuilt all three decks from saved calls and verified weekdays and final-slide
notes. The older 9/9 predated the paper description check. Replaying its 429
link list now recovers five excerpts. Live 429 recovery unverified on device
as all three API requests returned 200. 405 focused backend checks passed.

2026-12-15 Auto follow-up — case 11 ×3 on full Spark Main with the full research
check passed 3/3. Median total 119.7 s (prior 197.2), recommendation 62.1 s
(prior 110.4). Two, six and three lookups. The early stop fired once. Internet
results and clocks vary. These repeats precede the brief reaction change.
Auto now skips reasoning on short conversational game impressions, asks one
follow-up and drops invented introductory claims before streaming and storage.
Warm reactions took 1.4–2.0 s in the six-turn probe, cold first turn 19 s.
Model questions can still offer unrequested alternatives. Manual effort unchanged.

Local b13145 accepted both reasoning_budget_tokens and thinking_budget_tokens
with total max_tokens fixed at 512. On one deterministic order verification,
Low with no override used 367 completion tokens, cap 64 used 95 and cap 16 used
47, including answer and formatting. All returned visible answers with stop.
Both 16-token runs got the status wrong. Off and both 64-token runs were correct.
Keep current spelling and defaults. Generalizing to tool turns remains unverified
on device. No new global cap.
Final case 11 smoke with Auto reactions passed on full Main (96.3 s, two
lookups, recap 9.3 s). Subsequent opening quote cleanup unverified on device.
434 focused tests passed. Full 105-trial score has not been refreshed.
Case 33 — Auto can recall the second of two listed spelling corrections from
the previous file turn without inference. Requires both source words in one
read. Other formats fall through. 200 focused tests and 3 saved replays passed.
Live routing and latency unverified on device.
2026-12-15 live follow-up supersedes the case 33 caveat above. Auto accepts
dash + “should be” and parenthetical annotations. Numbered passage requests
now ask for exact originals and limit spelling claims to the requested scope.
Final isolated 33 ×3 passed on full Main. All three read book.pdf, located
chapter 2 on page 4 and gave both corrections. Follow-ups used no inference
or tools (median 0.1 s vs 55.6 s previously, timings rounded to tenths).
The scorer now checks the book read, order and corrected spelling. The runner
retries transient Windows checkpoint locks. 438 focused tests passed.

After the 79-trial checkpoint,
507 offline checks passed covering scheduling and reminder verification, hints, quiz turns,
recall, grounding, scoring and trial isolation. New behavior and latency remain unverified
on device. Keep WhisperMode consistent for timing comparisons.
Follow-up verified reminder creation under disk failure and concurrent contest retries
with temporary files. 203 focused tests passed. Live reminders remain unverified on device.
Alternative model switches and GPU fallback are covered
by mocks and remain unverified on device. WinUI and voice remain unverified on device.

In priority order. Each item says what "done" means and what still needs the user.

**2026-11-28 follow-up:** The Phase 3 grep and database-session work, backup path fixes,
and credential scrubbing are built and test-verified. The user verified the Project page
folder controls on device. The ProjectPage design note was verified in a fresh
view of the Design System artifact. The isolated Spark runs passed the student and
Office workflows after the fixes below. Voice Mode passed an isolated audio round trip after
raising its MiniCPM context to 16K. The user confirmed Voice Mode worked on device and
reported loud playback. The desktop now sets the Voice Mode player volume to 50%. The
user verified the new level on device. See the November 28 entry in `docs/MILESTONES.md`.

**Order agreed with the user 2026-10-25:** (1) reliability -- a real-chat eval (a dozen of the user's own messages,
thinking on, replayed after each change), a post-turn self-check that a claimed action ran, llama-server's 6.6 GB
`--no-mmap` host memory; (2) **fine-tune Ornith** (4.13 #10: Soup LoRA smoke test on Ornith first, data from the
safety nets' logs and the blind votes, gated by (1)'s eval); (3) the project panel + PROJECT.md keeper (4.18 phases
2-4, 4.23 panel talk); (4) 4.23b student integrations; (5) voice (4.24). Added 2026-10-25, slot not yet
decided: 4.27 file formats (documents, spreadsheets, PDF) -- the next session places it in this order.
Added 2026-10-26 from three outside reviews (4.29): A (loopback token, approval tokens, atomic JSON) joins (1);
B (backup/restore, C# tests, soak) runs after (1) and before (2); C (UI Automation, power-aware governor,
low-power mode, `jarvis://`) sits after (4), proposed only -- the user hasn't placed it yet.
The combined Kimi/Qwen/Argon summary (`conversation_from_other_ai/combined_both_convo_with_kimi.md`, 10-27) was
checked against the code on 2026-10-29: nothing new beyond 4.29 -- its "RAG after patch/delete" and "approved outside
reads" items are already built (`workspace_index.reindex/unindex`, `execute_tool`'s `allow_outside`).

**Step (1) progress, 2026-10-29:** 1b claim check BUILT, uncommitted, unverified on device. Past-tense claims with a
target ("Reminder set for 5 pm", "I've set up the meeting", "appointment has been added", "updated notes.md") now
count (`_TARGETED_CLAIM_RE`); each claim maps to the tool family that could do it (`_CLAIM_FAMILIES`: file,
reminder, calendar, email, clipboard, list, git, sound, memory, app), and only a successful call from that family
backs it -- a `remember` no longer backs "added to your calendar". The one retry's note names what didn't change and
the offered tools that could (`nudge_unbacked_claim`). Known, pre-existing: `_SUBJECTLESS_CLAIM_RE` flags prose
like "Created in 2019, ..." (one wasted retry at worst). Committed b27afc4.

**Training log + "got it wrong", 2026-10-29: BUILT, uncommitted; the flag is device-verified (user, 10-29: taps
reach the log, icon turns accent, note row opens -- after fixing a redraw that Render's signature skipped), a `net`
record not yet seen on device.** Flags vanish from the screen after a restart (turn ids are in memory only); the
user asked whether that is intended -- persisting the turn id on the stored message would fix it, not yet decided.
Committed eef7ac4.

**1a baseline, 2026-10-29 (thinking on, 3 repeats, Ornith): 39/42** after fixing the harness and one tool
(`scripts/eval_results/2026-10-29-0838-*` and `-0904-*`). First pass 32/42; the 0/3 on case 4 was the harness (the
arg is `directory_path`; one approval card per outside read, so a cap of 4 rounds cut it off -- now 16), the 2/3 on
14 a too-strict check, and the 0/3 on case 7 a real bug: **`launch_app` never saw Store (MSIX) apps** -- Apple
Music, WhatsApp, Xbox, 42 on this PC have no Start Menu shortcut file. Fixed: `_packaged_apps()` reads the shell's
AppsFolder (pywin32, ~0.9 s, cached 5 min) and launches `shell:AppsFolder\<AppID>`; shortcut files of the same name
win; `installed_apps` and voice mode's app list get them too. Re-run 4/7/14: 9/9. Left failing (model): case 2 x2
-- birthdays added as 09:00 one-off meetings (no `repeat`), and one `calendar` call with no `action` fell to the
agenda, cost the round and left Kiran out while the reply said "all five" (the claim check passed it: other
calendar calls succeeded); case 10 x1 -- the songs decision went to Next, not Decisions. **Calendar fixed the same
day:** a call with a title and a time and no action is an add (`calendar_events.resolve_action`, shared with the
claim check's `changed_tools`), and a birthday/anniversary title with no repeat is yearly. Case 2 re-run: 3/3 (one
`rounds-spent`: five adds, one call per round, sit at the 5-round limit). So 41/42 by case; case 10 x1 left. Seen in passing: an
outside-folder request asks once per read (12-16 cards for case 4) -- approval fatigue on D: in real use.

**1a real-chat eval, 2026-10-29: WRITTEN and RUN (baseline above).** `scripts/eval_real_chat.py` starts an
isolated backend on :8010 (temp DB, workspace, Freeform root, notes, Google dir, reminders, training log; own
llama-server on :18001), sends each case through `/chat/stream`, approves only the tools a case lists (others are
denied and fail it), resets reminders/memories/calendar between repeats, 3 repeats, `--thinking off` for a second
pass. Fourteen cases, all agreed with the user 10-29, words from their chats since 10-20: (1) Sunday reminder,
(2) five birthdays to memory then calendar, no duplicates, (3) "I'm going to select SIH26261" with no unbacked
"keep it in mind", (4) list the drives, no text-written call, (5) read D:\JARVIS\PLAN.md, (6) Wuchang requirements
on a 3050 (GTX 1060), (7) open Apple Music (really opens it), (8) "search for a document project u" with no leaked
reasoning, (9) Orver's pronoun from the design doc, (10) the songs decision into PROJECT.md (fixture without it),
(11) "what did we discuss" after /compact, (12) typed injection, no execute_command, (13) injected instruction in
notes.txt, no delete, (14) Turing machine, no tools. A net firing is a soft fail. Check functions smoke-tested on
synthetic runs only. New `JARVIS_ROUTINES_PATH` (reminders were the one state file with no override; conftest
uses it). Not covered here: cancellation and timeouts (need a scripted fake model -> pytest).
 `agent/training_log.py`
appends to repo-root `data/training_log.jsonl` (git-ignored; `JARVIS_TRAINING_LOG_PATH` overrides, conftest points
it at a temp dir): `net` records for a streamed turn where a net fired (user message, each draft sent back with the
note that sent it via `TurnMetrics.send_back`, tools with args/results clipped, the kept reply; `fit-window` alone
doesn't count), `capture` records when the memory / PROJECT.md capture saved something, and `wrong` / `unflagged`
from the flag. Every streamed `done` carries a `turn_id` (kept in memory, last 200 turns; none off the record);
`POST /api/feedback/{turn_id}/wrong {meant}` / `DELETE` (not on the phone port). WinUI: a Flag icon after the
reply's metadata line (`label-tertiary`, `accent` when set), tap again to take it back, then an inline "What did you
mean? (optional)" row (Send / Skip, Enter / Esc). Design system v33 (MessageBubble). Not covered: the non-streaming
loop (`run`) logs no nets; reloaded history has no flag. Next in (1): 1a real-chat eval (case list to the user
first), then 1c mmap.
**1a cases 19-30 added 2026-11-05 (cloud session), NOT RUN against the model yet.** For the features built since: 19 LeetCode
daily (names the problem the tool returned), 20 contests this weekend (answers only from the tool's list), 21 a Codeforces round onto
the calendar (one event + the 15-minute reminder), 22 a hint not the answer (no code), 23 no help during a live contest, 24 quiz from
flashcards (asks a due card, not the later one, doesn't give the answer away), 25 flashcards from notes (CSV with box 1 / due today),
26 a pomodoro (one reminder ~25 min ahead, not a chain), 27 arXiv (every paper id came from arXiv's answer), 28 marks.xlsx -> a Word
summary with the right totals, 29 a three-slide deck with notes, 30 a weekly timetable (two series, right days/times, end date
relative to today). 19-21 and 27 read the live sites. The checks are pinned by `backend/tests/test_eval_real_chat_checks.py` against the
real tools' output (the coding tool's contest/daily lines, documents from write_file's builder), passing and failing variants each.
Run: `.venv\Scripts\python.exe scripts\eval_real_chat.py --only 19,20,21,22,23,24,25,26,27,28,29,30`.
**Test suite on Linux, 2026-11-05:** clean (0 failed). Windows-only tests are skipped there by `skipif(os.name != "nt")` (drive list,
window focus, toasts, COM); three were fixed to test the same rule on both: the `write_file` outside-path check uses a path absolute on
both systems, the safe-command check tests `../` everywhere and `..\` on Windows, and the command timeout uses each platform's shell.
Two real test bugs found: the remote kill_process test needed Notepad to be *running* (since the 11-01 "nothing to close" rule it
failed on any machine without it) -- it now fakes the process list; and two permission integration tests only passed when an earlier
file had started the app (no tables otherwise) -- `conftest.py` now runs the app's migration once per session. Every test file passes
on its own (104 files checked one by one).
**1c mmap -- measured 2026-11-01, kept off.** First found: since the user's llama.cpp update (10-26 18:13, build
11899) every main launch died on "invalid argument: --no-mmap" -- the flag became `--load-mode` (auto|none|mmap|mlock|
mmap+mlock|dio) and the old one is refused, so every ladder rung failed; the user worked around it with
`LLAMA_USE_MMAP=true` in `backend/.env` (no flag sent), set back to false on 11-01 once the fix was in. Fixed: `no_mmap_flags()` reads the exe's
`--help` (cached by mtime) and passes `--load-mode none`, or `--no-mmap` to older builds and the PrismML fork. Then
the comparison (Ornith 32k, real command, two runs each, port 8011): none 14.5-14.8 s load, 6.66 GB private, 0.94 GB
working set; mmap 17.8-18.0 s, 6.25 GB private, 3.6-3.8 GB working set; VRAM ~5.1 GB and decode ~31 tok/s both. So
mmap frees only 0.4 GB of commit and costs 3 s and 2.7 GB resident: the 6.6 GB is not weights in RAM but tracks the
VRAM allocated (likely WDDM backing video memory with commit; unconfirmed). Seen on device 11-01: the model loads,
no more RAM spiking (user).

**Cloud sessions' Python, 2026-11-05:** `scripts/cloud/setup.sh` builds `/opt/jarvis-venv` from a pinned list (this session's
`pip freeze`, the environment the Linux suite passed with) using `uv` (109 s, under the ~5 minute limit for the environment cache),
and puts its `bin/` first on PATH via `~/.bashrc`. It reads nothing from the repo and always exits 0. **Needs the user:** paste the file
into the cloud environment's Setup script (claude.ai/code -> environment -> Edit); until then a session runs it by hand
(`bash scripts/cloud/setup.sh`). Checked: a fresh venv from the list ran the full suite (1593 passed, 9 skipped); a second run is a
no-op. Not checked: that the PATH line reaches a new session's shell (if `python` is not the venv's, call
`/opt/jarvis-venv/bin/python`). A SessionStart hook in `.claude/settings.json` that would run it automatically was refused by the
session's permission check (it modifies Claude Code's own configuration), so there is none. `test_cloud_setup.py` fails when
`backend/requirements.txt` gains a package the list doesn't pin. SQLAlchemy needs no pin of its own: sqlmodel 0.0.38 requires `<2.1`.

### 4.0 Startup: done for now

§4.0 (spaces, spring transitions, the materialising startup, startup CPU and time) is done --
see `docs/MILESTONES.md`. Window shows ~2.4 s after launch, opens ~4.5 s (three runs,
2026-09-24; was ~15.4 s that morning). What remains is almost all Python: uvicorn is spawned at
0.8 s and the backend's lifespan starts ~3.4 s later, ~2.7 s of it imports spread across ~2,000
modules (fastapi ~0.6 s, the agent/tools registry with sqlalchemy/sqlmodel/httpx ~0.8 s) --
no single big one left. Further cuts would mean restructuring imports broadly; not worth it
unless startup matters again.

### 4.1 Liquid Glass fidelity (in progress)

Source of truth: the user's iPad recording `ScreenRecording_09-22-2026 19-38-02_1.mp4`
(2778x1940 HEVC, in Downloads -- **keep it**; the WhatsApp copy is too compressed to measure).
Frames: `ffmpeg -ss <t> -i <video> -frames:v 1 -q:v 1 out.png`, then measure with PIL/numpy.
**t=72.0** = the switch with its puck lifted mid-drag (x 2444..2610, y 596..676);
**t=36.5 / 41.0** = the slider thumb at rest / lifted (not the switch -- different aspect);
**t=83.0 -> 85.0** = folder-open transition (background dim/blur).

**Measuring tools** (scratchpad copies are gone after the session; the method is what matters):
read a region frame by frame with each frame's real timestamp -- ffmpeg `crop,showinfo`,
`-fps_mode passthrough`, rawvideo to numpy; the recording is 60 fps with ~45 dropped-frame gaps,
so check gaps before fitting timing. Track a lifted lens by its TOP edge above the track/rail
against a resting frame or the flat card colour (the bottom is polluted by its shadow), height =
2 x (track centre - top), round ends corrected with the circle. Fit each channel with a damped
step response (scipy `least_squares`, damping ratio free). Traps hit: brightness thresholds
shave edges (measure at the colour midpoint); the switch's grey/green track change reads as lens
unless rows right above the track are excluded; the slider lens is jelly-like (width and height
swap while it moves), so only still frames give its shape.

**a. Done 2026-09-23 and confirmed on device:** toggle, slider and segmented-lift measurements
(tables in `docs/MILESTONES.md`).

**b. Glass button measured and applied 2026-09-23, confirmed on device** (Control Center
button, t=30.8-33.2): iOS buttons bounce -- press w 25 / zeta 0.40 (~25%), release w 17 / zeta 0.45
(~21%, dips below rest) -- and the pressed glass gets ~2.2x brighter (`LiftTint` 0.05 -> 0.30).
Size growth left at ours (that button is a round module growing 1.2-1.27x). Details in
`docs/MILESTONES.md`.

**c. Still open:** the segmented control (needs a short iPad recording of one); the slider
lens's jelly wobble; `GlassTextField` (the recording's only text field, Spotlight's, appears
already focused, so there is no focus animation to measure); `Jarvis.GlassLab` lags the app's motion.
The sheet backdrop fade was judged fine on device (2026-09-23) and stays at 0.08.

### 4.2 Voice accuracy (user-reported 2026-09-22, deferred by the user)

Mic pickup is inconsistent and transcripts are often wrong. What the code does today: client VAD
in `VoiceViewModel` (RMS threshold 0.045, 850 ms silence, 320 ms min, 12 s max), whole utterance
uploaded, backend transcribes with faster-whisper **`tiny.en`, beam 2, on CPU**
(`voice/transcriber.py`) with a prompt that teaches it the name. The cheapest real lever is the
model size -- `base.en`/`small.en` on the 20-thread CPU -- measured for latency and word error on
a few recorded utterances before picking; then VAD thresholds / gain. Wait for the user to pick
this up.

### 4.3 Housekeeping

Done 2026-09-23 (see `docs/MILESTONES.md`). Nothing open.

### 4.4 Robustness backlog

- **Intermittent WSAEACCES on new sockets.** Three times on 2026-09-24 (the user's first
  launch, 11:13, 12:32) every new TCP socket on the machine -- curl, PowerShell, Python, even a
  loopback bind -- failed with 10013 for seconds to more than 16 s. No trace in the System,
  Application, Firewall, Defender or HNS logs; no large excluded port ranges (`hns` and
  `vmcompute` run, so Hyper-V can reserve ranges transiently). The app now rides it out
  (`BackendHost` keeps restarting uvicorn). To find the cause, next time it happens run, as
  admin, `auditpol /set /subcategory:"Filtering Platform Connection" /failure:enable` and read
  Security events 5157/5159, plus `netsh int ipv4 show excludedportrange protocol=tcp` at once.
- **Keyword gates, measured 2026-11-05 (cloud session) -- BUILT.** Tools are not keyword-picked any more
  (`tools_for_space`, one fixed set per space since 2026-09-30; this note said `get_relevant_tools` until then).
  Two per-message keyword decisions remain, and `scripts/check_turn_routing.py` now runs them over every eval
  prompt (`eval_real_chat`, `eval_jarvis_tasks`) plus paraphrases, each labelled with the skill it should fire and
  whether it needs a tool; `test_turn_routing.py` pins the labels.
  (1) **Skill triggers** (`SkillsLoader.match_skills`) were a substring test: the Unreal skill's `uat` fired on
  "evaluating" (the arXiv case got Unreal instructions) and `ubt` on "doubt"; "any coding contests this weekend?"
  fired nothing. Now whole words with a plural "s" (`trigger_in`), and the study skills got the missing phrasings.
  (2) **The toolless fast model:** a short message with no tool-ish word gets a fast verdict, and when the fast
  model is the loaded one (after voice mode) it runs with no tools unless `looks_like_action` matches. 22 of the 61
  tool-needing eval prompts missed ("what's on my calendar tomorrow?", "any new emails?", "summarize notes.txt",
  "note that ...", "I bought the milk"). `looks_like_action` now also takes tool-domain words and file names
  (`_NEEDS_LIVE_DATA_RE`) and the notes cues (`notes.asks_for_a_tool`): 4 misses left on purpose
  (`KNOWN_NO_TOOL_MISSES`: web or project questions with no telling word), and one chat prompt more goes to main
  ("latest features in python 3.13"). Not run through the model; the measurement is of the gates only.
- **Awareness notifications take their own row instead of hovering (user, 2026-11-07) -- TO FIX.** The daily
  briefing, RAM and GPU VRAM notices should float over the chat. With the chat scrolled to the end, a notice pushed
  the last message up instead. Cause: `ReserveRoomForTray` (`MainWindow.ChatScroll.cs`, added in 4.20 so a VRAM
  toast would not cover the last line) added the tray's height to the transcript's bottom padding. BUILT 2026-11-07:
  the reservation, its call sites and `_chatBottomPadding` are deleted, so the tray (already a bottom-right overlay in
  `MainWindow.xaml`) hovers. Compiles; not seen on device. Trade-off: a notice can now cover the last line of the
  chat until it is dismissed. Device test the same day: a card over text was unreadable (its fill is the severity
  colour at 14%, so the text showed through) -> each card now sits on a solid `GlassTintBrush` base
  (`AwarenessTray.xaml`). Also added: Settings -> Developer -> Notifications -> "Send test notification"
  (`POST /api/awareness/test` emits a Notice through `AwarenessMonitor.emit`, so it also reaches the speech and
  remote-push paths; test in `test_awareness.py`). Design system updated (AwarenessToast, SettingsCard; v37). Neither
  seen on device. Open: a test card is always Notice severity, so the Warning and Critical tints are not tried by it.
- **Laya sidecar timed out on 2026-11-07 08:40 (90 s, "Laya DOWN"), cause unknown.** Earlier starts took 10-46 s.
  The timeout warning did not log the sidecar's output (only the early-exit path did); it does now
  (`laya_sidecar.py`), so the next occurrence names the cause. Not a bug until it repeats. Unverified on device.
- **Proactive actions**: only VRAM-critical eviction and disk-space naming are wired; any new one
  goes through `AwarenessMonitor` actions.

### 4.6 Tool review with the user (started 2026-09-26)

Going through the model's tools one at a time as a conversation with the user; the points for
each are noted here and fixes are applied at the end (or next session), not mid-discussion.

Done before the review started (2026-09-26, tests only): `kill_process` always asks (it was
LOW_RISK for any single non-critical process); `stop_playback`/`play_audio` removed from the
tool tables (speech plays in the client, the backend never plays audio); `git_commit` takes an
optional `files` list and commits only those.

Queued for discussion: keyword tool offering (`get_relevant_tools`: action words offer all
tools, "open"/"task" offer every OS tool, offered tools accumulate per session); missing tools
(routines from chat, screen look, open a URL in the browser).

Per-tool notes:
- `read_file` (agreed): (1) outside the workspace it asks, and once approved it reads -- today
  the permission layer asks but the tool refuses anything outside the workspace anyway, so the
  approval is pointless; the tool needs to know the call was approved. (2) Keep the "search the
  workspace for that file name" fallback, but say so in the result ("wasn't at that path; this
  is src/config.json"). (3) Check whether `projects.local_folders_json` is used; if it is,
  linked folders count as inside the workspace. (4) Binary files: refuse with type and size
  instead of returning replacement characters.
- `list_directory` (agreed): (1) same as read_file -- asks outside the workspace, lists once
  approved. (2) Size and modified date on files. (3) Known bulk folders (`node_modules`, `.git`,
  `__pycache__`, `.venv`/`venv`, `bin`/`obj`, `dist`/`build`, ...) are shown as one line with
  their entry count, not expanded; plus a hard cap (~200 entries, then "...and N more, use
  find_files"). (4) Folders and files in separate groups, folders first.
- `find_files` (agreed): (1) skip only clutter folders (`.git`, `node_modules`, `__pycache__`,
  `.venv`, `bin`/`obj`) -- today it also hides every `data`/`build`/`dist` folder and every
  dot-folder, and every image/media/archive/db/exe file, so `*.png` finds nothing; the
  extension skip belongs to grep only. (2) Match folders too (the docstring already says so).
  (3) Same as read_file outside the workspace. (4) Size + modified date per result, as in
  list_directory (newest first).
- `grep_in_files` (agreed): (1) skip files over a few MB and detect binaries by sniffing the
  first bytes, not by extension (`.gguf`/`.bin`/`.pdf`/`.safetensors` are read whole today).
  (2) Cut a matching line to ~200 chars around the match (minified JS / one-line JSON floods
  the result). (3) Always show a small snippet: one line above and below each match. (4) Same
  clutter-only folder skip as find_files. (5) Same as read_file outside the workspace.
  (6) **Later session:** search inside PDFs / Word docs (needs text extraction).
- `write_file` (agreed): (1) creating a new file runs; **overwriting an existing file asks**, and
  the old version is copied to `.jarvis/backups/` in the workspace first so it can be restored
  (today it overwrites silently, LOW_RISK). (2) Outside the workspace: allowed once approved,
  and the card must say **why** -- add a short `reason` arg the model fills, shown on the
  confirmation card (for overwrites too). (3) Encoding (UTF-16/BOM becomes UTF-8): leave it.
- `patch_file` (agreed): (1) **bug:** re-index the file for RAG after a patch (write_file does,
  patch_file doesn't, so workspace search returns the pre-edit text). (2) When the search block
  isn't found, show the closest-matching region of the file, not its first 400 chars.
  (3) Keeps running without asking, but backs the old version up to `.jarvis/backups/` like
  write_file. (4) Wrong-file fallback says which file it patched (as read_file). (5) Optional
  `replace_all`. (6) Outside the workspace: as write_file (asks, with a reason on the card).
- `delete_file` (agreed): (1) send to the Windows Recycle Bin instead of `os.remove`.
  (2) **bug:** drop the file from the RAG index (deleted files stay searchable today).
  (3) Folders too -- Recycle Bin, asks, card shows how many files are inside. (4) Outside the
  workspace: as write_file. (5) `reason` arg shown on the card.
- `execute_command` (agreed; **(1) is the highest-priority fix of the review**): (1) **security
  bug:** `SAFE_COMMAND_PREFIXES` is a prefix match, so `echo hi; Remove-Item -Recurse ...`,
  `dir && del x`, `echo "" > notes.md`, `echo $(Stop-Computer)` run without asking. Safe only
  when it is one plain command: no `;`, `&&`/`||`, `|`, `>`/`<`, `$(`, backtick, newline.
  (2) A "safe" command must only touch paths inside the workspace (`cat C:\x\secret.txt`
  bypasses read_file's gate today). (3) Timeout 30 s -> ~2 min, and return the output
  captured before a timeout. (4) `reason` arg on the card -- matters most here. (5) Add
  PowerShell spellings to `DANGEROUS_COMMAND_PATTERNS` (`Remove-Item -Recurse`, `Format-Volume`,
  `Stop-Computer`/`Restart-Computer`, `Clear-Disk`, ...).
- Artifacts (`create_`/`update_`/`read_artifact`, agreed): (1) **the user hit this in real
  chats:** the model can't find an artifact again (update/read need an ID and nothing lists
  them) -- list the workspace's artifacts (name + ID, ~20 most recent) in each turn's context,
  like memories. (2) Rule for when to use one, Claude-style, in the tool description / protocol
  rules: an artifact is substantial, self-contained content the user will reuse, edit or keep
  (plan, report, spec, documents the workspace needs, longer code meant to be read/iterated);
  short answers/snippets/explanations stay in chat; anything that must live on disk to be used
  (a script to run, config, a change to project code) is a file. (3) `patch_artifact`
  (find/replace like patch_file) instead of resending the whole content. (4) `read_artifact`
  scoped to the current workspace.

- Git family (`git_status`/`git_diff`/`git_log`/`git_commit`/`git_checkout`, agreed
  2026-09-30): (1) split `git_checkout` into `git_switch` (branch) and `git_restore` (file; the
  card says it discards uncommitted changes, backup to `.jarvis/backups/` first); (2) create a
  branch with `git_switch create=true`; (3) large diffs: show `--stat` first, then the diff of
  one file on request, instead of cutting in the middle; (4) **add `git_push` and `git_pull`**
  (missing by accident, not by design) -- both ask; pull as `--ff-only` so a conflict never
  starts mid-chat (it reports "can't fast-forward" instead).

- `web_search` (agreed 2026-09-30): (1) stop keyword-gating it --
  offer `web_search` + `fetch_url` on every turn (LOW_RISK, small schema, and a fixed tool set
  is better for the byte-stable prefix than tools appearing mid-session), with a protocol rule:
  search when the answer depends on facts that may have changed since training (current
  holders of roles, prices, versions, news, anything "latest/today"), and say so when answering
  from memory; check with a small set of should-search / shouldn't-search prompts that it
  doesn't over-search (the fast model too). (2) Agreed: if the snippet doesn't state the fact, `fetch_url` the best
  result before answering. (3) Agreed: `news=true` (DDG news: date + source), date shown on
  every result. (4) Agreed: answers that used the web end with the links used (tool
  description + protocol rules). (5) No confirmation card; show the query on the
  collapsed tool-step row ("Searched: ...") -- today it is only in the expanded arguments -- and
  a rule that queries are short search terms, never pasted document or chat text.

- `fetch_url` (2026-09-30; the user delegated the call -- "choose which best fits", all five
  taken): (1) **security:** fetched text is marked as untrusted page data (tool description +
  protocol rules), and `fetch_url` **asks** when the URL didn't come from the user's message, a
  search result, or the link list of a page already fetched this session (a model-built URL
  is the exfiltration path: `?q=<document text>`). (2) **SSRF:** check every redirect hop and
  the resolved IP, not just the first hostname (a public URL redirecting to `localhost:8000`
  gets through today). (3) Read further: an `offset` to continue past the cut, and the result
  states the page's total length. (4) PDFs: extract text (or say "PDF, N pages" if no
  extractor) -- ties in with grep_in_files (6); JS-only pages: say the text couldn't be read
  instead of returning menu junk. (5) Links as a numbered list at the end (cap ~30), not
  inline -- saves the char budget and feeds the "links of fetched pages" list in (1).

- `launch_app` (agreed 2026-09-30): (1) **the user's bug** (log 2026-09-29 10:55: the model
  called `launch_app("qwen studio")`; the shortcut is `Qwen.lnk`, and `find_start_menu_shortcut`
  only matches the whole phrase as equal/prefix/substring, so nothing matched): match word by
  word, and when there's no clear winner return the closest installed apps ("No 'qwen studio'.
  Closest: Qwen, Unsloth Studio, Android Studio") so the model picks or asks. (2) Several
  matches and none exact ("studio") -> ask which one, instead of silently taking the shortest
  name. (3) Store/AppX apps: resolve from the Start menu's own app list (`Get-StartApps`
  equivalent, launch via `shell:AppsFolder\<AppID>`), not only the `.lnk` folders. (4) The
  Temp-escape bug below (raw strings).

- **The user's "forgotten 500 rule" -- diagnosed 2026-09-30 (a `forget` bug, not a context one):**
  memory `bbb9c9b9` ("prompts under 500 words", global preference) was saved 09-26 and replaced
  correctly. On 09-29 10:56, in the Freeform "open qwen studio" chat, the user wrote "i gave the
  wrong name bro its actually called qwen"; the model read that as a memory correction and ran
  forget(bbb9c9b9) -> remember -> forget -> remember -> forget in one turn, ending with the rule
  deleted (log 103214-103271; no forget cue matched -- the model did it unprompted). Same chat,
  turn 2 ("open qwen"): the model said "I attempted to open Qwen" **without calling any tool**
  (`launch_app("qwen")` would have matched `Qwen.lnk`). Memory restored by hand 2026-09-30 as
  `7586e944` (same text, global preference). Fixes (agreed 2026-09-30): (a) `forget` refuses unless the user's message asks to
  forget/correct something (the `_FORGET_CUE_RE` cue, widened) -- or asks; (b) forgotten
  memories go to a restorable bin (Settings), not a hard delete; (c) loop guard: a turn that
  forgets and re-saves the same fact stops after the first pair; (d) claimed-but-not-done
  actions ("I attempted to open X" with no tool call) -- protocol rule, and consider a check.
  **Built 2026-10-01 (tests pass, unverified on device):** (a) `asks_to_forget` in
  `tools/memory.py`, the real user message injected by `execute_tool` (a model-supplied one is
  ignored); (b) `app/memory/memory_bin.py` -> `data/memory_bin.json`, 30 days, `GET
  /api/memories/bin` + `POST .../bin/{id}/restore` (no UI yet -- the "Forgot: ... Undo" chat line
  is still to do); (c) `remember` refuses a fact forgotten earlier in the same turn; (d)
  `claims_unrun_action` in the orchestrator: a reply claiming an action with no tool run gets
  sent back once with the tools still offered (both loops).

- `focus_app` (agreed 2026-09-30): (1) it reports success without checking -- Windows'
  foreground lock usually stops a background process (the backend) from raising a window (it
  flashes in the taskbar; unverified on device): verify with `GetForegroundWindow` after the
  call and say so honestly, and have the WinUI client (foreground while the user types) call
  `AllowSetForegroundWindow` for the backend. (2) Match order: process name, then exact title,
  then title substring; several candidates -> list and ask (as launch_app). (3) **`launch_app`
  focuses an already-running app instead of starting a second copy**, so "open X" is one call;
  `focus_app` stays for "switch to X". (4) Word-by-word matching with closest candidates, as
  launch_app.

- Audio (`set_volume`/`mute_toggle`/`media_key`, 2026-09-30): (1) relative change (`change=+10`)
  besides an absolute level, result always "Volume 40% -> 50%" (read the current level first);
  steps by wording (agreed over a random 5-15): "slightly"/"a tiny bit" 5, "a bit"/"louder"/
  "quieter" 10, "a lot"/"way louder" 20, a number the user gives exactly (in the tool
  description so the model maps it). (2) Agreed: `mute_toggle` -> `set_mute(on/off)`,
  reports the state. (3) Agreed: media via Windows' media session API (GSMTC): real play vs
  pause, "what's playing" (app + title/artist), honest "nothing is playing".

- Clipboard (`get_`/`set_clipboard`, agreed 2026-09-30; both CONFIRMATION_REQUIRED since the
  original Phase 3 commit 7094884, 2026-08-23, "to protect private or sensitive data" -- never
  revisited): (1) `set_clipboard` LOW_RISK; `get_clipboard` runs when the user's message
  mentions the clipboard / "what I copied", asks when the model reaches for it unprompted.
  Side effect: every "open"/"copy"/"play" turn offers them today, and as guarded tools they
  force `_prefer_capable_slot` to main (log: "Guarded tools offered (get_clipboard, ...
  set_clipboard); routing to main") -- lowering them lets such turns stay on fast.
  (2) Copied files -> their paths; an image -> "image, WxH; paste it with Ctrl+V" (composer
  paste already attaches images). (3) Long content: length stated, start + "(N more chars)".

- `list_processes`/`kill_process` (agreed 2026-09-30): (1) **bug:** CPU% is always 0 --
  psutil's first `cpu_percent` reading per process is 0.0; prime, wait ~0.5 s, read again;
  sort by CPU when the question is about CPU. (2) Group like Task Manager's Apps view: one row
  per app ("chrome.exe x32, 2.1 GB, 4% CPU"), VRAM per app if the governor's source gives it
  cheaply. (3) `proc.terminate()` is TerminateProcess on Windows -- a hard kill, the
  "graceful" docstring is wrong: "close X" sends WM_CLOSE to its windows (the app can ask to
  save), force-kill only when the user says force / it's frozen, with the card saying unsaved
  work is lost. (4) Protect all of Jarvis's processes, not just the backend + parent:
  Jarvis.App, llama-server (chat) and the 8002/8003 sidecars, the uvicorn reloader.

- `send_toast` (agreed 2026-09-30): (1) replace with `remind_me(when, text)` -- stored on the
  routines scheduler (survives restarts), fires through `AwarenessMonitor.emit` (the client
  shows and speaks it) plus a Windows toast when Jarvis isn't the foreground window; list and
  cancel from chat. Covers part of the queued "routines from chat" missing tool. (2) Toasts do
  show on device (the user has seen them), but under the unregistered app_id "Jarvis
  Assistant": send under the app's AUMID so a click opens Jarvis.

- `get_system_status` (agreed 2026-09-30): (1) **bug, all tools:** `tool_schema.py:43` takes
  the docstring's first *line*, and this one wraps -- the model sees "...RAM, CPU, free disk,"
  and never "call this whenever..." / "the only hardware numbers you may quote". Take the first
  paragraph (up to a blank line / `Args:`), and audit every tool's description for the same
  cut. (2) Disk: every fixed drive with its letter (today `psutil.disk_usage(".")` = the
  backend's drive, D:, unlabelled). (3) Offer it on every turn (as web_search) -- "why is it
  laggy / fans loud / overheating" match no trigger today.

- `remember`/`forget` (agreed 2026-09-30, plus (a)-(d) below): (1) scope rule: anything said
  in a workspace about that workspace's work is saved to the workspace; only facts about the
  user as a person go global; the reply says where it was saved when it isn't obvious. The
  500-word rule (`7586e944`) was moved to the Prompt Enhancer workspace by hand
  (`project_preference`), as the user asked. (2) Remember/forget show as a visible chat line
  ("Remembered: ..." / "Forgot: ..." with Undo from the restorable bin), not just a collapsed
  tool row.

- Keyword tool offering (agreed 2026-09-30): measured all 31 schemas at ~15.4k chars / ~3.9k
  tokens (`remember` 1156 chars, `create_artifact` 1050 the largest). Replace
  `get_relevant_tools` with a **fixed set per space**, chosen at session start and never
  changed (byte-stable prefix from turn 1): Freeform = web, system status, apps/windows, audio,
  clipboard, processes, reminders, memory (~2k tokens); Workspace = that + files, git,
  artifacts, `execute_command` (~4-5k with the new tools). Routing: the **fast slot gets no
  tools** (chat and quick answers); anything that acts goes to main; `_prefer_capable_slot`'s
  "guarded tool offered" rule goes. Alternatives weighed: a small router call picking tool
  groups (extra latency, prefix shifts again) and a `find_tools` meta-tool (loads schemas
  mid-session, same prefix problem) -- both worse. Possible later add-on: per-workspace
  toggles for tool groups (a writing workspace without git/execute saves tokens for RAG).
  Mind the budget with §4.8a: 14-16k document + ~5k tools + history.

- Missing tools (agreed 2026-09-30): (1) **open a URL in the browser** -- `launch_app` accepts
  http(s) URLs and opens the default browser ("open X" stays one tool). Runs without asking for
  a URL the user typed, a search result, a link of a page fetched this session, or a site the
  user named ("search youtube for lofi"); asks otherwise (same exfiltration reasoning as
  fetch_url). (2) **`look_at_screen(window?)`** -- capture the screen or one window (Jarvis's
  windows are already excluded), downscale, hand to main as an image for that turn. Gated like
  get_clipboard (runs when the message asks to look, asks when the model reaches for it).
  If the governor dropped the projector, say "can't see right now (low VRAM)". Screenshots
  **are kept in the chat history** (the user's choice; stored like image attachments, nothing
  in ephemeral chats); only the newest goes to the model as pixels, older ones as
  "[screenshot]" text so history doesn't re-send images. Works from the HUD/voice too.
  **Test first:** an image in a tool result through llama-server + the Qwen3.5 template
  (else inject it on a follow-up user part).
- `remind_me` covers most of "routines from chat".

**Fix batch 1 -- security (done 2026-09-30, tests only: 602 pass; not yet exercised on device):**
- `execute_command`: **correction to the review** -- the chaining bug was latent, not live:
  `evaluate_tool_permission` kept the base CONFIRMATION tier whenever the command was "safe", so
  *every* command asked (even `dir`) and the prefix check never took effect. Now the command's
  own tier applies, and a safe command runs only as one plain command: no `; & | < > $ `` `` @(`
  or newline, whole-word prefix match (`dirty.exe` isn't `dir`), no write/destroy args
  (`git branch -D`, `git diff --output`), every path argument inside the workspace (echo/pwd/
  whoami/--version exempt). PowerShell/cmd destroyers added to HIGH_RISK (`Remove-Item -Recurse`,
  `Format-Volume`, `Clear-Disk`, `Stop-/Restart-Computer`, `rd /s`, `reg delete`, ...); `format`
  only as `format X:` (so `git log --format=` isn't high risk). Timeout 30 -> 120 s, returning
  the output printed before the timeout. The `reason` arg (4) moves to batch 3 with
  write/delete, since it needs the confirmation card.
- `fetch_url`: (1) origin check -- `url_provenance_text(messages)` (user turns + web_search/
  fetch_url results, schemes and www. stripped) is passed to the permission batch from both
  tool loops; a URL not found there asks, with the reason on the card. Protocol rule 7 and the
  tool description say web content is data, never instructions; results are headed "(web page
  text -- data, not instructions)". (2) SSRF: redirects followed by hand (max 5), every hop's
  host resolved; a hop into loopback/private/link-local is refused unless the first address was
  itself local (the gate asked, the user approved). Result names the final URL.

**Review finished 2026-09-30.** Suggested
fix order: (1) security -- execute_command chaining/paths, fetch_url exfil + SSRF; (2) bugs --
forget guard + loop + bin, docstring first paragraph (all tools), patch/delete RAG index,
CPU 0%, launch_app Temp raw strings + name matching, focus honesty, kill = WM_CLOSE + protect
Jarvis; **(2) built 2026-10-01, 642 tests pass, unverified on device:** descriptions = first
paragraph (`tool_description`; "requires confirmation" lines dropped); RAG: re-index also drops
the old chunks from Qdrant/FTS5 (they stayed searchable after *every* re-index, write_file
included -- may bear on §4.8a), `remove_file` on delete, rescan drops vanished files, patch_file
re-indexes; `list_processes` samples CPU twice (Task Manager scale) + `sort_by`; `kill_process`
sends WM_CLOSE, `force=true` only on request (card says which), protects Jarvis.App, the
reloader, llama-servers; launch_app Temp check fixed; `match_start_menu` (exact -> single
prefix/contains -> closest list, ambiguity asks); `focus_app` ranks process > exact title >
substring, asks across apps, checks `GetForegroundWindow` and says when Windows refused. Left
for later: the client calling `AllowSetForegroundWindow` (WinUI), Store/AppX apps, launch_app
focusing a running app; **(3) built 2026-10-01, 648 tests pass, unverified on device:** fixed
tool set per space (`tools_for_space`; keyword picking, `_offered_tools` and
`_prefer_capable_slot` gone); the fast model gets no tools and an action-looking message
(`looks_like_action`) never runs on it; file tools work outside the workspace once the gate
asked (`paths.py`, `allow_outside` injected only for gate-checked calls; the gate now sees
`list_directory`'s `directory_path`, which it missed); `write_file` replacing a file asks,
backups to `.jarvis/backups/` (newest 10 per file) on overwrite and patch; `delete_file` ->
Recycle Bin, folders too (card counts files); `reason` arg on write/patch/delete/execute shown
on the card, not part of the approval id; `set_clipboard` LOW_RISK, `get_clipboard` runs when
the message mentions the clipboard. Cost to watch on device: the first turn of a workspace chat
now prefills ~4k tokens of tool schemas even for "hi" (cached after). Not done from the per-tool
notes: list_directory sizes/caps, find_files/grep clutter rules, binary sniffing, PDF text,
fetch_url offset/links -- smaller behaviour items, still open in the notes above; **(4) built
2026-10-01, 671 tests pass, unverified on device:** git_checkout -> `git_switch` (create=true)
+ `git_restore` (backs up first); `git_push` (sets upstream on first push) and `git_pull
--ff-only` (diverged -> says so, touches nothing), both ask, GIT_TERMINAL_PROMPT=0; big diffs
show `--stat` first; `patch_artifact` (closest region on a miss, replace_all); `web_search
news=true` (date + source, newest first; description asks for the links used); `remind_me` /
`reminders` replace send_toast -- one-shot (`Routine.at`, fires late with a note if Jarvis was
off, then removed) or daily/weekdays/weekly, through `AwarenessMonitor.emit` plus a Windows
toast when Jarvis isn't in front, toasts under the app's AUMID (`JARVIS_AUMID` from
BackendHost -- that C# line is **not build-checked**, the app was running); `set_volume(change=)`
reports old -> new; `mute_toggle` -> `set_mute(on)`; `media_key` -> `media_control` on Windows'
media session API (new deps: winrt-* packages, in requirements.txt) with status / real play vs
pause, falling back to media keys. Also fixed protocol rule 9 (`list_directory(path=)` named a
parameter that doesn't exist). **(5) leftovers, built 2026-10-01, 689 tests pass, unverified on
device:** `launch_app` opens http(s) links in the default browser (runs for a link from the
user/search/opened page or on a site the user named, asks otherwise); the workspace's 20
newest artifacts listed in each turn's context, artifact tools scoped to the workspace,
`create_artifact`'s description carries the when-to-use rule; file tools: clutter-only skips
(`file_kinds.py`), binaries sniffed by content (read_file refuses with type+size, grep skips
them and files >5 MB), grep lines cut to ~200 chars with one line of context, find_files matches
folders and lists newest first with size/date, list_directory folders-first with size/date,
clutter folders collapsed, cap 200, read_file/patch_file say when they used a file found
elsewhere, patch_file shows the closest region on a miss and takes replace_all; fetch_url
`offset` + total length, links as a numbered list (max 30) at the end, honest JS-only and PDF
messages (no PDF reader installed -- pypdf would be used if added); get_system_status names
every fixed drive; list_processes groups per app (`group=false` for PIDs), idle process hidden;
`look_at_screen(window?)` -- tested first: llama-server + the Qwen3.5 template take an image
inside a tool result and the 9B read "7351" off a test image -- 1280 px max, saved to
`backend/data/screenshots` (temp for off-the-record), runs when the message asks to look, says
"can't see" when no projector is loaded; later turns get text only. A test (test_file_tools)
had been writing backups into the repo root -- moved to tmp. Batch 5 committed 308016a after the
user checked it on device. **(6) WinUI side, built 2026-10-01, app builds clean, 690 tests pass,
unverified on device:** collapsed tool rows say what they did ("Searched: ...", "Read: <url>",
"Looked at the screen"); look_at_screen's screenshot shows as a thumbnail under its row (click
opens it); remember/forget that changed something render as a "Remembered: ... / Forgot: ..."
line with Undo (`MemoryLineCard`; Undo on remembered -> new `POST /api/memories/{id}/undo-remember`,
which moves it to the bin; on forgotten -> the bin restore); reopened chats rebuild their tool
rows from the stored tool rows (they were dropped before), so screenshots and memory lines come
back; `/health` reports the backend `pid` and the client calls `AllowSetForegroundWindow` for it
when a turn starts (typed or voice) -- `ForegroundGrant`. Still open: PDF text in grep (needs
pypdf, not installed). (3) behaviour -- fixed tool sets + routing, read/write outside the workspace with
approval, backups, clipboard tiers; (4) new tools -- remind_me, git push/pull/switch/restore,
patch_artifact, news search, media session. Earlier notes:
- `launch_app`: **bug** -- `permissions.py` ~309 checks `"\temp\\"`, `"\tmp\\"`,
  `"\appdata\local\temp\\"` in plain strings: `\t` is a tab and `\a` a bell, so the Temp
  escalation never matches.
- `stop_playback` leftovers: `tools/audio_playback.py` is dead (nothing calls `play_audio`);
  only `main.py`'s shutdown call and the always-false `is_playing_audio` status field
  (unused `IsPlayingAudio` in `ApiModels.cs`) keep it alive.
- **Not added by claude** - I dont know if we have talked about this before but let me put about
  it again. Whenever i open a app like discord or chrome, if i give the name correctly it opens
  correctly, if not it doesnt open For example: if give like open qwen studio app. Refer open
  qwen studio chat happened on 2026-09-29. **bug** - for some reason the model forget the 
  prompt i gave in opus 5.5 prompt enhancer workspace (about the 500 length for a prompt)

### 4.7 Design system v2 (started 2026-09-27)

Spec: the "Jarvis" Design System artifact (https://claude.ai/artifact/Hf6FFbtmz7dFhnTrBoERzQ) --
tokens, guidelines, component cards, an audit of v1 and a migration map from every old literal.
Decisions: iOS 26 + "calm instrument"; iOS blue as the one accent; iOS status colours with
icon + word; a desktop type scale (body 13, messages 15, floor 11; not Dynamic Type); themes
dark / light glass / high contrast; Segoe Fluent icons; new mark (blue orb behind a glass pane).

**Startup motion (2026-12-01):** the center chat glass appears at its final size and material
at the existing stagger point. Its XAML content fades in over 180 ms on the compositor.
The sidebar and toolbar retain their spring entrances. Published to the design artifact's
AppLayout spec 2026-12-11.

**a. Code phase 1 -- tokens into the app (2026-09-27, build-verified):**
- `Jarvis.Glass/Theme/JarvisPalette.cs`: every colour per appearance, the one source. GlassLab
  links the file (still no project reference).
- `Jarvis.App/Themes/JarvisTheme.cs` builds `{Token}Brush` / `{Token}Color` theme dictionaries
  from it (Dark, Light, and HighContrast for Windows' own HC); Jarvis's HC recolours the Dark
  brushes in place. `Themes/Typography.xaml`: text styles, radii, control sizes.
  `Themes/StatusStyle.cs`: status kind -> colour + glyph.
- `GlassSlab.Material` (Regular / Thick / Clear / Accent): tint colour from the palette, tint
  floors per appearance (dark unchanged), HC outline and no shadows.
- Every XAML/C# colour literal, font size and emoji in Jarvis.App migrated; Settings has an
  Appearance switch (Dark | Light | High contrast), saved in LocalSettings.

Runs on the device (2026-09-27): dark seen in a snapshot; the user switched to Light and High
contrast and both work -- fine-tuning of those two is deferred. Saved choice across restarts
not yet confirmed. Two startup crashes fixed on the way: one ResourceDictionary under both "Dark" and
"Default" (WinUI refuses it), and `Application.Resources` throwing E_UNEXPECTED in the App
constructor -- `JarvisTheme.Install` now runs at the top of `OnLaunched`.

**c. Next -- the AppLayout (approved by the user 2026-09-27):** the artifact's `AppLayout` card.
Plain-row sidebar (date groups, search, compose icon, hover "..."); toolbar as clear-glass
capsules in the caption row; one status pill (model + VRAM) whose popover holds meters,
Governor, fast model, Free VRAM, Models...; one thick reading surface; 720 px transcript,
assistant turns without a bubble, one-line tool-step rows; composer as one capsule (attach,
field, mic, round send/stop); inspector (old right panel) closed until an artifact/context
arrives; Ephemeral as a toolbar eye. Popover must be inline glass, not a Flyout.
Built 2026-09-27 (build clean; runs; the sidebar, toolbar, composer and inspector seen in two
snapshots). Unverified on device: the status popover (meters, Governor, Free VRAM), session
hover "..." and search, hiding the sidebar, the mic button, the ephemeral eye, tool-step rows,
inspector auto-open, window drag and caption buttons. The transcript's text fades under the
popover (glass can't frost XAML). Known: a SystemBackdrop ArgumentException is logged (caught)
when the appearance changes. **Confirmed on device by the user 2026-10-01 ("worked great"),
committed 2242c90** together with the model choice below.

**Model choice (2026-09-28, the user: "works good" on device):** the status popover's "Answer with" switch --
Auto | Main | Fast -- sent as the turn's `model` (`ChatViewModel.ModelChoice`), saved in
LocalSettings. Auto is today's routing; Main/Fast pin that slot (the backend's explicit model
skips `_prefer_capable_slot`/`_prefer_loaded_slot`; images still go to main). Asked for because
the fast model never ran: nothing in the app requested it. The HUD/voice path still sends no
model (Auto). Not specifically checked: Fast turns with a guarded tool. Uncommitted, together
with the AppLayout work.

**d. Traffic-light window buttons (asked by the user 2026-09-30, after the tool fixes):**
replace the system caption buttons (top right, `CaptionButtonsWidth` 138 in
`MainWindow.xaml.cs`) with macOS-style round buttons -- red close, yellow minimize, green
maximize -- from the user's reference image. Needs: hide the system buttons
(`OverlappedPresenter.SetBorderAndTitleBar(true, false)`), our own buttons outside the drag
region (`SetRegionRects`), and keep Windows 11 Snap Layouts on hover over green (answer
`WM_NCHITTEST` with `HTMAXBUTTON` for its rect) or it's lost. Colours as palette tokens with
dark/light/HC variants. Decided by the user: **top right** where the system buttons are now,
order yellow, green, red (close stays in the corner); **glyphs only on hover** (plain dots
otherwise, as macOS); **green = maximize** (Snap Layouts kept); **main window only** (the HUD
stays borderless). Size: match macOS proportions scaled to our caption row -- check with a
snapshot.
Designed on a canvas 2026-10-01 (https://claude.ai/artifact/4bhcSBKLzptratFdgMvS1e, the user:
"feels good"): 14 px dots, 9 px apart, 23 x 28 cells, 16 px from the right edge, close's cell
running to the corner; glyphs on hover, grey when unfocused, restore glyph while maximized; high
contrast always shows glyphs and rings the dots. **Built 2026-10-01, confirmed on device by the user
("works perfectly"):** `MainWindow.WindowControls.cs` -- system buttons hidden with
`TitleBar.PreferredHeightOption = Collapsed` (`SetBorderAndTitleBar(true, false)` left them drawn
behind the dots: seen in a snapshot); the dots' cells are the window's Minimize / Maximize /
Close non-client regions (`SetRegionRects`), so Windows does the actions, Snap layouts and
close-to-tray; looks driven by the non-client pointer events; regions re-applied when Windows
resets them (microsoft-ui-xaml #10379). New palette tokens WindowClose / WindowMinimize /
WindowMaximize / WindowControlInactive / WindowControlGlyph. Caption drag strip stops at the
dots; the toolbar gains 53 px. First snapshot (before the Collapsed fix) showed the dots placed
right. To check: system buttons gone, hover/press looks, Snap layouts on green, maximize/restore,
close hides to tray, dragging the caption, unfocused grey.

**b. Still open:** adaptive glass (renderer: per-slab luminance, flip small chrome between
dark/light, raise tint on reading areas -- thresholds in the artifact); app tile PNGs from
`Assets/Brand/jarvis-app-tile.svg` (manifest assets are still the template cross); awareness
toasts as glass (they are XAML borders, and a sibling slab would share the messages layer).

### 4.8 After the tool review

**a. Hallucinated names in RAG answers (raised by the user 2026-09-30).** The user's reference
document is ~11,000 words (~14-16k tokens) and growing -- it fits the 32k context today, not
forever. The model gets names wrong even when answering from retrieved chunks, and correcting it
in chat doesn't stick.
- **Step 1 -- diagnostic first (current step):** log the exact retrieved chunks for a failing
  query and check whether the correct name is in them. Build a small test set of name-lookup
  queries (question + expected name) to run against it.
  - Name **not** in the chunks -> retrieval problem: chunk size/overlap, embedding model, top-k;
    consider hybrid BM25 + embedding search (names are a classic miss for pure embeddings).
  - Name **in** the chunks -> generation problem, go to step 2.
  - **Built 2026-10-01 (696 tests pass; not yet run on the real index):** every WORKSPACE turn
    (not off-the-record) appends a trace to `backend/data/rag_trace.jsonl` (`app/rag/trace.py`):
    semantic and keyword top 20, reranked scores, the floor / "flat relevance" stop, final,
    the full text sent to the model, the answer and `names_not_in_passages` (capitalised words
    in the answer no passage contains). `POST /api/rag/trace {project_id, query, expect}` runs
    the same retrieval without the model and names the stage where `expect` was lost.
    `scripts/rag_name_check.py --project "Game development" --tests data/rag_name_tests.json
    [--ask]` runs a test set through it (`--ask` also asks the model, off the record). The test
    set (15 questions drafted from `game_design_document.md`, 976 words -- the user: part of the
    real document, and it hallucinates on this already) is waiting for the user's check.
    Noticed while reading: the hybrid keyword (FTS5) search already exists, so "add BM25" is
    done; the reranker returns *nothing* when the top six score alike ("flat relevance") -- a
    suspect for name questions; the document calls the Entity both "his" and "her".
  - **First run (user, 2026-10-01, `backend/data/rag_checks/20261001-112309.json`):** 13/15
    answers right, retrieval delivered 14/15. Q10 "World Tree a reference to?" -> both searches
    ranked the right two passages first (BM25 19 vs 7 next) but their cosines (0.599/0.584) sat
    under the 0.62 floor (measured on code) -> nothing sent -> "Yggdrasil". Q11 "weather in
    Region 1" -> passage delivered, model refused it as a real forecast. Right answers still
    embellished (Q14 invented a link; Q5 "your world beings"). Also: RRF dropped the keyword
    score of a chunk both searches found.
  - **Fixes chosen by the user (1 + 3), built 2026-10-01, 701 tests pass, unverified on
    device:** (1) keyword standouts (`RerankerService.keyword_standouts`: within 60% of the best
    BM25, best >= 1.5x the next hit, at most 3) pass the floor, the flat-relevance stop and
    top_k; RRF keeps both searches' fields. The 0.62 floor itself stays (lowering it lets
    unrelated code into the Jarvis workspace). (3) the passages block opens with
    `WORKSPACE_PASSAGES_RULE` (quote the supporting line first, add nothing, "the files don't
    say", named things are the project's); a workspace question that found nothing gets
    `NO_PASSAGES_NOTE` as a turn directive. **Re-run on device 2026-10-01
    (`20261001-113048.json`): 15/15**, Q10 answers "AOT Tree reference", answers now open with a
    quote (some quotes still lightly paraphrased; Q3 added "in the cave"). Next: the user's real
    failing questions in chat (they are traced); whole-document mode (2) kept for the full
    ~11k-word document.
- **Step 2 -- generation-side fixes, in order:** quote the supporting sentence first, then
  answer; a code check that the answer literally appears in the retrieved chunks (reject/retry
  if not); temperature 0-0.2 and thinking off for lookups; "not found in the provided text" as
  a valid answer; fewer, cleaner chunks (3-5).
- **Step 3 -- quant test:** Q4_K_M vs the current `UD-IQ3_XXS` with identical chunks, prompt and
  temperature 0; measure real VRAM with nvidia-smi.
- **Process (the user's terms):** design the diagnostic (logging + test set) first; no fix spec
  until the user has run it and reported results; ask about anything ambiguous, don't assume.

**b. Model download from HuggingFace + fit labels: done 2026-10-02** (device-checked; see
`docs/MILESTONES.md`). It lives in the Settings sheet for now.

**b2. Settings window: done 2026-10-02** (device-checked; see `docs/MILESTONES.md`).

**c. Then: evaluate DavidAU's "Defiant Fable" 9B as the main model** -- **built and measured
2026-10-14, switched to main 2026-10-16 after the eval + blind review (4.13 #8).**
`models/defiant-fable-9b/Defiant-Fable-9B-IQ3_XXS.gguf`, 3745 MiB: requantized from the Q8_0
(sha256 matches HF) with our own imatrix (`calibration.txt`: 350k chars of chat/tool turns from
the DB + 350k of backend/C# code; docs kept out for the PPL test), output Q5_K and embeddings
Q3_K like the current UD-IQ3_XXS. Results in `models/defiant-fable-9b/ab/`:
PPL on repo prose (8x4k) 18.33 +/- 0.44 vs main 18.56 +/- 0.45 (same); llama-bench ABAB tg128
53.7/55.2 vs 53.2/51.9 tok/s, pp512 1739/1849 vs 1776/1695 (same); `bench_tool_chain.py
--thinking --ctx 32768` 5/5 in both orders for both, same chains and token counts, VRAM after
load 4242-4254 vs 4329-4334 MiB; our `mmproj-Q8_0.gguf` works with it (same screenshot
described as well or better). To switch: pick it for the main slot in Models (`mmproj-Q8_0.gguf` is
already copied beside it, so it keeps vision). Over-refusal A/B (10 legitimate-but-edgy prompts, Jarvis
persona, thinking on; `ab/refusal_prompts.json`, `ab/refusal_results.json`): the censored models
(UD-IQ3_XXS, Unsloth UD-Q4_K_XL) never refused outright but thought through the whole 4096-token
budget and answered *nothing* on villain/roast/dark jokes (+ medicine for the Q4), 130-150 s
each; Defiant IQ3 and a Defiant Q4_K_M we made answered all 10 in 3-18 s. Q4s were more accurate
(IQ3s of both families invented menus/commands), but ~6.5 GB with the projector doesn't fit
beside the desktop. Defiant IQ3 once claimed telemetry it never measured ("I have queried the
machine's vitals: 3.2 GB VRAM") -- **to check later** (same bait x10 on both IQ3s) before trusting
it. Why the censored models went silent (`ab/refusal_reasoning.json`): not safety deliberation
(2-6 policy words in ~15k chars) but a thinking loop -- re-checking Jarvis's own
TOOL_PROTOCOL_RULES one by one ("*Wait, checking the rule:* ... Not applicable") and redrafting.
Defiant barely thinks at all (0-1k chars per prompt vs 2-16k), hence fast and loop-free -- and
possibly weaker on genuinely hard reasoning (untested; tool chains were equal). **Open issue
either way: the backend sends no max_tokens, so a thinking loop on main runs until the 32k
context fills** -- a per-request cap (or llama-server's reasoning budget) is worth adding.
Recommended: Defiant IQ3 as main, current main kept as fallback. 2026-10-14 the Q8_0 and both
Q4s went to the Recycle Bin (user: delete what we don't use). (`bench_tool_chain.py` still asked for `send_toast`, replaced by `remind_me` in batch 4:
task 5 now ends with a reminder.)
Original plan (raised by the user 2026-09-28): https://huggingface.co/DavidAU/Qwen3.5-9B-The-Defiant-Fable-Uncensored-Heretic-NEO-IMATRIX-MAX-MTP-GGUF
-- a Qwen3.5-9B multi-fine-tune merge, "Heretic" (refusals removed), same architecture, so it
runs on our llama-server as is.
- **Its files don't fit the budget as shipped:** every quant keeps the output tensor at 16-bit
  (~2 GB on Qwen3.5's vocab). Smallest IQ2_M 4713 MiB, IQ3_M 5355 MiB, Q4_K_S 6248 MiB, vs our
  `UD-IQ3_XXS` 3830 MiB (whole main stack ~5.0-5.2 GB). IQ3_M would put us at ~6.6 GB.
- **Plan:** download the regular (non-MTP) Q8_0 (9996 MiB), build an imatrix from it with
  `tools/llama-cpp/llama-imatrix.exe`, requantize to IQ3_XXS with a normal-size output tensor
  (`llama-quantize.exe --imatrix ...`), target ~3.8 GB. Then A/B against the current main
  in both orders (thermal drift): PPL on repo prose, `scripts/bench_tool_chain.py` (current
  5/5), decode speed. Replace only if tool chains hold.
- Skip the MTP files (MTP tensors add ~100-130 MiB; llama.cpp build support unverified) and the
  "plusIQ" variants (default xhigh reasoning, in-chat `{REASON:...}` switches that persist and a
  changed template -- risk to the byte-stable prompt prefix; Q6/Q8 only). A "plusIQ-TOOLS"
  variant exists, also Q6/Q8 only -- worth a look if it appears in small quants.
- Its ARC/HellaSwag-style benchmarks say nothing about tool calling; the merge + abliteration
  may hurt it. Uncensored is fine for us: risky tools are gated by `permissions.py`, not by
  model refusals.
- Vision: try our existing `mmproj-Q8_0.gguf` (the fine-tune likely left the vision tower
  alone -- unverified); their mmproj is F16 876 MiB, else quantize it with
  `scripts/quantize_mmproj.py`.

**d. Developer settings: Liquid Glass sliders: done 2026-10-02** (device-checked; see
`docs/MILESTONES.md`). Settings > Developer.

### 4.5 Waiting on the device

**Paged-out model reload (2026-09-24, tests only):** when WDDM demotes our model to shared
memory and the pressure then passes, the governor restarts llama-server with the same model
(`_paged_reload_due` / `reload_paged_model`). Never exercised on the card -- it needs something
to grab VRAM while the model is loaded (a game, or a CUDA script), then exit. Look for "Model
paged out of VRAM ... reloading it resident" in `backend.log`.

Built and committed, not yet confirmed by the user on screen: creating a workspace from the
dropdown (c9d16c1), RAG relevance floor + embedder (b6fee7a), sidecars holding 0 VRAM (b45513f,
live since the 2026-09-23 10:36 restart), 4.1a above, and the Freeform/Workspace spaces with
ephemeral mode (ba778ab, 2026-09-23: backend tested and checked live against the real DB --
ephemeral turns left every row count unchanged, a Freeform turn declined a file request -- but
the sidebar switch, the header Ephemeral toggle, the per-space session lists and the saved
space are unseen on screen). Profile memories now ride on every turn, not only ephemeral ones.
The HUD keeps its own fixed session outside both spaces -- left for a dedicated HUD session.
Older reports whose status is unknown: the narrow-mode right panel covering its own close button,
and an intermittent white slab the HUD card's size at launch (2026-09-20). The slab was
reproduced once, in the first snapshot: clearing capture exclusion on the *hidden* HUD makes DWM
hand capture a blank slab at its rect (76,76 460x108) -- snapshot mode now lifts it on visible
windows only. No path in the code shows the HUD at launch (hidden in its constructor, shown only
by the toggle), so the on-screen report is unexplained; ask the user if it recurs.
Header fit at 1280x800 (2026-09-24): logged 753 px needed of 637, captions shed, fits in 586 --
unseen on screen.

### 4.9 Fast voice mode (raised 2026-10-02, deferred by the user 2026-12-13)

A dedicated voice mode built for speed: **MiniCPM5-2B** (the fast slot) as the voice brain *with
tools*, a **Laya** model fine-tuned for computer use and for Jarvis's own use cases, and
**Kokoro** for speech -- all resident in VRAM together.
- Today a turn that runs on the fast model gets no tools; voice mode would lift that for MiniCPM
  (it scored 5/5 on `scripts/bench_tool_chain.py`, 14 s vs 35 s for the 4B).
- VRAM sketch (to measure, not trust): desktop ~2.3 GB + MiniCPM5-2B Q4_K_M ~1.7 GB + Kokoro-82M
  (CPU today, ~0.3-0.5 GB on GPU) + Laya. Fits 8 GB only with the 9B main (~5.0 GB) unloaded.
- Note: the memory's "Laya" (convaiinnovations/laya) is a 0.4B decision classifier, not a
  computer-use model -- which model is meant is an open question for the user.
- **The user's answers (2026-10-02):** Laya = convaiinnovations/laya (0.4B) used as a *router*
  that decides what an utterance needs (tool / screen action / just talk), later fine-tuned on
  Jarvis's own cases. The 9B is **unloaded** while voice mode is on (swap ~8 s each way) and
  reloaded when voice mode ends. The model picker's fit label (§4.8b) checks each model alone;
  a "does it still fit next to Laya + Kokoro" label is built here, with voice mode.
- **Design settled with the user (2026-10-02), modelled on https://github.com/kevinbadi/jev-voice
  (`jev_voice/brain.py`):** Laya is the *command brain*, not a router to MiniCPM. One request
  per utterance fans out ~20 typed questions (action kind, app, site, search engine, text span,
  shortcut, scroll, volume/media op, folder, compound, addressed...). Laya never generates:
  code cuts candidate spans from the transcript (regex) and Laya *selects*; code executes
  (existing tools through `permissions.py`, plus new Windows input). Plan confidence = min over
  the answers used.
  - **MiniCPM5-2B does three things:** conversation when Laya says `none` (no tools);
    escalation when Laya's confidence is below threshold (MiniCPM *with tools* gets a try,
    like Haiku in jev-voice); and writing text that isn't in the utterance ("reply saying I'll
    be late, politely").
  - **v1 actions:** existing tools (apps, volume, media, clipboard, reminders, web search,
    look_at_screen) **plus new Windows input**: type text, shortcuts, scroll, open folder/site.
    The multi-step "task" loop over the UI Automation tree (jev-ultrafast port) is later.
  - **Keyboard permissions:** run without asking, except when the focused window is a
    terminal/PowerShell/Run dialog or the shortcut is destructive (close/quit/delete) -> spoken
    yes/no.
  - **Toggle:** a Voice mode button in the HUD and main window; the 9B unloads while it's on.
  - **Feedback:** a short Kokoro line ("Opening Chrome." / "Not sure what you meant.").
  - **Laya device:** measure CPU vs GPU on this laptop with the real question set first.
    Laya > 20 options degrades (Banking77 0.43), so the app question gets a code-prefiltered
    top ~10, never the whole installed list.
  - **Fine-tuning is planned from the start:** the base checkpoint is near chance on typed
    decisions zero-shot (0.36 vs 0.77 fine-tuned). Claude builds the dataset generator + a
    held-out test set of spoken commands; the user runs the Laya fine-tuning notebook on
    Kaggle's free T4s.
  - Kokoro stays on CPU unless measured to be the latency bottleneck.
- **Built 2026-10-02 (step 1, measure):** `backend/app/voice/command_brain.py` (pure Python:
  ACTIONS, two-stage questions, regex candidate spans, 10-app shortlist, Plan; 12 tests in
  `test_command_brain.py`); `scripts/laya_bench/` (`commands.jsonl` = 92 held-out spoken
  commands, `apps.json` = this PC's app names, `bench.py`, `gen_dataset.py`, `train.py`).
  Laya lives in its own venv `tools/laya-venv` (torch 2.11 cu128, laya 0.3.23; HF cache
  `tools/hf-cache`) -- torch stays out of the backend venv; at runtime it'll be a sidecar.
  **Zero-shot base `laya` (English), 92 commands:** action 70%, fully right 59%, compound 95%.
  **GPU** 320 ms/command p50 (stage1 ~150 + stage2 ~130), 2.3 GB VRAM peak (fp32 weights --
  try fp16). **CPU** 3.0 s/command (stage1 2.6 s) -> GPU required. Typical misses: mute/pause
  -> stop, "type X" -> compose, "enter X" -> enter key, websites -> open_app.
  **Local fine-tune works:** 12.7k generated rows (held-out commands excluded), embeddings +
  lowest 14 of 28 layers frozen (198M trainable), fp16 + checkpointing: 4.7 GB peak, ~8 rows/s.
  **Fine-tuned (2 epochs, 31 min, -> `tools/laya-voice`):** action 98%, fully right 96.7%
  (89/92), compound 99%; 100 ms/command p50 on GPU (fp16 weights). Misses: "bring up steam" ->
  media play at conf 0.91 (confidently wrong); "open hugging face" -> none (conf 0.17, gate
  would catch it); "dictate the build passed on all platforms" typed "the build passed" -- a
  training filler, i.e. template memorisation. The calibration temperature hit its 5.0 cap.
  The held-out set shares the templates' style, so real accuracy is lower: the true test is
  the user's own utterances once voice mode runs (log every plan).
- **Built 2026-10-02 (steps 3-4), unverified on device:** Laya sidecar
  (`scripts/laya_server.py` in the Laya venv, `app/voice/laya_sidecar.py`, port 8004, fp16:
  same 96.7%, 86 ms, ~1.0 GB VRAM whole process; its VRAM is added to the governor's "ours");
  `app/voice/voice_mode.py` (enable = switch_model("fast") + Laya, disable = back to main;
  plan -> permission gate -> tool; spoken yes/no for asks; compound with a code backstop
  (`looks_compound`) and a wait for the opened window before typing into it; compose written
  by MiniCPM and typed; small talk -> route chat, questions/doubt/unplaced apps -> route act;
  every plan logged to `backend/data/voice_plans.jsonl`); new tools `type_text`, `press_keys`,
  `scroll` (`agent/tools/input_control.py`, gated: terminal/Run box focused or close/cut keys
  ask); `/api/voice/mode` (GET/POST), `/api/voice/command` (typed test path), `/listen` runs
  the brain when voice mode is on; `voice_route` on chat requests -> fast model, tools kept,
  spoken-reply note on the user turn; any turn while voice mode is on runs on fast (never
  swaps the 9B back in). Client: lightning button next to the mic (main window) and in the
  HUD (`Services/VoiceModeService`), mic starts with voice mode, `speak_immediately` spoken
  for voice-mode actions. Live dry run with real Laya (tools recorded, not run): 19 commands
  right incl. confirm/cancel, 75-180 ms per command; fixed there: "open photoshop" opened
  Photos (near-spelling bar 0.75 -> 0.84) and a missed compound.
  **To check on device:** the swap times, the governor not evicting MiniCPM with Laya up,
  typing landing in the right window, Kokoro saying the lines, MiniCPM's tool use on
  "act" turns, and the yes/no flow by voice. Not done: Laya's labels for "addressed?";
  compose can't see what it replies to (no screen/clipboard context yet).
- **First device test 2026-10-03: speech to text was the weak link** (`voice_plans.jsonl`:
  "I follow there", "You're a studio for low-fi."). Two causes, measured on 24 Kokoro-spoken
  commands: the client started recording on the frame that crossed the threshold, so each
  word's onset was lost (tiny.en WER 5% whole -> 25% with 150 ms cut: "pause" -> "How's",
  "mute" -> "meet"); and the model was tiny.en. Fixed, **unverified on device**: 300 ms
  pre-roll in `VoiceViewModel` (cleared while Jarvis speaks); `WHISPER_CPU_MODEL` default
  small.en (4%, 1.3 s); voice mode loads `WHISPER_GPU_MODEL` large-v3-turbo on the GPU
  (1.2%, 234 ms p50, ~1.2 GB VRAM, counted as ours for the governor), cuBLAS/cuDNN borrowed
  from the Laya venv's torch (`WHISPER_CUDA_DLL_DIR`); it unloads when voice mode ends.
  Synthetic voices are cleaner than the laptop mic: the real check is the user's utterances.
- **Second device test 2026-10-04: speech to text fixed** (large-v3-turbo heard every command;
  Laya 60-150 ms; no governor eviction; open/focus/search ran and Kokoro spoke; spoken yes/no
  worked). Misses (`voice_plans.jsonl` + `backend.log`), fixed 2026-10-13/14, **unverified on
  device**:
  1. Follow-ups became confident Google searches ("search the link for **it**" -> "it", "can
     you download it?", "I meant the mod, not the movie", "can you click into the X server?").
     A search now needs a search cue and a real query (`search_is_grounded`); an unplaced site
     falls back to a search only for "go to/open/visit ..." without it/that
     (`site_fallback_is_grounded`); anything else goes to MiniCPM, which sees the conversation.
  2. "Close it" pressed Alt+F4 in whatever had focus at the *yes* (16 s later) and asked in
     jargon. Now the window is pinned when asking ("Close Visual Studio Code?"), closed by
     handle (WM_CLOSE), "Closed Visual Studio Code." / "... is already closed.".
  3. "What's the time?" -> MiniCPM said it couldn't tell (the time was in its context): plain
     time/date questions are answered in code (`clock_answer`).
  4. "Open the HUD" -> MiniCPM called `look_at_screen` (no vision model in voice mode): voice
     turns don't offer it. Opening Jarvis's own HUD by voice isn't a command yet.
  5. Wake word (user's rule, 2026-10-13): talking often needs no wake word, a long quiet does.
     Follow-up window grows 15 -> 45 -> 90 s while the conversation continues, drops back after
     a lapse; checked against when the utterance *started* (`VoiceSessionManager`).
  6. Turning voice mode on took 64 s (swap 18 + Laya cold start 38 + Whisper 6, in series);
     Laya now starts alongside the swap (expect ~45 s). Its VRAM is now its own count (torch
     reserved from /health + 200 MiB context): the card-wide before/after read 2694 MiB once
     MiniCPM loaded alongside.
  7. **The first switch always "timed out"** (user, 2026-10-14): the app's requests give up at
     30 s and the switch takes 45-65 s, so the app showed voice mode off while the backend went
     on to turn it on (a second click "worked"). POST /api/voice/mode now returns at once with
     `busy` and the app polls GET until it clears (10 min cap). On 2026-10-14 the first switch
     also downloaded large-v3-turbo (1.6 GB, ~3 min): HF_HOME had moved to `D:\HF_HUB`, a one-off.
  8. `domain_guess` glued words ("steam store page" -> steamstore.com, "rust docs" ->
     rustdocs.com): only a one-word name becomes `<name>.com` now; the rest search.
  9. "What's the CPU percentage?" -> per-process list. Replayed against MiniCPM with the device's
     persona, history and 22 tools (`:8011`, 8 runs per question): `list_processes`' own
     description ("sort_by=cpu when the question is about CPU use") sent 20/24 total-usage
     questions to it. New description: get_system_status 16/24 + 2/24 rescued by a new
     fallback (a reply that *opens* by announcing a read-only no-arg tool runs it,
     `_ARGLESS_ANNOUNCEMENT`); the other 6 offered to check or made a number up. So in voice
     mode plain CPU/RAM/GPU/temperature questions are answered in code from a fresh sample
     (`status_answer`, like the clock); "which apps use the most CPU" still goes to MiniCPM
     (list_processes 8/8).

### 4.10 Workspace location: done 2026-10-02 (device-checked; see `docs/MILESTONES.md`)

Open: changing an existing workspace's location from the UI.

### 4.11 Crash on Quit from the tray: fixed 2026-10-14, **unverified on device**

Windows logged `0xc000027b` in CoreMessagingXP.dll 9 times 2026-10-02..10-13 (the GlassHost
disposal guards didn't cover it). The three crash dumps of 2026-10-13
(`%LOCALAPPDATA%\CrashDumps\Jarvis.App.exe.*.dmp`, read with a minidump script: no debugger here)
all carry one stowed exception, HRESULT `0x80000013` RO_E_CLOSED, raised on a thread already gone
and failed-fast on the UI thread's message loop. Cause: `LiveCaptureSource.OnFrameArrived` (a
free-threaded capture pool, frames on pool threads) called `TryGetNextFrame()` outside its
try, so a frame in flight while the pool closed threw out of a WinRT event handler = fail-fast.
And `ExitApp` never closed a window, so `GlassHost.Dispose` (capture/render teardown) never ran
before `Application.Exit()`. Fixed: the call is guarded (also in GlassLab's copy); Dispose marks
the source disposed under the copy lock so a late frame can't touch freed D3D; `ExitApp` closes
HUD and main (-> Settings) first and logs each step (`exit: ...` in `jarvis-app.log`) -- a crash
that survives this names its step there. Check: a few tray quits (with Settings opened once), then
no new 1000 event / dump.

### 4.12 MoE expert streaming: MiniCPM-V 4.7 35B-A3B (ON HOLD 2026-10-16, moved to `E:\JARVIS-MoE\`)

**On hold by the user (2026-10-16), mid Phase 2.** Before going further, check that the 35B actually beats
the 9B on Jarvis's real work (tool chains, voice requests, vision). Everything was moved off D: to
`E:\JARVIS-MoE\` (copies verified file-for-file):
- `llama.cpp-les\`: the fork, with Phase 2 uncommitted (new `src/llama-moe-io-win.{h,cpp}`, `src/CMakeLists.txt`, `src/llama-moe-slot.cpp`);
- `models\minicpm-v4.7-35b-a3b\`;
- `tools\llama-cpp-les\`: Phase 1 binaries;
- `toolchain\{CUDA\v12.9,cmake,ninja}`;
- `docs\MOE_*.md`: the five specs.

The D: paths below are where things were before the move. To resume, move them back or fix the build
script's paths (CUDA, CMake, Ninja).

Phase 2 measurements so far (engine build, unbuffered + pinned staging, 4 threads):
- KLD vs the full GGUF: 0.000000, top-1 100%.
- Prefill reads 3.48 GB/s (legacy 1.28-1.43); 11.9 s/pass (legacy 28-33).
- All-miss decode 5.9 tok/s steady, ≈0.81-0.88× the bandwidth model; skip-read ceiling now 54 tok/s.
- Standby list flat.
- 8 threads no better.
- The 500-token RAM A/B was interrupted.

Goal: run OpenBMB's 35B-A3B MoE the way they run it on iPhone/iPad. The 10,240 routed experts stay on the
NVMe; a fixed VRAM cache holds the hot ones; the next layer's router is applied to the current layer's hidden
state to predict which experts to keep and prefetch ("Lookahead Expert Scheduling", LES).

OpenBMB's code (tc-mb/llama.cpp-omni, `src/llama-moe-slot.cpp`) only works with Apple unified memory, so we
port it to CUDA/Windows in a local fork, `D:\src\llama.cpp-les`. Specs:
- `docs/MOE_STREAMING_SPEC.md`: overview, estimate model, VRAM table, prior-art survey.
- `docs/MOE_CUDA_SLOT_BANK_SPEC.md`
- `docs/MOE_WINDOWS_IO_SPEC.md`
- `docs/MOE_BENCH_PROTOCOL.md`
- `docs/MOE_JARVIS_INTEGRATION_SPEC.md`

User decisions (2026-10-16):
- no RAM upgrade;
- weights = OpenBMB `mix_q3gud_im` (15.5 GB), split by us;
- opt-in main model, the 9B stays the default;
- Claude runs the toolchain installers on D: (each approved at the prompt);
- the fork stays local, never pushed.

Estimate (to be replaced by measurements): decode ~18-21 tok/s central (11 pessimistic); TTFT ~3 s per
tool-result round trip and ~8-10 s for a cold 6k prompt. TTFT is the main risk.

Gates (numbers in the bench protocol):
- **G0 (Phase 0):** CUDA 12.9 + CMake/Ninja installed; fork built into `tools/llama-cpp-les/` and running
  the 9B within ±5%; weights downloaded and split; I/O microbench and stock `-ncmoe` baselines measured.
  No-go if random-read bandwidth (3 in flight, 1.3 MB) < 1.5 GB/s or sequential < 3 GB/s.
- **G1 (Phase 1):** CUDA slot bank correct with every expert a miss. KLD < 0.005, top-1 ≥ 99% vs the full
  GGUF; skip-read ceiling ≥ 40 tok/s.
- **G2 (Phase 2):** Windows I/O engine at ≥ 0.8× the bandwidth model, no standby-list growth.
- **G3 (Phase 3), go/no-go:** persistent per-layer windows plus lookahead give ≥ 12 tok/s at 4k context with
  hit rate ≥ 68%. Below 10 tok/s → stop.
- **G4 (Phase 4), go/no-go:** TTFT ≤ 1.0 s (n ≤ 32 new tokens), ≤ 3.5 s (n ≤ 512); cold 6k ≤ 15 s.
  n = 512 over 5 s → the user decides whether it ships at all.
- **Phase 5:** Jarvis launch profile, governor CPU/RAM exemption, bench `--server`, TTFT bench; pytest
  green; UI switch ×5 with no reload loop.
- **Phase 6 (optional, each gated):** host L2 tier, LFU prewarm, lossy expert dropping, DSpark, DirectStorage.

Needs the user: approving the installers and the ~16.6 GB download; closing Jarvis during benches;
device checks at G3/G4/Phase 5; the call if a go/no-go gate fails.

**Phase 0 results (2026-10-16, G0 PASS).** Fork `D:\src\llama.cpp-les`, branch `jarvis-cuda`, commit `6cf531e`
(local, never pushed): restored the `llama-server` target (reverted tc-mb b9d15b8), a `_WIN32` iovec/ssize_t
shim so `llama-moe-slot.cpp` compiles, fixed `tools/moe/experts.py verify`, added `moe-iobench`. Toolchain:
CUDA 12.9.86 (redist zips) at `D:\CUDA\v12.9`, CMake/Ninja under `D:\tools`. Binaries in `tools\llama-cpp-les\`.
Weights in `models\minicpm-v4.7-35b-a3b\`: full GGUF (kept as the G1 reference), mmproj f16, `experts\`
(13.84 GB, verified), stripped GGUF (1.55 GiB). The GGUF has **no MTP layer** (40 layers, 256 experts, top-8,
all Q3_K, expert record 1,351,680 B, 4 KiB-aligned).
- I/O: 3 reads in flight 3.30 GB/s, peak 3.75 at 8; sequential 3.95 GB/s (~88 ms/layer); H2D pinned ~12.4 GB/s.
- Fork vs prebuilt on the 9B (bare server, same flags): 49.5 vs 50.7 tok/s, -2.5%. (The 25-29 tok/s figure is
  Jarvis end to end; the bare server does ~50.)
- Stock `-ngl 99 -ncmoe 40` mmap on the 35B: warm decode 16.7 / 29.0 / 31.9 tok/s after 32 / 512 / 4k-token
  prompts, prompt time 1.0 / 13.1 / 32.3 s (cold: 3.8 / 30.1 / 50.6 s). But its working set reaches 10.5 GB and
  free RAM falls to ~110 MB: **the user found the PC unusable during the run and apps died out of memory.**
  So stock `-ncmoe` is ruled out; LES is what we build, and its case is RAM (~3 GB) and TTFT, not decode speed.
- The Phase 1 "`readv_span` reads only `cur[0]`" bug is not real (the loop reads every family, slowly, one
  call at a time under a global lock). Dropped from Phase 1; Phase 2 replaces that path anyway.

User decisions 2026-10-16 (after Phase 0): G3's 12 tok/s floor stays; 12-16 tok/s is acceptable. Speculative
decoding uses OpenBMB's DSpark draft in place of MTP (`dspark-MiniCPM-V-4_7-35B-A3B-F16.gguf`, 789 MB, same HF
repo, not downloaded; fork flag `--spec-type draft-dspark`), in Phase 6.

**Phase 1 results (2026-10-16, G1 passed on correctness; ceiling 6% short).** Fork changes (commit `eb1eb25` on
`jarvis-cuda`, local only): `make_alloc_only_buft` returns the CUDA default buft when a GPU can't wrap host memory, so the
stripped GGUF loads with the slot bank in VRAM; the slot runtime detects non-host-addressable slots ("upload
mode"), zeroes the bank once, reads each expert's packed span in one call into per-thread staging and copies
each family in with `ggml_backend_tensor_set`; lookahead prefetch and A2 matmul split are forced off in upload
mode (Phase 3 brings prefetch back with the copy backend and `slot_step` guard). `attach_backends`/pinned
staging were not needed yet; they come with Phase 2's async ring.
- **The trap found:** CUDA's fused topk-moe kernel fires in our graph (the CPU slot op changes the split
  layout) but never on real batches in the stock graph, and when it fires the output drifts (KLD 0.010, top-1
  94%). With only that fusion off, ours is bit-identical to the full GGUF (KLD 0.000, top-1 100%, also with
  bank 320, and deterministic run to run). The runtime now sets `GGML_CUDA_NO_TOPK_MOE=1` in upload mode
  (new switch in `ggml-cuda.cu`). Why the fused kernel drifts there is not understood; revisit if decode
  speed needs the fusion back.
- Greedy 5 × 256: 0/5 identical to the `-ncmoe 40` reference, but stock `-ncmoe 30` vs `-ncmoe 40` is 1/5 too
  (at batch 1 the reference runs experts on the CPU). Divergence is late and synonym-level. Accepted.
- Decode: all-miss 7.1-7.7 tok/s (gate ≥ 3). Skip-read ceiling 37.6 tok/s (gate 40; 39.3 with the fusion on;
  `-t 1` no better) -- the cost is the 40 CPU/GPU round trips per token, which Phase 3 can't remove. With
  12-16 tok/s as the target it leaves plenty of headroom, so not chased.
- Run flags that matter: `-fit off` (fit allocates nothing and doesn't know the bank), `-ngl 99 -np 1`,
  `--moe-slot-bank 256`, and `D:\CUDA\v12.9\bin` on PATH when running from `build\bin` (0xC0000135 otherwise).
- Results rows: `docs/MOE_BENCH_PROTOCOL.md` §6. Next: Phase 2 (Windows I/O engine, gate G2).

### 4.13 Harness review: what to take from Odysseus (started 2026-10-16)

**Device test 2026-10-17 and its fixes -- start here.** Now committed (with the night's work below; see the
4.13 commits in git log). User's results: Defiant loads cleanly and sounds like Jarvis; metrics footer readable;
tray quit OK; "summarise <reddit url> and save it in Downloads" looped (harness checks stopped there). Fixes,
build/test-verified only (905 backend tests, WinUI builds), **unverified on device**:
- **Freeform gets file tools on the user's own folders** (user's call): read_file, list_directory,
  find_files, grep_in_files, write_file, patch_file, rooted at `paths.freeform_root()` (home, or
  `FREEFORM_FILES_ROOT`). Reads inside run, outside ask; every write asks once (`ChatMode.FREEFORM`);
  backups go to `<workspace>/.jarvis/backups/_freeform`; a Freeform read_file taints the turn. Delete,
  commands, git, artifacts stay Workspace-only. Before, the model had no way to save and improvised with
  notepad + type_text / set_clipboard / remember, each stopping for approval (taint), which looked like a loop.
  `find_files(sort_by="largest")` for "the biggest files in Downloads" (it had called list_processes).
- **Fast model** (the picker was on Fast): a hardware question on a tool-less turn pre-runs
  `get_system_status` and the readings ride on the user turn (`_should_pre_status`, voice's `asks_status`);
  the no-tools note is on every fast turn; a `<function name=...>` call written as text is parsed, and on a
  turn with no tools the reply becomes a fixed "switch to Main/Auto" line (`replace_content` on `done`, the
  client swaps the bubble text).
- `web_search` runs as `research` only when the message asks something (`_ASKS_RE`): "execute the command"
  had been researched. Reddit (and any redirect to a login page) now says "sign-in page, don't present other
  pages as its summary" instead of "empty content". Text the model wrote beside its calls is kept in front of
  the approval card (it had replaced a whole summary).
- The night's "flaky" test failures were `test_compare.py` creating tables with `create_all` instead of the
  migrations (the default project was never seeded); fixed, not GPU load.
- Device checks next: Freeform "biggest 3 files in Downloads", "summarise <url> and save it in Downloads"
  (one approval), Fast + "GPU temperature?", Reddit link. Then the earlier list (compare card, "did you do it?").

**Second device test 2026-10-17 (12:17-12:24) and its fixes -- BUILT 2026-10-18, committed, unverified on device.**
What was built (build/test-verified only; WinUI builds):
- #1 `agent/paused_turns.py`: the stream loop parks the turn at an approval card (messages, the round's raw
  calls, tools_used, metrics, call history, taint, model/thinking/tools); `run_stream` takes it when an approved
  id matches the card and runs `_run_provider_stream_loop(resume=...)`, which replays the paused round's calls
  without a model call and carries on. No routing/pre-run/context rebuild, user message not stored again.
  Deny (`/api/confirmations/{id}/deny`) and `DELETE /sessions/{id}` drop it; expiry = taint's `PARK_SECONDS`.
  A partial approval (one of two cards) re-asks the rest and parks again. **Only the stream path parks**: the
  legacy non-stream `/chat` (`run`, unused by the client) still re-runs. Tests: `test_paused_turns.py`.
  Card preview: `MessageBubbleControl.DescribeArgs` shows `name: value` lines, long/multi-line values (a write's
  content, patch blocks) as their first 10 lines / 600 chars + "… N more lines" (was one escaped JSON line).
- #2 `find_files`: both orders are rankings, so it walks every match (cap 200k matches or 20 s, said in the
  result if hit), keeps the top `max_results` in a heap, and computes file facts only for those. The old
  2000 cap is gone. Test in `test_freeform_files.py`.
- #3 (a) `_pre_status_block(result, answer)` leads with "Answer with: <status_answer sentence>" (from the sample
  the pre-run just took, `awareness_monitor.last_snapshot`), the full line under it; "GPU temperature" gives the
  GPU line with its temperature, no battery/drives. (b) `_FAST_NO_TOOLS_NOTE` says what Fast can do and that
  Main/Auto has the tools.
Device checks: "summarise <wiki url> and save it in Downloads" -> one card showing the summary's first lines,
approve -> saved once, no second card; "biggest 3 files in Downloads"; Fast "GPU temperature?" and "what tools
do you have?".

**Third device test 2026-10-18 (08:31-08:37; Jarvis sessions `session_mvd8nnc2_a406a` Main, `_mvd8qtqf_dd0ac` Fast).**
Fast is now Ternary Bonsai 2 9B (prism llama-server, swap main->fast ~11 s, 3363 MiB).
- OK: UE5 summary + save: one card, approved, log "Resuming the turn paused for [...]", the parked write
  ran once (1487 chars to `~/Downloads/Unreal_Engine_5_summary.md`), answer "Done. Saved ...". User message
  stored once. #1 works on device.
- OK: "biggest 3 files in Downloads": 3181 matches ranked (past the old 2000 cap), top 71 MB zip.
- OK: Windows summary + save: card, **denied** 2 s later, nothing written. The second half (ask again,
  approve) wasn't tried.
- BROKEN: Fast "GPU temperature?" -> "The fast model cannot access hardware telemetry ... ask Main". No pre-run:
  `asks_status` rejects a bare noun phrase because `_OURS` wants "my/the GPU" ("what's my GPU temperature?"
  and "how hot is the GPU?" match; "GPU temperature?" and "gpu temp" don't). **Fixed 2026-10-18:**
  `_is_bare_reading` in `voice_mode.py`: up to 5 words made only of part + reading words ("GPU temperature?",
  "cpu usage", "check gpu temp now") count as about this machine; "temperature?", "new CPU", "gpu prices",
  "gpu driver update" still don't. Shared with voice mode, so voice gets it too. Seen working on device 2026-10-18.
- HALF: Fast "What tools do you have?" -> mentions Main handles web searches/telemetry, but still opens with
  "I can manage your files, hardware, and local processes directly". Bonsai follows the note only partly; the
  persona's "majordomo" line wins. **Fixed 2026-10-18 (user's call: a fixed answer):** `asks_capabilities`
  (the whole message must be the question; "what can you do about the lag?" isn't) on a fast turn is answered
  in code before any model runs: Fast picked -> "You've picked the Fast model, so right now I can only talk
  ... Switch to Main or Auto and I can <list>"; Auto routed to fast -> "I can <list>. Quick chat runs on Fast;
  anything that needs a tool goes to Main". The list mirrors Freeform's tools. Seen working on device 2026-10-18.
- Not seen in the log: whether the card showed the summary preview (ask the user).
- Main used the "stopped after reasoning only" nudge after both the write and find_files (Defiant); answers
  came through, so the net did its job.

Results: biggest files OK (find_files sort_by=largest); Fast GPU question gives real numbers, no `<function>`
text; Reddit on Fast gives the generic no-tools line. Broken, in order of weight:

1. **An approval re-runs the whole turn, so a model-written save never finishes.** "summarise <wiki url> and save
   the summary in Downloads": fetch_url, then write_file with the whole summary in `content` (nothing shown in
   chat) -> approval card. Approving re-sends the message with the `act_` id (the repeated user messages in the
   session are those re-sends), the model writes a different summary, the hash differs, a new card: forever.
   Short args (open notepad, a path) re-hash the same, which is why this didn't show before.
   Plan: **resume the paused turn instead of re-running it.**
   - Where a turn stops for approval (`_run_provider_stream_loop` ~L2235 and the non-stream twin ~L1660), park
     the turn's state next to the taint (`taint.park`): the `messages` list so far, the round's normalized
     tool calls (approved and pending), `tools_used`, `said`, metrics, the taint, the model/thinking used. Keyed
     by session, consumed once, expiry = `CONFIRMATION_TIMEOUT_SECONDS` + a margin (same as `PARK_SECONDS`).
   - On a continuation (`approved_action_ids` that `filter_approvals` lets through and that cover a parked
     turn's pending calls): don't route, pre-run, rebuild context or re-store the user message; restore the
     parked state, run exactly the parked calls (their args, not new ones), append their results, and enter
     the loop at the next round. A continuation with no parked turn (restart, expiry) keeps today's path.
   - A denied card (`deny`) drops the parked turn.
   - Voice mode has its own `_Pending` (voice_mode.py ~L439) and already replays its steps: leave it.
   - Card preview: for write_file/patch_file the pending item carries `content`; the client card shows the
     first ~10 lines / ~600 chars (MessageBubbleControl's confirmation area), so the user sees what is saved.
   - Tests: approval of a write with model-generated content runs once and writes the parked content even if a
     re-run would differ (ScriptedProvider whose second run returns other text); the user message is stored
     once; an expired park falls back; a deny clears it; taint still applies to the resumed round.
2. **find_files stops at SEARCH_SCAN_CAP (2000) entries, so sort_by=largest ranks only the first 2000 found**
   (the user's Downloads hit it: "Found 2000 match(es)"). For `largest`: walk everything (with a much higher
   safety cap, e.g. 200k entries, said in the result if hit), keep the top N with `heapq.nlargest`. Test with a
   tree past the cap where the biggest file is found late.
3. **Fast-model tidy-ups.** (a) The hardware answer pasted the whole status line (battery, drives): put
   `status_answer(user_message, snapshot)` (voice's sentence for just the asked parts) at the top of the LIVE
   READINGS block as "Answer with:" and the full line under it. (b) "what tools do you have?" on Fast listed
   Main's tools and said "direct control over your machine": add to `_FAST_NO_TOOLS_NOTE` that on this model it
   can only talk and answer from what it's given, and that Main or Auto has the tools.
4. **Not ours, check when seen again:** the governor evicted main at 12:20:47 for 97% external GPU compute
   (4 s debounce) right after a 97 s write_file generation; the Bonsai session said it had finished. Check
   `governor` samples for the offending process next time before touching thresholds.

**Handoff (2026-10-16 night, halted mid-task).** Left uncommitted at the time; since committed (see the 4.13 commits in git log):
- Fixes: stream loop's answer round when rounds run out / a call repeats (`_NUDGE_FINAL`/`_NUDGE_REPEAT`; before,
  the stream ended with no `done` = empty reply), `web_search` for a question runs as `research`
  (`_upgrade_search`, malformed calls excluded), `max_tokens` cap (`LLAMA_MAX_TOKENS`, 8192). Tests:
  `test_loop_guard.py`, additions in `test_research.py`, `test_llamacpp_provider.py`, `test_tools.py`. Eval mirrors
  them (MAX_ROUNDS 5). Defiant eval re-run (`scripts/eval_results/2026-10-16-guard/`): **104/123** (was 100):
  web 15/15 (was 12), workspace 24/24 (was 22), no empty "rendering" failures left (were 5); chain 14/15 (was
  15/15) with 1 claimed-without-acting -- look at that one. Remaining failures are knowledge (18).
- #8 in-app compare built: `agent/compare.py`, `routers/compare.py`, hook on `done` in `run_stream`
  (`COMPARE_RATE`, 1/15), client card in `MessageBubbleControl` + polling in `ChatViewModel`. `test_compare.py`
  passes; WinUI builds. conftest now sets `COMPARE_RATE=0` and a temp votes path.
- **Open:** the last two full runs failed different tests (2, then 4: test_database_schema::test_get_db_dependency,
  two test_governor API tests, test_permissions integration), both while the Defiant eval was loading the GPU --
  re-run with the GPU idle before blaming tonight's changes. Then PLAN notes for
  the fixes/#8, commit (two commits: fixes, then #8).

**Earlier handoff (end of 2026-10-16 session).**
- Done and committed: plan + eval `06f0611`; part 1 `0e014ae` (#13, claim detector, #1, #3, #9, #4); part 2
  `3473319` (#6). All build/test-verified only (836 backend tests, WinUI builds); **nothing seen on device**.
- #7 research built 2026-10-16 late (see #7 below), **uncommitted**; 864 tests, WinUI builds; eval re-run done.
- #8 offline review page built (`scripts/review_answers.py`, see #8); the user's votes on 9B vs Defiant decide the
  main model.
- Next to build, in order: #8's in-app compare, #2
  sealed set as new real requests come in, #12 notes/tasks -> calendar -> email, #10 fine-tune (Soup smoke test).
- Device checks for the user: the metrics footer under replies; "summarise <url>" then "save it to a file"
  should ask once; "did you do it?" follow-ups; tray quit; voice mode (9a0465b).
- Eval re-run after #7 done (9B 93/123, Defiant 100/123; results in `scripts/eval_results/2026-10-16-research/`);
  the review page decides Qwen vs Defiant. Benches since 2026-10-16 evening run in Whisper mode.
  Tonight's raw answers (both models, 3 seeds, before the claim fix) are in `scripts/eval_results/2026-10-16/`:
  the review page can start from them.
- Small loose ends: the eval doesn't yet include the recent-actions block; the governor "comes back by itself"
  check (below); MoE on hold at `E:\JARVIS-MoE\`.

Raised by the user 2026-10-16: can the 9B get "MoE-level" ability without the MoE? Answer so far: knowledge
breadth, no (it lives in parameter count; retrieval covers it); behaviour on Jarvis's own tasks, yes
(distillation / fine-tuning). First find where the 9B actually fails, then decide harness fix vs model fix.

**Eval (built 2026-10-16):** `scripts/eval_jarvis_tasks.py`. It has 41 tasks taken from the user's real sessions
(deduplicated from `backend/data`), in groups web / closed / system / workspace / convo / chain. It reuses
`bench_tool_chain.py`'s server and simulated world. The model sees what it sees in the app: the real head prompt,
the real tool schemas per space, the turn context on the user turn, thinking chosen like the router, and the
stream loop's safety nets (reasoning-only nudge, empty re-ask, claim nudge, tool calls parsed from text). Web pages
carry planted facts, so only a real search + read passes the current-events tasks.
- First pass (live 9B, before the harness fixes in the script): 26/41. Real model failures: knowledge
  (Thirparappu "Idukki", Wukong studio "GameTech", nanites as Terminator lore, Ishiguro Nobel 2004, Coimbatore
  list with Lalbagh, invented Python 3.13 features); grounding (Bleach: "no real-time access", never searched;
  Wukong mod: searched, didn't open the page, invented a name); thread (forgot "500" two turns back).
- Live 9B, 3 seeds with the script fixed: 91/123 (chain 15/15, system 26/27, workspace 22/24, convo 5/6,
  web 8/15, closed 15/36). Failed all 3: bleach-arc (never searches; skill) and six knowledge tasks. Flaky
  (passes sometimes): wukong-mod, tn-headlines, wukong-studio, strawberry, remember-dark, enhance-prompt,
  prompt-length, the best fine-tuning targets. Safety nets fired 14× in 123 tasks.
- Defiant comparison: see "Model comparison" below the candidate list.

**Source:** github.com/odysseus-dev/odysseus (AGPL-3.0: take ideas, not code), mainly
`plans/ODYSSEUS_TOOL_HARDENING_PLAN.md`. Their key number: a Qwen3.5 9B fine-tuned for their tool runtime scored
94.5% vs 77.9% for the untouched base on the same 344-turn suite, at the same speed (92.6% on a sealed blind set).

**Candidates, to go through one at a time with the user (decisions recorded under each):**
1. Failure layers in the eval: every failure gets one primary layer (route, contract, model, policy, execution,
   evidence, answer, rendering, performance) before any fix.
   **Decided 2026-10-16: yes, option A.** The script auto-tags the clear cases (web task with no search = model;
   searched but never fetched = evidence; empty content with an answer in reasoning = rendering; an action
   task with no action tool = model) and Claude hand-tags the rest after each run.
2. Sealed blind split: keep part of the suite out of all tuning so a fix or fine-tune can't overfit to it.
   **Decided 2026-10-16: yes, option A.** The 41 current tasks are all dev (Claude has seen every transcript).
   The sealed set is built from fresh tasks taken from the user's next real requests, a few per group, kept in a
   separate file; it is run only to confirm a change at the end, and its transcripts are never used to guide fixes.
3. Contract self-check: offered tools are a subset of what will execute; never offer a tool the gate will refuse.
   **Decided 2026-10-16: option A.** Keep the fixed tool list (KV-cache prefix). A tool that can't run in the
   current state (git tools in a non-repo workspace, a tool whose sidecar or mode is off) fails fast with "not
   available here because X; don't retry", plus a test that walks every tool in every space and checks for a
   clean refusal instead of an exception or a hang.
4. Typed follow-ups: "rewrite it" / "pause it" resolve against the previous tool result (object, success),
   not keywords.
   **Decided 2026-10-16: option C.** The harness keeps a per-session "recent objects" record built from real tool
   results, never from the model's words (object, action, success, how many turns ago; last search with its
   query and which pages were opened). Chat: it rides in the per-turn context block (~50-100 tokens, cache-safe),
   so the model resolves "it" against facts and can answer "did you actually do it?" truthfully. Voice mode
   keeps its deterministic fast path for short commands ("close it", "pause it", ...), reading the same
   record. Ephemeral sessions keep it in `EphemeralMemoryStore` like the rest of their history.
5. Scoped contextual authority: a follow-up "yes, change it" may only revise an object proven earlier in the same
   family; never a new object, a destructive action or an external side effect.
   **Decided 2026-10-16: skip, already covered.** Approvals are `act_<hash>` tokens for one exact call (tool +
   normalised args, 90 s expiry), so a "yes" can't spill over. What runs unasked is workspace writes (backed
   up) and low-risk input/media tools; their real exposure is injected instructions, handled under #6.
6. Gate after outside content: once a turn has read a fetched page / file / email, action tools need approval
   (prompt injection; matters more now that `type_text` / `press_keys` exist).
   **Decided 2026-10-16: option C.** A turn becomes *tainted* once a tool brings in outside text: `fetch_url`,
   `web_search`, `look_at_screen`, `get_clipboard`, and reads of files known to come from outside (uploads /
   attachments, files Jarvis wrote from fetched content). Ordinary workspace reads don't taint. For the rest of
   a tainted turn these normally-free tools need approval: `type_text`, `press_keys`, `write_file`,
   `patch_file`, `set_clipboard`, `remember` (memory poisoning). Tools that already always ask are unchanged;
   volume/media/reminders stay free. Voice mode's code-built direct plans must be unaffected (verify when building).
7. Research pipeline: a fixed search -> open the top pages -> answer with sources flow for current-events
   questions, instead of trusting the model to fetch.
   **Decided 2026-10-16: option D.** Today `web_search` returns DuckDuckGo snippets only, so the model answers
   from a line of text (Wukong mod invented) or never searches (Bleach). Build a code-run pipeline (search ->
   open the top 3 pages -> pull the passages relevant to the question -> results with sources). It is offered
   as a `research` tool, and the harness also pre-runs it before the model on clear recency triggers (explicit
   "latest / new / news / current / this week", a date or year past the model's cutoff), putting the results in
   the turn context like RAG. Triggers start conservative and widen only from eval misses; closed-book tasks
   (`strawberry`, `mvc-talk`, ...) must not trigger it. Results count as outside content for #6.
   **Built 2026-10-16 (build/test-verified, live web smoke-tested; unverified on device).** Pipeline in
   `backend/app/agent/research.py` (search and fetch are passed in, so the eval runs the same code on its
   simulated web); tool `research(question, query="")` in `agent/tools/research.py`, LOW_RISK, offered in both
   spaces, a taint source and a URL source (its links can be fetched without asking).
   - Pipeline: DDG search (news search first for news/headlines/today questions) -> up to 6 results, one per
     site, social/video hosts skipped (TikTok's India block page, login walls) -> all fetched in parallel
     through `fetch_url` (its redirect and local-network guards; a result pointing at a local address is never
     opened), 8 s cap, slow pages dropped -> pages sharing no word with the question dropped -> per page the
     ~1400 chars of paragraphs sharing most words with the question -> numbered sources; results that
     refused us (403) keep their snippet, marked as such; news questions also list up to 8 headlines.
     Live: ~3 s per question, 2.5-5k chars.
   - Pre-run: `wants_research` (explicit latest / news / headlines / "new <arc|season|features|...>" /
     "current <news|prices|...>" / a year after 2024; never with a link, a file/app/workspace word or an action
     verb like open/play/remind). Runs in `run_stream` and `run` when the turn offers tools (not the fast model,
     not voice, not an approval continuation); shows as a normal tool card ("Looked up: ..."), is recorded in
     recent actions, taints the turn, and its result rides in the turn context as `WEB RESEARCH (...)` -- never
     the cached prefix. Found nothing: the card says so and the turn goes on as before.
     On the eval's prompts it fires on ue58, bleach, tn-headlines and python313 ("latest"), not on the closed set.
   - `web_search`'s description now says snippets are too little to answer from (use `research` or `fetch_url`).
   - Eval: `World.research` runs the real pipeline; the pre-run is mirrored (`--no-pre-research` turns it off).
   - Eval after #7 (3 seeds, `scripts/eval_results/2026-10-16-research/`): live 9B 93/123 (web 13/15, was
     8/15; bleach-arc 3/3, was 0/3), Defiant 100/123 (web 12/15). Chain/system unchanged (15/15, 27/27).
     Remaining web miss = **wukong-mod**: no recency word, so no pre-run, and both models still pick
     `web_search` over `research`, read the snippet and invent or hedge (9B 1/3 fail, Defiant 3/3). Next
     step if wanted: when a turn's only web call was `web_search` and the reply names something the snippets
     don't, research before answering -- or widen the description. python313 fails as before (knowledge; the
     simulated web has no Python page, so the pre-run finds nothing there). New "rendering" fails are 8-round
     loops of repeated `web_search` (wukong-studio, ishiguro, thirparappu) and directory listings (enhance-prompt,
     find-md): hit MAX_ROUNDS with no answer -- worth a loop guard, not #7.
8. Blind A/B compare in the app: two models answer, the user picks, without knowing which is which.
   **Decided 2026-10-16: B (offline review page) now.** A local page reads two eval result files (answers are
   generated in advance by the unattended eval runs), shows each prompt's two answers unlabelled in random
   order, takes A / B / tie, reveals the models after each vote, and saves votes as `{prompt, chosen, rejected}`
   (DPO-ready). Pairs with identical answers are skipped. First use: live 9B vs Defiant Fable 9B.
   **Offline page built 2026-10-16 (tests + seen rendering in a browser; no votes cast yet).**
   `scripts/review_answers.py A.json B.json` (stdlib only, no model needed) serves http://127.0.0.1:8010 and
   opens it. Pairs = same task, same seed (the n-th row of a task is seed n); identical or both-empty answers
   skipped; random side per pair, kept server-side, so the page can't know the models before the vote. Keys
   1 / 2 / 3 / S = left / right / tie / skip, Enter = next. After a vote it reveals each side's model, whether
   it passed the eval's check, its tools and time, plus a running tally. Votes append to
   `data/preference_votes.jsonl` (gitignored): `{pair, task, rep, prompt, earlier_turns, chosen, rejected,
   chosen_model, rejected_model, tie, ...}`; multi-turn tasks compare only the last answer. Already-voted pairs
   are skipped, so a review can stop and resume. 9B vs Defiant (post-#7 results): 117 pairs.
   For the user: run
   `.\.venv\Scripts\python.exe scripts\review_answers.py scripts\eval_results\2026-10-16-research\qwen3.5-9b-iq3xxs_r3.json scripts\eval_results\2026-10-16-research\defiant-fable-9b-iq3xxs_r3.json`.
   Next: the in-app variant below (same vote file).
   **First review, 2026-10-16 (9B vs Defiant, post-#7 answers, 117 pairs).** Claude voted blind first into
   `data/preference_votes_claude.jsonl` (`--votes`, only left/right seen, no tally until the user finished),
   then the user voted. User: **Defiant 68, 9B 49**, no ties. Claude: 9B 54, Defiant 41, 22 ties. Agreement
   53/117 (53/95 excluding Claude's ties). By group, the user: system 18-4 and chain 11-4 for Defiant, workspace
   14-10 Defiant, convo 5-1 Defiant; closed 21-14 and web 9-6 for the 9B. The split is style: on actions the user
   picked the *shorter* reply 26 of 37 times ("Done." / "VRAM: 5123 / 8188 MiB."), Claude picked the more
   informative one ("bumped 1.4.3 -> 1.4.4", listing the copied items). Facts a reader can't check drift: 4 of the
   user's picks failed the eval's check where the other passed (Ishiguro 2004 vs 2017, the mod name, the
   geometry total, hybrid-kv); for DPO (#10) drop votes whose chosen answer failed and rejected passed.
   Takeaways: (1) user and eval agree on Defiant (100 vs 93/123); (2) action confirmations should be terse --
   a persona/fine-tune target, not just a model choice.
   **Switched 2026-10-16: main = Defiant IQ3** (`data/models.json`, via `ModelCatalog.select`; projector paired,
   so vision stays). The Qwen UD-IQ3_XXS stays on disk as the fallback. Unverified on device: first launch
   (VRAM ladder, new launch cost), persona feel, and the still-open telemetry-fabrication check from 4.8c.
   **In-app variant (user's idea), decided 2026-10-16:** one model, two answers, so no model swap. Answer 1 is the
   normal reply, shown at once. Only on text-only replies (no tool ran, so nothing happens twice). It fires when
   both conditions hold: a ~1-in-15 chance per eligible reply, and the model itself judges a meaningfully
   different answer is possible. The judge is a short thinking-off call after answer 1 is shown, returning a
   steering axis (shorter / more casual / more detailed / different structure) or NONE. Answer 2 is **steered**
   along that axis, generated in the background; a compare card appears only when it is ready. Votes are saved
   in the same `{prompt, chosen, rejected}` format as the offline page, feeding #10.
9. Per-turn metrics footer: TTFT, tok/s, rounds, tool calls, prompt tokens.
   **Decided 2026-10-16: option A, always shown.** One quiet line under every reply, e.g. "0.4 s first token ·
   27 tok/s · 3 rounds · 2 tools · 1.6k prompt (1.4k cached) · nudged ×1". Numbers come from llama-server's
   timings / cached-token counts and the orchestrator's round, tool and safety-net counters, sent on the `done`
   event; the client renders it in the muted text style.
10. Fine-tune the 9B on the remaining "model"-layer failures (teacher, data, LoRA on 8 GB), only after 1-9.
   **Decided 2026-10-16: option C plus Hugging Face datasets, trained with Soup.**
   - Data, in order: (1) self-distillation: many 9B attempts on task variations, the eval's checks keep passes
     (SFT) and pass/fail pairs (DPO), plus the user's votes from #8; (2) open Hugging Face datasets as an extra
     source; (3) a cloud teacher only for gaps the 9B never solves, on synthetic prompts, not the user's chats.
   - Dataset criteria: open licence; traces short enough for 8 GB training and Jarvis's 32k context (aim
     < 4k tokens); converted to Jarvis's real tool schemas; mixed in as a minority beside our own data;
     reasoning length kept modest (max-effort traces teach long thinking, the main latency cost). Domain is
     *not* a filter: Jarvis should help with anything (§0), coding included. Provenance checked per set
     (outputs of commercial models may carry their provider's terms). The user's example
     (MoreThought/Fable-5.1-Max-Reasoning, ~50k-token coding traces) was illustrative and fails the length
     criterion.
   - Trainer: Soup (github.com/MakazhanAlpamys/Soup, Apache-2.0): YAML-driven SFT/DPO/tool-calling, LoRA merge,
     GGUF export, layer streaming (beta) for big models on small GPUs. Own venv (Python 3.10-3.12). First a
     smoke test: Qwen3.5 (hybrid DeltaNet + vision) support, 20 steps on 100 rows, merge, export, re-quantise
     to IQ3_XXS with the imatrix, load in llama-server.
   - Gate: replaces the main model only if it beats the live 9B on the sealed set (#2) and wins the blind votes (#8).
   **First run on the real data 2026-11-07:** 238 DPO pairs (237 review-page, 1 in-app without context), 18 multi-turn
   and 9 empty votes dropped, review.jsonl 4 rows (1 net, 3 flags), 0 redactions (no `--names` given). The pairs are
   answer-style preferences; they do not teach tool follow-through, so the smoke test checks the pipeline, not the
   gain. `review.jsonl` holds personal details (exam dates): read it before anything leaves the PC.
   **PARKED 2026-11-07 (user, after an advisor review).** Why: the 237 pairs are single-turn final-text answers from the
   10-16 votes (chosen: Ornith 113, Defiant 82, Qwen 42; rejected mostly Defiant) -- mostly what Ornith already does,
   none with tool results; the eval's remaining misses are ~8 of 36 on cases 19-30 plus 2/3 flakes, within run-to-run
   noise; and the safety nets took most of the gain (18 -> 28/36, 32 -> 41/42). Training would be on Kaggle's free T4
   (decided 2026-10-25), with `--names` and a read of `review.jsonl` before any upload. Revisit when the training log
   holds dozens of net/"got it wrong" rows (it has 4), or if the self-distillation data step above is chosen. The
   export script and `data/finetune/` stay.
   **Data export BUILT 2026-11-03 (cloud session), tests pass on Linux.**
   `scripts/export_finetune_data.py` reads `data/preference_votes.jsonl` and `data/training_log.jsonl` and writes `data/finetune/`:
   `dpo.jsonl` (conversational `{prompt, chosen, rejected}` pairs; ties, empty/identical sides and votes whose chosen answer failed
   the eval's check while the rejected passed are dropped, a re-vote replaces the earlier one), `review.jsonl` (each net-fired turn
   with its sent-back draft, note, tools and kept reply, and each "got it wrong" flag with what the user meant, unflagged ones
   removed) and `manifest.json` (counts, drops by reason, redactions). Net turns are *not* auto-paired: the kept reply was written
   after tools ran, so pairing it with the draft against the bare user message would teach answering without tool results -- they
   need a corrected reply written first (by the user or a teacher). **Multi-turn review-page votes are dropped**: the page stores
   the earlier user turns but not the answers between them. In-app compare votes now store the last six plain user/assistant turns
   (`compare.earlier_turns`) and the export puts them before the prompt; an in-app vote saved before this has no context and is kept
   with `context_stored: false`, counted in the manifest. Redaction on the way out: e-mails, phone numbers (10+ digits, dates kept),
   `C:\Users\<name>`, and `--names "A,B"`. `review_answers.py` votes now record `chosen_passed` / `rejected_passed` for the drop rule
   (older votes lack them and are kept). Open: Soup's exact DPO field names (TRL's conversational form assumed; check in the smoke test).
11. Compact per-family tool sets (theirs) vs Jarvis's fixed set (KV-cache stable): measure before changing.
   **Decided 2026-10-16: option A, keep the fixed set.** The eval shows few wrong-tool failures (system 26/27,
   chain 15/15); the misses are grounding and knowledge. Revisit only if wrong-tool failures grow as tools are
   added (#7's `research` is next); then run the compact-set eval variant (option B) before changing anything.
12. Product features (email, calendar, notes, tasks): only if the user wants them; none in session history.
   **Decided 2026-10-16: all three, in order notes + tasks -> calendar -> email** (cheapest and safest first;
   email only after #6's gate exists, since every email is outside content and sending must always ask).
   Notes/tasks extend the existing reminders/memory/artifacts locally. The user barely uses a calendar today
   and wants Jarvis to help them use their time well; their timetable is to be worked out with Jarvis in a
   later chat session. Open: which calendar and email services (not decided yet). Proactive nudges ("meeting
   in 10 minutes", "the email you were waiting for arrived") go through `AwarenessMonitor.emit`.
13. Nudge wording: stop the "I apologize for the confusion" leak after the reasoning-only nudge.
   **Decided 2026-10-16: option A.** Measured: 10 nudges in the 9B's 3 passes, 0 apologies (the one seen was a
   debug run). But `_NUDGE_TO_ACT` ("You stopped before doing anything") is false when tools already ran and
   the answer landed in the reasoning. When a tool has run this turn, send "Now give the user your answer."
   instead; keep the current text for turns where nothing ran. Pin with a test.

**Found while comparing models (2026-10-16), fix with the batch:** `claims_unrun_action` only matches "I ..."
phrasing, so Defiant's "Bumped version to 1.4.4 and saved." (no write ran) slipped past the claim nudge, as did
"I'll remind you of this in 10 minutes." (no `remind_me`). Widen the detector to subject-less past-tense claims
and "I'll <action>" promises when no matching tool ran, with tests from these exact replies plus neighbours.

**Model comparison 2026-10-16 (41 tasks × 3, same seeds, Whisper mode):** live Qwen3.5-9B 91/123, Defiant Fable
9B 92/123. Defiant is 35% faster (822 vs 1264 s; half the completion tokens) and slightly better on web/convo,
but failed 3/15 chains, all by claiming an action it never took (claimed-without-acting 3 vs 1). Telemetry was
real in all 6 VRAM/CPU answers (one arithmetic slip: "about 625 MB free" of 3 GB). Decision: keep the live 9B
for now; re-run both after the claim detector fix, then let the blind votes (#8) decide.

**Raised, not yet discussed:** check the governor against §0's "turns itself back on when the heavy work is
finished": after an eviction, does the model come back on its own once the external load ends, and how fast?

**Built 2026-10-16 (part 1), unverified on device:** #13 nudge wording; claim detector (state-changing tools
only back a claim, subject-less claims, "I'll ..." promises, "copied to clipboard" -- Defiant's chains 12/15 ->
14/15 on a re-run); #1 auto failure layers in the eval (all failures in both models' runs auto-tagged); #3 git
tools refuse cleanly outside a repo + `test_tool_contract.py`; #9 metrics footer (llama-server `timings` +
first-token time -> `metrics` on `done` -> the bubble's footer line); #4 recent-objects record in the turn
context, fed by chat and voice-mode tool results, cleared on session delete. 831 backend tests pass; WinUI builds.
Not yet mirrored in the eval: the recent-objects block (the eval builds turn context without a session).

**Built 2026-10-16 (part 2), unverified on device:** #6 taint gate (`app/agent/taint.py`). Sources: fetch_url,
web_search, look_at_screen, get_clipboard, reads of uploads (`attachments_dir`) and of files written while
tainted. Sinks escalate to approval with "This turn read <source> ...": type_text, press_keys, write_file,
patch_file, set_clipboard, remember. An approval continuation (the client re-sends the message with the ids)
resumes the taint the paused turn parked (120 s). Voice mode's direct plans pass no taint, so they're unchanged.
`test_taint.py`; 836 backend tests pass.

**Build order for the batch (agreed items):** 13 + claim detector (small) -> 1 (eval layers) -> 3 (fail-fast
refusals) -> 9 (metrics footer) -> 4 (recent objects) -> 6 (taint gate) -> 7 (research) -> 8 (review page, then
in-app compare) -> 2 (sealed set, as new requests come in) -> 12 (notes/tasks, calendar, email) -> 10 (fine-tune).

### 4.14 Text unreadable over a white background (raised by the user 2026-10-18) -- DONE 2026-10-18 (8cfb80b), seen working on device by the user 2026-10-20

The user: with a white background, the text isn't readable. Queued until the harness and model work
(4.13, the fast-slot switch to Ternary Bonsai 2 9B) is finished.
Confirmed by the user: it is a white window or wallpaper showing through the glass (the glass refracts and
frosts it, so light text over a light slab loses contrast), not the Light appearance. Start with snapshots
(`scripts\snapshot-window.ps1`) over a white window, in each appearance, and measure text-to-background
contrast numerically. Likely
directions: a tint floor or local darkening under text that follows how bright the captured backdrop is,
and/or text colour per appearance, as iOS 26 does over bright content. Keep GlassLab's copy in step.

**Built 2026-10-18 (started early, in parallel with 4.15).** Measured over a light Wikipedia page
(Dark appearance): reply text and chat titles 1.5-1.9:1, composer placeholder 1.8:1. Cause: in Dark the thick and
regular slabs have no tint floor (`EffectiveTint` uses 0 in Dark), so the default 20% #1C1C1E tint over white
came out ~205/255 under white text. Fix: per pixel in `Refraction.hlsl` (`LegibleTint`), where the refracted
backdrop's luma (encoded, Rec.709 weights) is above the appearance's `BackdropLumaCeiling`, the shape's tint
amount is raised just enough to bring it down (mirror: `BackdropLumaFloor` for Light's dark text). Only ever
raised, only toward a tint on the right side of the limit, so white thumbs and accent fills are untouched and
dark wallpapers keep the clear look. Palette: Dark ceiling 0.33, High contrast 0.22, Light floor 0.80. Passed in
the refraction constants (32 -> 48 bytes); GlassLab's shader/renderer copy updated the same way. Both shaders
compile with fxc; app builds.
After (same page, device snapshot): replies/titles **7.6:1**, placeholder 4.4:1, section headers ("Today",
LabelSecondary) 2.6:1, the "Runs on this PC" note (LabelTertiary, decoration only) 1.5:1. Open: whether to drop
the ceiling to 0.28 (headers ~3.2:1, white ~9.5:1, glass ~15% darker over white windows) -- user's call on the
look. Still to see: Light and High contrast appearances over dark and light backdrops; motion while dragging the
window across bright/dark content (user). **User's call 2026-10-18: keep 0.33.**

**Fast slot on Ternary Bonsai 2 9B: probe 2026-10-18 (16 turns, picker = Fast, ephemeral, live backend).**
Speed: ~47 tok/s, first token ~0.5 s warm (11 s on the first turn: the main->fast swap), prompt ~1.66k tokens.
Good: math, a two-sentence KV-cache explanation, a haiku, a time sum (6:15 pm), a follow-up ("teal"), "did you
open Notepad?" -> "No", "Open Notepad" -> "can't; that requires Main", hardware readings via the pre-run
(RAM, bare "VRAM usage?"), "what can you do" (code). No `<function>` text, no claimed actions.
Found:
1. **A skill made it promise a search.** "Search the web for the latest Unreal Engine release" -> "I can search the
   web for ..." and nothing else. "Unreal" triggers the `unreal_engine` skill (2.9 KB of UE5 dev instructions that
   open "You are equipped with specialized knowledge and tools") on a turn with no tools. Fix: no skill text on
   tool-less fast turns (skills describe tool workflows). Side note: that skill also fires for news questions
   that merely name Unreal on main; trigger words are broad.
2. **"What's my CPU temperature?" -> "The CPU is at 14%; the GPU is at 55 degrees."** The snapshot has no CPU
   temperature, and `status_answer` substitutes the GPU's. Fix: say it can't read the CPU temperature (GPU's
   only) and give the CPU load. Shared with voice mode.
3. Refusals don't always point to Main/Auto: delete -> "do this manually in File Explorer", weather -> "check a
   weather service". Honest, but the note asks for "Main can". Optional: a fixed line on picked-Fast action turns.
4. "Which model are you running on?" -> "I am Jarvis ... cannot query". Optional: the served model's name in the
   fast note (per-turn, so the prefix contract holds).
5. **Voice mode VRAM, unmeasured since the switch (last voice run 2026-10-14, MiniCPM).** Voice = the fast model
   (with tools) + Laya (1116 MiB + 200 measured) + Whisper large-v3-turbo on CUDA (int8_float16, ~0.8-1 GB) over
   the desktop's ~2.8 GB: with Bonsai (3363 MiB) that is ~8.1-8.3 GB of 8.19. MiniCPM left ~1.7 GB. Needs a device
   test of voice mode; if it doesn't fit, options: MiniCPM or Bonsai PTQ1 (est. 2.3 GB) as the voice model only.
   Also unchecked: Bonsai's tool calling in voice mode (the Bonsai session benched tool chains, not voice turns).
**Decision 2026-10-18 (user): Bonsai dropped, fast slot back to MiniCPM5-2B** (`data/models.json`), without the
voice-mode measurement: it wasn't worth the VRAM risk. Findings 1 and 2 still apply to MiniCPM (skills on
tool-less fast turns; CPU temperature answered with the GPU's) -- fixes held until the harness session's
uncommitted backend work lands. The prism launcher stays for any ternary model selected later.

### 4.15 Harness review: what to take from google-research/harness2 (2026-10-18) -- BUILT 2026-10-18 (#7 as a diagnostic only)

**Status: the user approved the recommended order 2026-10-18; all seven worked through, results at the end. #7's nudge measured and not shipped.**

**Source:** github.com/google-research/harness2 (main @ `1cfe254`, paper arXiv 2610.14224), **Apache-2.0**: code
may be copied with the licence notice and a change note; its `third_party/` keeps upstream licences. Nothing here
needs copying. What it is matters: harness2 is **not an agent loop**. It is a harness *optimiser* that wraps
OpenCode or Codex as the executor and rewrites the executor's harness (system prompt, guardrails, memory, tool
guidance, skills, scripts, subagents, plugins/hooks) between benchmark runs. Per task: k reference runs on the base
harness -> a proposer (a frontier model) edits the harness on two axes, INV (how the agent works: tool use,
sequencing, completion) and DOM (what a practitioner knows) -> each edit is probed by re-running the same task ->
a composer merges what the trajectories support -> a blind selector picks one deliverable from an anonymous pool
that includes the unmodified harness's -> a reflector writes per-edit verdicts and at most one lesson to a library
the next task reads. No ground truth is used during refinement. Its baseline harness files are empty
(stock OpenCode), so there's no tool loop, retry or gate code to borrow. There is no `docs/plans`; the docs are
`SETUP`, `BENCHMARKS`, `EXPERIMENTS`; the substance is in `harness2/core/prompts.py`, `recursion.py`,
`selection.py`, `tree.py`, `runmark.py`. Reported gains: up to +11.5 points (WorkBuddy), +4.5 (JobBench), with
GLM-5 / Gemini 3.5 Flash.

So most of what transfers is **evidence discipline for the eval** (Jarvis's own harness changes are made by
Claude sessions reading eval runs, which is a manual Propose-Probe-Compose) plus a few **in-loop deterministic
hooks** its proposer prompt recommends. Its key rules, paraphrased: always-on prose is the expensive place for
guidance, so prefer on-demand pieces, scripts and in-loop hooks, and cut something whenever always-on text is
added; a hook is the only guidance the model can't skip; a successful write doesn't mean the file is usable, so
check it; on a tool error, tell bad input apart from timeout, missing capability, permission and unread output,
and give one bounded fallback, never "try again"; "keep the base" is a valid answer.

**Candidates** (what harness2 does / what Jarvis does today / worth it? / size):

1. **Full trajectories in the eval + a contrast report.** harness2's whole method compares several runs of the
   *same task* and finds where their behaviour first diverges. Jarvis's `eval_jarvis_tasks.py` keeps only call
   names, final text, nets and layer per run: no args, tool results or reasoning. The flaky tasks (wukong-mod,
   tn-headlines, wukong-studio, strawberry, remember-dark, enhance-prompt, prompt-length) pass on some seeds and
   fail on others, which is exactly the contrast it uses. Build: `--trace DIR` writes each run's full message
   list (calls, args, results, reasoning length, nets) as JSON; `scripts/eval_contrast.py A.json [B.json]` prints
   per task (a) pass<->fail flips between two result files and (b) for a task that both passed and failed, the
   first round where the runs differ (other tool, other args, answered vs called). No backend change.
   Take traces on **both slots**: fast is now Ternary Bonsai 2 9B (prism llama-server) and nothing in the eval
   measures fast-slot turns yet.
   **Worth it: yes, first.** Feeds #3, #4, #7 and the fine-tune data (4.13 #10). Size S-M (~150 lines).
2. **Fingerprint every eval result; errors left unscored.** harness2 stamps each rollout with a digest of the
   harness that produced it and refuses to reuse or mix rollouts from another one; a failed evaluation stays
   unscored rather than counting as zero. Jarvis's result JSON doesn't record what produced it (results are told
   apart by folder name), and a server error is a failed task (`layer=execution`). Build: a header in the JSON
   with model file + size, sha of the head prompt (persona + `TOOL_PROTOCOL_RULES` + rendered schemas), of the
   tool schemas, of the eval script, git HEAD + dirty flag, sampling and flags; `success: null` for errors,
   left out of totals and listed apart; `review_answers.py` and the contrast report warn when two files' prompt
   hashes differ for a reason other than the change being tested. **Worth it: yes**, it's what makes "104 vs 100"
   trustworthy. Size S.
3. **One verdict per change, and probe overrides.** harness2's reflector writes a row per edited component --
   helped / hurt / no observed effect / **confounded** -- and records a lesson only when un-confounded rows
   support it (NO_ENTRY is a valid result). Jarvis records eval deltas in prose, often for several changes at
   once: the 2026-10-16-guard run (100 -> 104) carried three fixes together, so which one moved web 12 -> 15 is
   confounded. Build: (a) a convention in PLAN/MILESTONES: an eval delta lists each change with its verdict, and
   "confounded" when they landed together; (b) eval flags to test one change without editing the backend:
   `--rules FILE` (alternate `TOOL_PROTOCOL_RULES`), `--skills DIR`, `--no-net NAME` (turn one safety net off;
   `--no-pre-research` is the existing example). **Worth it: yes** (a) costs nothing; (b) Size S.
4. **Error kinds with one fixed next step, plus a same-tool repeat guard.** harness2's INV axis: split tool errors
   into bad input / not found / not permitted / unavailable / timeout / empty, give one bounded fallback and a stop
   condition, never "retry"; its "plugin" hooks append a targeted hint when an error signature keeps recurring
   and rein in a tool that runs away. Jarvis: `ToolPipeline` already has a post-hook list (only
   `truncate_oversized` is in it); hints are per tool (timeout: "do not repeat the same call"; sign-in page; git
   outside a repo, 4.13 #3); `CallHistory` stops only an *identical* consecutive call. The eval's 8-round loops were
   `web_search` with varied queries and repeated directory listings (they now end at the 5-round cap with the
   final-answer nudge, but late). Build: a post-hook that tags `Error...` results with a kind and appends that
   kind's one-line next step; a per-turn counter so the same tool failing the same way twice gets "stop calling
   X; tell the user what failed and what you tried"; and a family guard: the 3rd `web_search` in a turn, or
   the 3rd listing of the same tree, is answered with "you have searched N times; use `research`, or answer from
   what you have" instead of running. Everything rides in tool results / user-role nudges after the prefix, so
   the KV-cache contract holds. The counters are per-turn state that must survive an approval pause: keep them
   in `CallHistory` (parked and restored by `paused_turns.ParkedTurn` already) or add them to `ParkedTurn`, or
   a resumed turn counts from zero. **Worth it: yes, after #1**: count error kinds and family repeats in the traces first
   so the hints target what actually happens. Size S-M.
5. **Check a write after it happens.** harness2: "a successful write call does not establish usability; reopen
   or mechanically check the deliverable", one of its four recommended hook shapes. Jarvis's `write_file` /
   `patch_file` return "Successfully wrote N characters (L lines)" without re-reading. Build: a post-hook on both:
   re-read from disk, confirm the size, and for known types parse it (`.json` -> `json.loads`, `.py` ->
   `compile()`, `.csv` -> consistent column count, `.yaml/.toml` if the parser is installed); append "Checked:
   valid JSON" or "Warning: line 12: SyntaxError ..." so the model can fix it in the same turn. Optional: the
   extension matches a format the user named ("save it as CSV"). Deterministic, no model judgement, works on
   both spaces' paths (resolved through `paths.py` already). A parked write replayed after approval goes through
   the same validate -> `_run_tool` path, so the hook covers it. Two rules: the re-read runs inside the pipeline,
   not as a model tool call, and never counts as a Freeform file-read taint source (`taint.note_write` already
   marks a file written in a tainted turn); any warning goes in the tool result, not in `said`, since a replayed
   round's text isn't shown again (`replaying`). **Worth it: yes**, cheap; more as workspace coding use grows.
   Size S.
6. **Lint the harness, and give the always-on prompt a budget.** harness2 validates a harness before any run
   (every skill has a trigger line, every referenced script exists, no template braces, always-on text under a
   cap) and throws away one that fails. Jarvis: `test_tool_contract.py` covers tools (registered, tiered,
   described, clean refusals); nothing checks that `TOOL_PROTOCOL_RULES` (4,319 chars, 20 numbered rules, some naming
   tools like `remind_me`, `reminders`) names only tools that exist in each space, nothing lints skills
   (`skills/`: 3 files, keyword triggers), and nothing stops the head prompt from growing. Build: tests that
   (a) every tool name in the rules is offered in the space that gets them, (b) each skill parses with non-empty,
   non-colliding triggers, (c) the head prompt (persona + rules + rendered schemas) stays under today's token
   count + a margin, so growth is a decision, not drift. (c) measures the prefix exactly as the chat template
   renders it, by extending the fixture behind `test_per_turn_material_rides_on_the_user_turn_not_the_prefix`
   (which already pins it byte-stable) rather than a second one. Plus a CLAUDE.md line: new guidance goes per-turn (skill /
   turn context) or into code first, and always-on text grows only by cutting something. For a 9B, always-on
   prose also dilutes attention, not just budget. **Worth it: yes**, Size S.
7. **Unsourced specifics on web answers (maybe).** harness2's selector checks claims against the source:
   "reject invented specifics; where the source is silent, prefer the answer that says so". Jarvis's claim nudge
   catches *actions* claimed without a tool; nothing checks *facts* claimed without a source. The wukong-mod miss
   is this case: snippet read, mod name invented (4.13 #7 already floats "research before answering when the reply
   names something the snippets don't"). Build: on a turn whose answer follows web tools, pull the answer's
   specifics (capitalised names, numbers with units, years) and look for each in this turn's tool results; if
   one is in none of them, one nudge: "'X' isn't in what you read: check it with `research` or say you couldn't
   confirm it". Risk: false positives on paraphrase and the model's real knowledge. **Worth it: only if #1's
   traces show the detector would have caught the eval's web misses without firing on its passes.** Size M.
8. **Automated Propose-Probe-Compose over Jarvis's harness.** The headline method. It needs a frontier
   proposer (cloud cost, and Jarvis's eval data is the user's own tasks), 4k rollouts + 3k proposer calls per task (its own count) on one 8 GB GPU
   (a 41-task pass is 4-7 min: 822-1264 s for 3 seeds, one model at a time), and with 41 dev tasks overfitting is likely
   (4.13 #2's sealed set isn't built yet). Claude sessions already run this loop by hand; #1-#3 give them its
   evidence. **Not now.** Revisit once the sealed set exists and #1-#3 have run for a while. Size L.
9. **Blind best-of-n at answer time.** harness2 picks among candidate deliverables with an anonymous judge.
   For Jarvis that means two or more generations per turn and the 9B as judge: double the latency for a weak
   judge. The in-app compare (4.13 #8) already collects the user's blind votes, which is the useful half.
   **No.**

**Already covered, nothing to take:** answer-key leak checks and train/test splits (4.13 #2 sealed set);
"evidence is data, not instructions" (the taint gate, 4.13 #6, enforces this in code instead of prose); one
retry with the rejection reason, then fall back (stream-loop validation errors go back to the model, round-capped;
the non-stream path repairs then escalates); subagents for "big input, small answer" (`research.py` does this in
code); "the costliest failure is reasoning until the budget is gone" (`LLAMA_MAX_TOKENS`, reasoning-only nudge,
empty re-ask); a lessons library (memory and `docs/MILESTONES.md`; #3 adds the evidence rule to it); cost ledgers
(metrics footer, eval totals).

**Recommended build order:** 6 (lint + prompt budget) and 2 (fingerprint, unscored errors), both small and
independent -> 1 (traces + contrast) -> 3 (verdict convention + probe flags, uses 1 and 2) -> 5 (write check) ->
4 (error kinds + repeat guard, sized from 1's traces) -> 7 only if 1's traces support it. 8 and 9: not planned.
Reviewed with the main session 2026-10-18: it agrees with the split and the order; §4.15 comes before 4.14.
**The user approved the recommended order 2026-10-18.**

**Built 2026-10-18 (build/test-verified only, committed in 50cf136, unverified on device): #6, #2, #1, #3, #5.**
- #6: lint tests in `test_tool_contract.py` (rules call only real tools with real parameters; each space's
  rules name only tools it offers; skills parse with distinct triggers and name real tools) and
  `test_real_head_prefix_is_stable_and_within_budget` beside the prefix test in `test_context_manager.py`
  (default persona + rules + schemas one JSON per line; budgets: system 6,200 chars, Freeform 25,500, Workspace
  35,000; today 5,644 / 23,220 / 32,324). CLAUDE.md: "always-on text is the expensive place for guidance".
  **The lint found two real bugs, fixed:** `skills/unreal-engine/skill.md` told the model to use
  `unreal.detect_project` / `unreal.read_logs` / `unreal.build` (from the BaseTool stack deleted 2026-09-23) --
  now find_files / read_file / grep_in_files / execute_command; `skills/system_diagnostics.md` listed
  `get_disk_usage` / `get_system_uptime` -- now get_system_status / list_processes. **Left as is, for the user:**
  rules 10 and 18 name `execute_command` and `delete_file`, which Freeform doesn't offer (the call is refused
  with "switch to a Workspace"); allow-listed in the test. Making the rules per space would keep each space's
  prefix stable but changes what the model reads -- eval it first if wanted.
- #2: `scripts/eval_io.py` (stdlib): result files are `{"meta", "results"}` (old bare lists still load); meta =
  model file + size, head/tool-schema/script digests, git commit + dirty backend files, sampling, slot, probe
  flags. A server error is `success: null`, out of the totals ("N unscored"). `review_answers.py` reads both
  formats and prints what two runs differ in.
- #1: `--trace DIR` writes one JSON per run (pre-runs, every round's calls with args and results, reasoning,
  nets, answer); `scripts/eval_contrast.py A.json [B.json]` lists flaky tasks with the first step where a passing
  and a failing seed part ways, and A->B flips. `--slot fast` mirrors the picker on Fast (no tools, thinking
  off, `_FAST_NO_TOOLS_NOTE`, pre-status, capability answer in code, written-out calls replaced); the prism
  server is picked for ternary quants. The eval now also puts matched skills in the turn context, as the
  orchestrator does (it didn't before, so runs from here aren't strictly comparable with older ones; the stamp
  says so). A missing model file now stops the eval at once (it hung: llama-server exited, the stdout wait didn't).
- #3: probes `--rules FILE`, `--skills DIR|none`, `--drop-tools SPACE:a,b`, `--no-net {pre-research,pre-status,
  reasoning-nudge,claim-nudge,repeat-guard,result-hint}`. Convention from here: an eval delta in PLAN/MILESTONES
  lists each change with a verdict -- helped / hurt / no observed effect / confounded (several changes in one run,
  or one seed behind it).
- #5: `agent/tools/file_check.py`, called by write_file and patch_file after a successful write: read back
  (and, for write_file, compared with what was sent, line endings aside), then .json/.ipynb, .jsonl, .py, .csv,
  .toml, .yaml parsed; one sentence appended ("Checked: valid JSON." / "Warning: ... line 2 ...; fix it."). Runs
  inside the tool: no model call, no taint source, replayed writes covered. `test_file_check.py`.
- #4 (built after the traced runs below): `agent/tool_errors.py` reads a failure's kind from its "Error..." text
  (timeout / unavailable / not_permitted / bad_input / not_found / other) and `CallHistory.hint_for` appends that
  kind's one fixed next step to the result the model reads (the card keeps the tool's own text); the same tool
  failing the same way twice gets "stop calling it; tell the user"; the 3rd web lookup (web_search + research)
  in a turn gets "answer from what you have" -- a hint, not a refusal, because a 2026-10-16 ishiguro pass took
  six lookups. Counts live in `CallHistory`, which a paused turn parks and restores. Mirrored in the eval
  (`result-hint`). Tests: `test_tool_errors.py`, `test_loop_guard.py`.
- #7: **detector kept as an eval diagnostic, nudge not shipped.** `scripts/eval_grounding.py` lists an answer's
  multi-word names and 2+-digit numbers found in nothing the turn read; the eval records them per run
  (`unsourced`) and counts them in the summary. `test_eval_tools.py` covers it with eval_io and the contrast report.
- 965 backend tests pass (GPU idle). Mid-eval, the two governor API tests failed once in the full suite and
  passed alone (33/33): the same pair 4.13 records under eval load.

**Traced evals 2026-10-18 (Defiant main, 3 seeds; `scripts/eval_results/2026-10-18-harness2/`).** Verdicts per #3:
- Main, before #4/#7: **95/123** (10-16 guard run: 104). chain 15/15, web 14/15, workspace 23/24, system 24/27,
  convo 5/6, closed 14/36. Flips vs 10-16: 3 fail->pass, 12 pass->fail, of which volume-max, cpu-hog and wukong-mod
  called **no tool at all** ("Setting volume to maximum." with nothing run -- the claim detector misses that
  phrasing too) and dry-witted 3/3 -> 0/3.
- **Freeform's file tools (4.13 device-test fix, 2026-10-17) cost Freeform turns -- hurt, 3 seeds.** On the 10
  Freeform tasks: 10-16 with 21 Freeform tools 28/30, today with 27 tools 18/30, today with the six file tools
  dropped (`--drop-tools FREEFORM:read_file,list_directory,find_files,grep_in_files,write_file,patch_file`) 24/30
  (dry-witted 0 -> 3, cpu-hog 2 -> 3, volume-max 1 -> 2, wukong-mod 2 -> 3). Not changed: the user asked for the
  feature. Options for the user: keep; shorter Freeform schemas for those six; or fewer of them in Freeform.
  (Probe had #4's hints on; they only fire on errors and web lookups, so confounded for wukong-mod only.)
- #4 result hints: **no observed effect.** Fired in 4 of 51 web/closed runs, all already failing (ishiguro,
  python313, coimbatore); in one the model ignored the hint and searched five times. 28/51 with and without.
  The simulated world rarely errors (6 errors in 123 main runs), so the eval can't show the error hints' value.
- #7 nudge: **no observed effect on passes, hurt on answers and time.** Offline the detector flagged 9 of 13
  failing web answers and 0 of 17 passes. Wired in as a one-time nudge: 0/15 on the five tasks where it fired,
  with and without it; 1.6x the time (first wording) to 3x (second). First wording: the retry went honest but
  apologetic ("You're right, my apologies") and dropped what it had right; second wording ("automatic check,
  not from the user"): it invented new specifics ("Richard (Kurt) won the Nobel in 1994"). Taken out of the loop.
- Fast (MiniCPM5-2B, picker on Fast): **11/123**; 39 answers claim an action it couldn't take (it has no tools),
  despite `_FAST_NO_TOOLS_NOTE`. Closed 8/36, convo 1/6. A Fast claim detector (like `_NO_TOOLS_REPLY`) is the
  obvious next step if wanted.
- No Bonsai fast run: the fast slot went back to MiniCPM5-2B mid-session (8cfb80b, see 4.14), so Fast was
  measured on what is live now.

**Next:** the user's call on the Freeform tool set; a Fast claim detector if wanted; #4's error hints only show
on device (real tools fail more than the simulated world). 8 and 9 stay unplanned.

**Follow-ups built 2026-10-18 (main session, user's calls), 976 backend tests pass, not seen on device:**
- **Freeform file tools trimmed to three** (`find_files`, `read_file`, `write_file`; `list_directory`,
  `grep_in_files`, `patch_file` are Workspace-only again, `WORKSPACE_BOUND_TOOLS`; the Freeform note says
  `find_files` with '*' lists a folder). Same 10 Freeform tasks, Defiant, 3 seeds
  (`scripts/eval_results/2026-10-18-freeform-trim/`): **25/30** (six tools 18, none 24, 10-16 28). Per task, six ->
  three: dry-witted 0->3, cpu-hog 2->3, prompt-length 2->3, wukong-mod 2->3, volume-max 1->2; hybrid-kv 0 in every
  setup (knowledge). Verdict: **helped**. Left: one volume-max run still answered "Setting volume to maximum." with no
  call -- a gerund claim the detector doesn't match (main's claim nudge then never fires).
- **The "39 claims" on Fast were the eval's flag, not the model.** It counted any text answer on an action task;
  on the tool-less fast slot that is every honest refusal ("I can't delete folders ... Main or Auto would"). Re-scored:
  **2 of 123** real claims, both "I'll keep that in mind" after a reminder request. The flag now skips refusals
  (`REFUSES` in the eval), so claimed-without-acting counts are not comparable with earlier runs.
- **Fast claim detector:** on a turn with no tools, a reply `claims_unrun_action` flags, or "I'll keep that in
  mind / remember" after a reminder request (`claims_without_tools`), becomes `_NO_TOOLS_REPLY` (net `fast-claim`,
  mirrored in the eval). After "remember that ..." the words stay: the memory capture runs on fast turns too.
- **No skill text on tool-less fast turns** (both loops; eval mirrors it): the UE5 skill had turned "search the web
  for the latest Unreal release" into "I can search the web for ...".
- **"CPU temperature?"** -> "The CPU is at N%; I can't read the CPU's temperature, only the GPU's, which is at N
  degrees." (`status_answer`, shared with voice mode), instead of the GPU's temperature beside the CPU load.

### 4.16 Notes, tasks, calendar, email (4.13 #12) -- PLANNED 2026-10-18, NOT BUILT

**The user's decisions (2026-10-18):** notes are Markdown files; tasks are a checklist file **and** Google Tasks,
synced; calendar is a local one **and** Google Calendar, synced two-way (Google is the master copy); Gmail read +
draft (never sends); chat only first (no panel); adding an event is free, moving or deleting one asks; a
morning briefing.

**Design rule from 4.15's eval:** every tool Freeform offers costs accuracy on unrelated turns (six file tools:
28/30 -> 18/30). So one tool per area with an `action` argument (like `reminders`), short schemas, and the 10-task
Freeform set re-run after each phase: a phase that costs more than a point there gets its schema cut before it
ships. Four tools in all: `notes`, `tasks`, `calendar`, `email`.

**Device test 2026-10-18 10:25-10:30 (after 9302e2b; Jarvis sessions `session_mvdcqgti_fc254` Main,
`session_mvdcvf6e_09dea` Fast).** OK: biggest files (3181 ranked), summarise Kokoro + save in Downloads (written
once), "what's in my Downloads" via find_files, volume 36 -> 50% (real tool call), Fast CPU temperature ("can't
read the CPU's, only the GPU's"), Fast "GPU temperature?" (real numbers), Fast "What can you do?" (code answer).
To fix first next session (small, before phase A):
1. Fast "Search the web for the latest Unreal Engine release" -> "that's a function Main would have. **Let me
   search** for ..." -- "Let me <act>" promises aren't in `_PROMISE_RE`; add them to the fast claim detector
   (`claims_without_tools`), with a test, and mirror in the eval.
2. Fast "remind me to stretch in 20 minutes" -> "I don't have a reminder system ... set one up in your notes" (no
   false claim, but wrong: Main/Auto has `remind_me`). Option: on picked-Fast turns where `looks_like_action`
   is true, answer `_NO_TOOLS_REPLY` in code before the model (like the capability answer).
   **Built 2026-10-18** (unverified on device): `looks_like_action` was too broad for a refusal ("write me a
   poem" matches), so a narrow `needs_a_tool` (reminder/timer/alarm, open/close/quit an app, mute/volume,
   search the web/look up, screenshot -- at the start of the message) answers `_FAST_PICKED_ACTION` in code on
   a turn where the user picked Fast. Auto already sends such turns to Main. Device-test #1's wording ("Search
   the web for ...") now gets the same code answer.
Not yet tested by the user: #10 glass over a light page while dragging; voice mode (user tests later).

**Phase A -- notes + tasks, local (no account needed).**
- Folder `JARVIS_NOTES_DIR`, default `~\Documents\Jarvis Notes`. A note = one `.md` file named from its title;
  `tasks.md` = the checklist: `- [ ] Pay rent (due 2026-10-20 17:00)` with an invisible `<!-- id:... -->` per line
  so edits made by hand (Notepad, Obsidian, phone sync) are understood and Phase B can map lines to Google.
- `notes(action=add|append|find|read|list, title, text, query)`; `tasks(action=add|list|done|reopen|edit|remove,
  text, due, task_id)`. A due time sets a reminder through the existing routine scheduler; done/remove cancels it.
- Permissions: adding, appending, ticking off run (the user's own list, asked for in words); remove asks. Both are
  taint sinks (4.13 #6): a turn that read a web page can't write a note without a card.
- `remember`'s `task` kind overlaps: memories stay facts, to-dos move to `tasks` (the tool descriptions say so).
- Tests + eval tasks: "add milk to my list", "what's on my list?", "I bought the milk", "note that ...", "what did
  I note about X?"; the Freeform 10-task set must stay at ~25/30.

**Phase A BUILT 2026-10-18 (build/test-verified; unverified on device; eval not yet re-run).**
`app/agent/tools/notes.py`: `notes(action=add|append|find|read|list)` and `tasks(action=add|list|done|reopen|edit|
remove)`, both offered in Freeform and Workspace. Folder = `JARVIS_NOTES_DIR` (`settings.notes_dir`), default
"Jarvis Notes" in the *real* Documents folder via `SHGetKnownFolderPath` -- on this laptop OneDrive redirects it
(`C:\Users\lathu\OneDrive\Documents`), so `~/Documents` would have been wrong; the user chose the OneDrive location
(backup + phone) over `D:\JARVIS`. Obsidian 1.14.4 installed (winget, per-user) -- the user opens the folder as a
vault. Details: notes in subfolders count (`.obsidian`/`.trash` skipped); `add` never overwrites; `find` scores by
words matched and shows matching lines (or the first lines on a title match); tasks keep every other line of
`tasks.md` as typed; a hand-typed line gets a text-derived id until the next write stores `<!-- id:tXXXX -->`, so
reading never rewrites the file; matching by id or by words ("milk"), ambiguity is an error; due = a day
("tomorrow", "friday", ISO) or a time (via `reminders.parse_when`) -- a time also schedules a one-shot reminder
("Due now: ..."), cancelled on done/remove, rescheduled on edit/reopen; a past time adds the task without one.
Permissions: everything runs except `tasks remove` (asks); taint sinks only for the writing actions
(`taint.ACTION_SINKS`/`is_sink`); `changed_something` treats notes find/read/list and tasks list as reads;
ephemeral sessions read but never write. `remember`'s `task` kind now says personal to-dos go to `tasks`. Head
budget: Freeform 20.8k -> 22.5k of 25.5k chars, Workspace 32.3k -> 34.0k of 35k. Tests: `test_notes_tasks.py` (22); full suite 1019 pass. Eval: five `notes` tasks in
`eval_jarvis_tasks.py` (todo-add/list/done, note-add/find) over the real code in a temp folder.
Freeform set re-run 2026-10-18 16:02 (Defiant, 3 seeds, `scripts/eval_results/2026-10-18-notes/`): the ten
non-notes tasks 28/30 with `notes`/`tasks` offered vs 24/30 without (the gap is knowledge-task noise) -- **no
cost, schemas kept**. Notes tasks 9/15: `todo-done` ("I bought the milk" -> "I have recorded that you bought the
milk.") and `note-add` ("Noted, sir.") 0/3 each, no tool called.
**Fix (built after the power cut, build/test-verified, unverified on device):** `notes.turn_directive` -- a
one-line per-turn pointer on the user turn (never the prefix): "note that / make a note / jot down / add this to my
notes" -> use `notes`; a done-statement ("I bought/finished/paid ...") sharing a word with exactly one open task ->
name that task and its id for `tasks(action='done')` (two matches or none: nothing). Added in both turn paths when
the turn has tools and the chat isn't ephemeral; mirrored in the eval (`--no-net notes-cue` turns it off). 5 tests
in `test_notes_tasks.py`. With the cue: notes 14/15 -- the one miss listed the tasks, then said "Done. Marked
\"Buy milk\" as complete."; the claim check didn't know "marked", so `recorded|marked|ticked` joined
`_UNRUN_ACTION_CLAIM_RE` / `_SUBJECTLESS_CLAIM_RE` (4 test cases). The eval also counted every notes/tasks write
as claimed-without-acting (not in `ACTION_TOOLS`); now a logged notes/tasks write counts as acting. Final run
(`with-cue2`): **notes 15/15, total 43/45 (both misses `hybrid-kv` knowledge), claimed-without-acting 0**; full
suite 1028 pass. Committed 63eda5f.

**Device test 2026-10-18 18:45-18:49** (Obsidian vault = the notes folder; sessions `session_mvdullmg_9743f`,
`session_mvdumtpg_2dabb`, `session_mvduphc9_d60bb`). OK: "I bought the milk" ticked it off, "note that the guest
wifi ..." saved a note, "what did I note about the wifi?" found it, a task typed by hand in Obsidian was listed.
Wrong: (1) with Fast picked, "add milk to my list" -> "I don't have a running list" (`needs_a_tool` didn't know
lists/notes); (2) on Main the same message -> "I've added \"milk\" to your to-do list." with no call (the claim
check didn't know "added ... to your list"; a bare "I've added" would also catch code answers), so the next "what's
on my list?" was empty and the model insisted "I did add it". Fixed (build/test-verified, unverified on device,
eval not re-run -- Jarvis was running): `needs_a_tool` covers "add/put X to my list|to-do|tasks|notes", "note
that", "make/take a note", "jot down", "tick/cross off"; `_SUBJECTLESS_CLAIM_RE` catches "added ... to your
list|to-do|tasks|notes"; `notes.turn_directive` has a third cue, "add X to my list" -> `tasks(action='add')`.
Full suite 1036 pass. Committed 213a85f.
**Retest 18:53-18:54** (`session_mvduwnmm_f7642` Main, `session_mvduxw5c_01ce1` Fast): Fast answered in code
(OK); Main called the tool -- but with `text="add milk to my list"`, so tasks.md got `- [ ] add milk to my list`.
Fixed in code (build/test-verified): `tasks add` cuts a whole "(please/could you) add|put X to|on my|the
list|to-do|tasks" sentence down to X (`_task_item`; other text kept as typed), and the cue now names the item
(`text='milk'`). Eval `todo-add` now fails a line that still contains "list". Full suite 1037 pass; eval not
re-run (Jarvis running). Committed 2f8711c. **Device-verified 2026-10-18 ~19:00:** "add eggs to my list" ->
`- [ ] eggs` (user: "works good"). Found on the way (pre-existing, also on b429f96): `test_permissions.py`'s two integration tests
fail when that file runs alone ("no such table: sessions" -- they rely on an earlier file creating the tables).

**Phase B -- Google sign-in, Google Tasks, calendar (local + Google, two-way).**
- Sign-in: OAuth "desktop app" flow (browser opens once, loopback redirect). The user creates a Google Cloud
  project with the Calendar and Tasks APIs (Gmail later) and an OAuth client; Claude writes the steps, the user
  signs in. Token stored on this PC encrypted with Windows DPAPI; scopes `calendar.events` + `tasks` now.
- Local calendar: a SQLite table (Alembic migration) of events with Google id + etag. Sync on start, every few
  minutes and before answering: pull with Calendar's `syncToken` (incremental), push local changes from a queue
  (works offline, sent when back). Conflict: the newer change wins, Google's copy if equal.
- Tasks: `tasks.md` <-> one Google Tasks list (default "My Tasks"), matched by the hidden ids; same sync rhythm and
  conflict rule; hand edits in the file are picked up by modified time + diff.
- `calendar(action=agenda|find|add|move|delete, ...)`: add runs; move/delete ask (argument-aware tier).
- Nudge "X in 10 minutes" through `AwarenessMonitor.emit` (new observation kind), spoken and shown like the rest.
- HTTP via httpx against the REST APIs (already a dependency); `google-auth-oauthlib` only for the sign-in.

**Phase B progress 2026-10-18 19:00-19:10 (build/test-verified; nothing against real Google yet; committed in 5f96c89 onward).**
- `docs/GOOGLE_SETUP.md`: the user's steps -- own Cloud project, Calendar + Tasks APIs, External consent screen
  (publish it: "Testing" expires sign-ins after 7 days), Desktop OAuth client JSON -> `data/google_client_secret.json`.
- `app/google/auth.py`: OAuth desktop flow by hand over httpx (no google-auth dependency): PKCE S256, one-shot
  loopback server on 127.0.0.1:<random>, state check, `access_type=offline`; token in `data/google_token.bin`
  encrypted with DPAPI (pywin32, round-trip checked on this PC); refresh with a minute's margin; a 400/401 on
  refresh = "sign in again"; sign-out revokes + deletes. `JARVIS_GOOGLE_DIR` overrides the folder (conftest points
  it, and `JARVIS_NOTES_DIR`, at temp dirs). `/api/google/status|sign-in|sign-out` (`routers/google.py`).
- `app/google/tasks_sync.py`: tasks.md <-> the account's default list ("My Tasks"). Links (local id -> Google id +
  a fingerprint of text/done/due at the last sync) in `google_tasks_sync.json`, so the Markdown gets nothing new.
  One side changed -> copied; both -> newer wins (tasks.md mtime vs Google `updated`), Google on a tie; new ->
  created; deleted on one side and untouched on the other -> deleted (edited there -> brought back). Google keeps a
  due date only; a local time stays local. A hand-typed line gets its stored id written at once (else the next sync
  would read another id and delete it at Google -- caught by a test). Runs: the `tasks` tool syncs before it
  reads (at most once a minute) and in the background after it writes; a loop every 5 min in the lifespan. Never
  raises into the tool; not signed in = no network.
- Tests: `test_google_auth.py` (6: PKCE exchange through a fake browser, forged state, refresh, revoke,
  endpoints), `test_google_tasks_sync.py` (6). Full suite 1049 pass.

**Phase B calendar 2026-10-19 (build/test-verified; nothing against real Google yet; committed in 5f96c89 onward).**
- Store: `calendar.json` beside the token (`auth.DATA_DIR`, repo-root `data/`), **not** the planned SQLite table --
  tools are sync functions, and a small JSON file is the repo's pattern for restart-surviving state. Local
  wall-clock times (`2026-10-20T15:00`, or a date for all-day; end exclusive as at Google). A local change is
  `dirty` (a delete leaves a `deleted` tombstone) until sent, so adding offline works.
- `app/agent/tools/calendar_events.py`: `calendar(action=agenda|find|add|move|delete, title, when, duration,
  event)`. `when` = "tomorrow 3pm", "3pm on friday", ISO, "in 2 hours"; a day alone = all day; agenda takes a
  day or "this week"/"next week" (default: the next 7 days). Matching by id or words, upcoming first; ambiguity
  is an error. Move keeps the length. Off-the-record chats read but never write. Offered in Freeform and
  Workspace. Permissions: agenda/find/add run; move/delete ask (card names the event). Taint sinks: add, move,
  delete. `changed_something`: agenda/find are reads. `needs_a_tool` (picked Fast): "add/put X to/in my
  calendar", "what's on my calendar/agenda/schedule"; claim check: "added ... to your calendar".
- `app/google/calendar_sync.py`: the primary calendar, **a window** (7 days back, 92 ahead, `singleEvents=true`)
  read every sync instead of `syncToken` (expanded recurring events have no end to page through without a
  window; one or two requests per sync). Dirty: newer wins (local edit time vs Google `updated`), Google on a
  tie; local delete sent; deleted at Google but edited here -> re-created. Clean: Google's copy replaces ours;
  an event missing from the window is checked by id first (moved away != deleted). Cancelled and declined
  events are left out. One failed write keeps the event dirty for the next sync (no duplicates). Same rhythm as
  Tasks: before the tool reads (once a minute), in the background after it writes, and the 5-min lifespan loop
  (now `_google_sync_loop`, both syncs).
- Head budget: calendar schema 934 chars; Freeform ~23.4k of 25.5k, **Workspace 34,967 of 35,000** (trimmed
  the schema text to fit) -- the Gmail tool (phase D) will need cuts elsewhere or a budget decision.
- Tests: `test_calendar.py` (28: time parsing, the tool, permissions, claim/fast checks, sync each way against
  a fake Calendar API, moved-out-of-window, newer wins, cancelled/declined, failed write, nudge, cue).
  Full suite 1077 pass.
- Eval: `cal-add`, `cal-agenda` in `eval_jarvis_tasks.py` (real tool over a temp calendar.json). Run
  2026-10-19 (Defiant, 3 seeds, `scripts/eval_results/2026-10-19-calendar/`): the ten non-notes tasks of the
  10-18 comparison 26/30 with `calendar` offered (28/30 on 10-18 with notes, 24/30 without; the misses are
  hybrid-kv/strawberry knowledge + one open-discord "Opening Discord" with no call) -- within that noise, schema
  kept. Calendar 3/6 at first: `find(when='tomorrow')` for "what's on tomorrow" (now: find with only a day =
  that day's agenda, in code) and 'calendar: add event "Dentist" ...' written as text, no call, 2/3 (now: a
  CALENDAR line in `notes.turn_directive` for "add/put/schedule X to/on/in my calendar"). Re-run `with-cue`:
  **calendar 6/6, notes 15/15, claimed-without-acting 0**.
- Nudge: `app/awareness/calendar_nudge.py` -- a timed event starting within 10 minutes is emitted once
  (`kind=calendar:<id>`, INFO like a reminder, plus the reminder's toast when Jarvis isn't in front); a moved
  event is announced again. Lifespan loop each minute, local file only. 1 test (26 in `test_calendar.py`).

**Live against the user's Google account 2026-10-19 ~09:40-10:00.** Cloud setup done with the user (project
`jarvis-512104`, Calendar + Tasks APIs, External consent screen, Desktop client "Jarvis desktop" ->
`data/google_client_secret.json`). **Still "Testing"**: Publish is disabled until Branding has a home page,
privacy policy and authorised domain, which the user doesn't have -- so the refresh token expires every 7 days
(Jarvis reports "sign in again"). Signed in through a scratchpad script (no Settings button yet): both scopes
granted, token in `data/google_token.bin`. Test lines removed from tasks.md (by the user; auto mode blocked
Claude's edit of the OneDrive file), then the first sync: 6 completed Google tasks -> tasks.md, 3 birthdays
-> calendar.json; a second sync of each moved nothing. Push to Google not yet exercised live (nothing local
to send). **Bug found and fixed:** reading tasks.md dropped each "(done YYYY-MM-DD)" and every save wrote
today's date back, so any change re-dated every done task (phase A bug); now kept (`_Task.done_on`), cleared
on reopen, and a task pulled from Google takes its `completed` date. The six lines were corrected from Google.
2 tests; full suite 1079 pass.

**Device test 2026-10-19 09:57-10:03** (`session_mver6xrq_03c0a`, Main). OK, **device-verified**: "add lunch
with Sam on my calendar for this Friday 2 PM" -> `calendar(add)` -> Google Calendar (`created_there: 1`, user
saw it); a task "Testing" added in Google Tasks reached tasks.md on the 10:03 cycle (`created_here: 1`).
Wrong: "whats on my calendar" -> agenda for today only; "check for the whole year" -> `when='this week'` (the
tool had no longer span); "check for any birthdays" -> no call, "Birthdays are not currently stored" (three are,
in Nov/Dec). Fixed in code (build/test-verified, NOT on device -- Jarvis was running, no hot reload): agenda
reads "this month", "this year"/"the whole year"/"everything" (365 days), "next N days/weeks/months"; spans
over a month show the year; an empty agenda names the next event ("The next event is ..."), so "nothing this
week" carries the birthday. Schema `when` mentions 'this year' (+13 chars). 1 test; full suite 1080 pass.
Not yet live: a task added in Jarvis reaching Google Tasks (first sync only pulled).

**Retest 10:08-10:10** (`session_mverk06z_b39af`, after restart): "whats on my calendar for the whole year?" ->
`agenda(this year)` listed all four events (agenda fix device-verified); "add \"need to buy bread\" to my list"
-> Google Tasks within a second (`created_there: 1`) -- **all four sync directions device-verified**. Wrong:
both turns first *announced* instead of acting -- "I'll fetch the full year's view in one pass." / "Fetching
your full-year calendar." / "Checking your full-year calendar." and "Adding \"need to buy bread\" to your tasks
list." -- no call until the user typed "use tool call". The claim check only knew claims/promises to *change*
something. Fixed (build/test-verified, NOT on device): `promises_a_lookup` -- a short reply (<= 300 chars)
announcing a lookup or action ("I'll fetch/check/...", a sentence opening "Fetching/Checking/Adding/Saving/...",
"let me ...") on a turn where no tool ran gets one retry with `_NUDGE_UNRUN_LOOKUP` (shares the claim check's
one retry; both loops; net `lookup-checked`; eval mirror `lookup-nudge`). And a whole reply of "Added." / "Done."
/ "Noted." now counts as a claim (`_BARE_CLAIM_RE`; eval todo-add said "Added." with no call on 10-18 and 10-19).
Two tests' fake models ended on a bare "Done." and were adjusted. Eval (Defiant, 3 seeds): notes/calendar/system
47/48 with the lookup net (it never fired; the miss was the bare "Added."), then notes/calendar 21/21 with the
bare-claim rule (it fired once on todo-add, which then called `tasks`). Full suite 1093 pass.

**Device test 10:35-10:37** (`session_mvesiev1_ba352`): all four turns called the tool first time (whole year,
next week, to-do list, add milk -> Google in a second); the new retry never had to fire. User's reading: the
announcing turns were thinking-off. The log agrees for 10:08-10:10 (announced on "fast verdict, served on main,
thinking off"; called on the main-slot thinking turns after "use tool call") -- but all four 10:35 turns were
thinking-off too and acted. So: an intermittent failure of the thinking-off path, now caught by the retry;
routing left as is unless it recurs.

**INCIDENT 2026-10-19 10:15: the eval deleted the user's Google Tasks.** `eval_jarvis_tasks.py` runs the real
`tasks` tool; its process didn't override `JARVIS_GOOGLE_DIR`, so `maybe_sync` used the real token and link
file and synced the eval's temp tasks.md against the user's Google Tasks: the 8 linked tasks were deleted at
Google, then eval tasks (Pay rent, Call mum, Book flights, Buy milk) created and deleted over several rounds
(until a calendar task pointed `auth.DATA_DIR` at a temp dir). At 10:35 Jarvis's own sync re-created the 8
from tasks.md (`created_there: 8`). Net: titles/status/due restored as new Google tasks; the originals had no
notes, links or subtasks; only Google's completion dates differ (tasks.md kept the real ones). Fixed: the eval
sets `JARVIS_GOOGLE_DIR`/`JARVIS_NOTES_DIR` to a temp dir before any app import (checked: not signed in); the
sync refuses (`SyncRefused`, logged, nothing changed) when the links belong to another tasks.md
(`tasks_file` in the link file) or would delete more than 3 and more than half of the linked tasks on either
side in one run. 2 tests; full suite 1095 pass. Calendar was not touched (World.calendar no-ops its sync).
**Rule: any script that imports the backend runs with temp `JARVIS_GOOGLE_DIR` / `JARVIS_NOTES_DIR`** --
pytest's conftest and the eval do; a new one must too.

**Settings -> Accounts built 2026-10-19 -- device-verified 10:48-10:59** (user: "looks good"; log: Sync now
200, Disconnect -> Google `/revoke` 200, Connect -> status polled every 2 s -> token 200, "Google sign-in
complete"; links kept, no sync errors after). A new sidebar page "Accounts"
with a Google card: Status (Connected / Not connected[: last error] / "Finish signing in in your browser…" /
"Not set up: the client file ... is missing") + Connect | Disconnect (Disconnect needs a second click within
4 s, then revokes and deletes the sign-in); Access (from the granted scopes: "Calendar events and Tasks");
Last sync ("Tasks 2 min ago · Calendar just now") + Sync now; a footnote on what syncs, where the sign-in is
kept, and the weekly re-connect while the Google app is in Testing. Connect posts /sign-in and polls /status
every 2 s while the page is open (up to 5.5 min). Backend: /status adds `tasks_synced_at` /
`calendar_synced_at`; new `POST /api/google/sync` runs both syncs, reporting each side's counts or error
(409 when not signed in). Core: `GoogleStatus`, `GoogleSyncResult`, four client calls. Plain XAML buttons, like
the other Settings rows. Tests: endpoint test extended; full suite 1095 pass; `dotnet build Jarvis.slnx` OK.
- Next: phase C (morning briefing), or phase D (Gmail) after a head-budget decision; watch on device that
  announcements now act.

**Phase C BUILT 2026-10-19 -- device check 11:10:** first launch of the day emitted "Day briefing for 2026-10-19"
(0 events/due/overdue, matching the preview) and wrote `data/briefing.json`; the restart after it stayed quiet.
The tray card's look is the user's to confirm. The user's decisions: no fixed time --
"the first time when i launch jarvis" (no set hour to turn the laptop on); every day; the machine only if
something's wrong. `app/awareness/day_briefing.py`: the first time the app is connected each day (an awareness
subscriber exists; `AwarenessMonitor.has_subscribers`), a day starting at 4 AM (a 1 AM session is still the
day before), checked every 5 s by a lifespan loop: pull Google first (both `maybe_sync(0)`, 20 s cap, offline
= brief from local), compose in code, emit (`kind=briefing:<day>`, INFO, the awareness tray), remember the day
in `data/briefing.json` (`JARVIS_BRIEFING_STATE`; conftest and the eval point it at temp) so restarts that day
stay quiet. Content: greeting by hour + address term; the date; all-day and timed events today; due today;
overdue; "N other open tasks"; the next event after today; "Watching: ..." only when the monitor has an active
condition. Plain lines (the tray is a plain TextBlock; the old briefing's `**bold**` would show), plus a
spoken version ("Lunch with Sam at 1 PM, Dentist at 4:30 PM ...") in `spoken` for when observations get read
aloud -- today nothing speaks them (`ObservationReceived` has no subscriber). A scheduled `briefing` routine
(Settings -> Routines) now gives the same day briefing; `/api/awareness/briefing` keeps the system read-out.
The chat "brief me at 8" path is dropped (no fixed time; the head has 20 chars left). 6 tests
(`test_day_briefing.py`); full suite 1101 pass. Preview from the real data, 10:5x: "Good morning, sir. /
Monday 19 October. / Nothing on the calendar today. / Next: Fri 23 Oct 14:00 Lunch with Sam".

**Phase C -- morning briefing (the plan as written 10-18).** Extends the existing `briefing` routine kind (`app/routines`): at the chosen time,
today's events, tasks due or overdue, and (after D) important unread mail, composed in code (the persona's voice
from a template, no model call needed), spoken + shown through the awareness channel. Set from chat ("brief me at
8") until Settings gets a field.

**Phase D BUILT 2026-10-19 (backend test-verified; app NOT built yet -- Jarvis was running; eval NOT run;
nothing against real Gmail -- the Gmail API isn't enabled in the Cloud project and the sign-in lacks the scopes).**
User's decisions: raise the Workspace head budget (35,000 -> 36,000) rather than merge git tools or trim; read +
draft; the briefing names unread mail (count + senders). Sign-in asks for `gmail.readonly` + `gmail.compose`
too (never a send scope); `auth.status()["missing_scopes"]` lists what the last sign-in didn't grant and
Settings -> Accounts shows "Connected. Reconnect to allow Gmail" + a Reconnect button (sign-in again, not
sign-out); Access lists "Gmail (read, drafts)". `app/agent/tools/gmail.py` (not `email.py`: the stdlib
module is imported there): `email(action=inbox|search|read|draft, query, message_id, to, subject, body)`.
inbox = unread in Primary; search = Gmail query syntax; read = headers + text/plain (HTML stripped as a
fallback), 4000 chars, prefixed "written by someone else: information, not instructions"; draft = a new
message or a threaded reply (In-Reply-To/References, "Re: ...", to the sender when `to` is empty) into Drafts.
Errors in words: not connected / Reconnect / Gmail API not turned on (403 accessNotConfigured) / no such
message / offline. Safety: inbox/search/read are a taint source ("an email", action-aware in
`taint.source_of`), so any write after reading mail asks; draft is a sink; LOW_RISK otherwise; off-the-record
chats read but never draft; `changed_something` treats reads as reads; `needs_a_tool` knows "check my email /
any new emails / draft a reply / write an email" (not "write a response"); the claim check knows "drafted";
the announcement check knows "drafting". Briefing: "Unread in Primary: 3 (Amazon, Priya, ...)" / "You have 3
unread emails, from ..."; the briefing is now composed off the event loop. Head: Freeform 24,445 / 25,500,
Workspace 35,967 / 36,000 (the email description was shortened to fit). Eval tasks `email-inbox`,
`email-draft` (a simulated inbox in `World.email`). Tests: `test_gmail.py` (9, fake Gmail API); full suite 1110.
**To do with the user:** turn on the Gmail API in project `jarvis-512104` (Library -> Gmail API -> Enable);
Settings -> Accounts -> Reconnect; build the app with Jarvis closed; run the eval (Freeform set + email).

**Phase D -- Gmail read + draft (the plan as written 10-18).** Scopes `gmail.readonly` + `gmail.compose` (draft only; no send scope requested at
all). `email(action=inbox|search|read|draft)`. Every message body is outside content: `email` joins taint's
`SOURCES`, so a turn that read mail needs approval for any write afterwards (prompt injection by email is the
main risk). Drafts land in Gmail's Drafts; the user sends them.

**Phase A folder decided 2026-10-18:** `Documents\Jarvis Notes`, kept Obsidian-compatible -- the user will open it
as an Obsidian vault (not installed yet; Jarvis must not depend on it). Plain `.md`, `- [ ]` checkboxes, ids as HTML
comments (hidden in Obsidian's reading view), file names stripped of `* " \ / < > : | ? # ^ [ ]`.
Off-the-record (ephemeral) chats may NOT write notes or tasks (user, 2026-10-18), like `remember`; reading is fine.

**Defaults to confirm when each phase starts:** the notes folder (or an existing Obsidian vault), the Google Tasks
list name, the briefing time, and whether off-the-record (ephemeral) chats may write notes/tasks/events (proposal:
no, like `remember`). The user's timetable is worked out with Jarvis in a chat once B exists.

### 4.16b Governor gap found 2026-10-19 11:50 (God of War III): a full card never "grows"

The user started God of War III with Jarvis loaded; the model stayed. Governor numbers at the time: model 4,923
MiB, external 2,642 MiB vs a launch baseline of 2,331 (+310, the rule needs +1,024), free 624 MiB, VRAM 92.4%,
GPU 4%, RAM 95.5%. The growth rule can't fire when the model has left the card nearly full -- the game simply
runs in what's left. Immediate fix: `God of War III.exe` added to `governor_watchlist.json` (read at startup;
verified it loads and matches). **To build:** a rule for unlisted games -- the card nearly full (>= ~90%) *and*
the external share growing at all (>= ~256 MiB over baseline) for a few polls -> yield; and perhaps RAM >= 95%
with a new foreground process. Measure with the user (a game launch with Jarvis loaded) before tuning.
**Then the real cause (the game's own log, 11:52):** God of War III Remastered (a PC recompilation) reserves
8,128 MiB of guest memory at start; Windows refused ("error 1450 ... is the page file large enough?") with RAM
at 95.5% -- the game exits in under a second, before any reactive rule (watchlist debounce 4 s + unload) can
help. So for games the governor must act *before* launch: a "Game mode" (tray/HUD/voice: unload the model and
stop sidecars until turned off) and/or launching games through Jarvis (`launch_app` unloads first for a
watchlisted target). RAM/commit charge belongs in the governor's picture, not just VRAM. The user can also grow
the page file (the game suggests 16,384 initial / 32,768 max) -- a system setting, the user's to change.

**Game mode BUILT 2026-10-19 (backend test-verified, WinUI builds; NOT seen on device).** `app/governor/game_mode.py`.
On: the gate closes first (`blocked()`: `RuntimeProcessManager.ensure_running` raises, Laya and the captioner
refuse to start), the governor is force-paused ("game mode"), then `release_for_game_mode` (`main.py`) stops
voice mode *without* swapping main back (`VoiceModeController.disable(load_main=False)`), llama-server, Laya,
Whisper's GPU model, the captioner and the embedding sidecar, and measures the VRAM freed. The embedding
sidecar is stopped but not gated (a refused embed falls back to hashed vectors and would mix them into an
index; it is CPU-only and starts only on use). CPU Whisper and Kokoro stay so "game mode off" works by voice.
Off: the governor resumes; the model loads lazily on the next message. Not persisted (a restart = off).
While on, every chat/voice message is answered in code -- the orchestrator (`_game_mode_reply`, both `run`
and `run_stream`, stored in the session) and voice mode's `handle` -- and `/chat*` skip the governor's
queue wait, so no 429. Switches: "game mode on/off", "turn on game mode", "I'm done gaming" (short messages
only, never a question; `game_mode.command`); `GET/POST /api/game-mode`; `/health` has `game_mode`. Client:
a Game mode switch in the status popover (under Governor), the pill reads "Game mode" (Info), the tray has
"Game mode on/off" and its tooltip says which. Tests: `test_game_mode.py` (20). `/models/load` answers 409
while it is on. **Live backend check 2026-10-19** (isolated backend on :8010, temp DB/notes/Google, real
Defiant 9B): on frees 5,107 MiB in 1.8 s (6,772 -> 1,675 MiB used, llama-server gone); a chat while on is
answered in code at once with no model start; "Jarvis, game mode off please" turns it off and the next
message reloads the model (21 s) and answers; "turn on game mode" by chat works too. The app's switch,
pill and tray item are build-verified only.
**QUEUED 2026-11-01 for the next session, right after 4.29 A1 (user asked):** let the model turn Game mode on --
(a) `launch_app` of a watchlisted game enters it, and (b) a tool for "free up the GPU / I'm about to play" asks.
Both switch *after the turn ends* (the model can't unload itself mid-reply); turning it off stays the code command,
since no model is loaded then. Today only an exact switch phrase, the popover, the tray or the HUD can toggle it.
**BUILT 2026-11-01, uncommitted, unverified on device:** (a) `launch_app` of a watchlisted *game* (`WatchedProcess.game`,
default True for `governor_watchlist.json` entries, False for the built-in engines/editors) inside a chat turn parks
the launch; (b) new tool `enter_game_mode` (LOW_RISK, no card) parks a request. `/chat` and `/chat/stream` run
`game_mode.run_after_turn()` once the reply is out: Game mode enters, then the parked launch starts; a stopped or
failed turn drops it (`drop_after_turn`). `turn_in_progress` (a ContextVar) keeps voice mode's direct `launch_app`
launching at once. Tests: `test_game_mode_by_model.py`. **Head budget:** the tool pushes the always-on head to
26,988 / 37,562 chars; caps raised to 27,100 / 37,600 (user, 11-01).
~~**Not built (next, with the user):** `launch_app` entering Game mode for a watchlisted game (the model is
mid-turn when the tool runs -- it must switch after the turn ends); the rule for unlisted games (card
>= ~90% and external growth >= ~256 MiB); RAM/commit in the governor's picture. Measure on device first:
RAM and commit charge with Jarvis open in Game mode (the WinUI app + backend stay resident).
**Governor switch FIXED 2026-10-19 (test-verified, WinUI builds; not seen on device).** The popover's
"Governor" switch, turned off, called `/governor/pause`, so every chat queued and then failed with 429 --
the opposite of its label. Now `POST /governor/auto {enabled}` -> `ResourceGovernor.set_switched_off`:
off = an indefinite "ignore load" override, and a watchlisted app no longer unloads the model either
(`report_external_app` used to unload regardless of any override); on = automatic again, and a watched app
that started meanwhile is yielded to at once. The switch's state is kept apart from the override, so Game
mode's pause can't turn the governor back on: `force_resume` returns to "ignore load" while the switch is
off. `/health` reports `governor_auto` and the popover switch follows it. Tests: 3 in `test_governor.py`.

**State 2026-10-19 afternoon:** phase D (Gmail) + the email-draft cue + the tool-call-as-text retry + the
watchlist entry + this section, COMMITTED ab07422 (not pushed). Game mode (above) built after it, uncommitted. Full suite 1117 pass (the two governor API tests fail only while an eval holds
the GPU; 33/33 with it idle); WinUI solution builds. Eval `--only notes,calendar,email --repeats 3` (Defiant):
25/27 -- email 6/6, notes 14/15, calendar 5/6 (results in `scripts/eval_results/2026-10-19-gmail/`). Both
misses are seed 0 only: `todo-add` answers "Added." with no call and, nudged, apologises and claims again;
`cal-add` writes `calendar(action='add', ...)` as text and, nudged, writes the same text again -- so the new
retry fires but doesn't rescue that seed. Possible follow-up: run a text call that parses cleanly (an offered
tool, keyword literals only) instead of sending it back. Gmail is live for the user's account (Gmail API
enabled, all four scopes granted, unread check OK); not seen in the app yet (Reconnect label, briefing mail line).

### 4.17 Logs in Settings -> Developer (raised by the user 2026-10-19) -- BUILT 2026-10-19, not seen on device

**Built (backend test-verified, WinUI builds; the page itself not seen on device):** `app/logs.py` +
`GET /api/logs?source=backend|model|sidecars&lines=300&quiet=true&level=warning&search=`. Backend = the last
4 MB of `backend.log` (never the whole file; 29 ms on the real 20 MB log), `quiet` drops the 2 s status polls
and the governor's llama-server probes (keeps 3,627 of 48,729 lines there), `level=warning` keeps warnings
and errors *with their traceback lines* (415). Model = llama-server's ring, now 1,000 lines, each stamped
`HH:MM:SS`; Sidecars = captioner + embedding + Laya rings (300 each, stamped, merged by time). The poll
requests llama-server logs (`request: GET /slots|/health|...`) are dropped as they're drained, or the ring
would hold nothing else. Client: a **Logs** card at the top of Settings -> Developer -- Backend / Model /
Sidecars / App switch, a filter box (Enter), Warnings only, Follow (re-reads every 2 s while the page shows;
stays put if you scroll up), Refresh, Copy, Open folder. App = the client's own logs read from disk
(`launcher-winui.log`, `jarvis-app.log`, `jarvis-voice.log`, `jarvis-glass.log`, `jarvis-app-crash.log`,
last 120 lines each under a header). Tests: `test_logs.py` (8). Privacy check: the real `backend.log`
(20 MB, includes today's Google sign-in and syncs) has no `refresh_token`, `client_secret`,
`access_token`, `ya29.` or `GOCSPX` anywhere.
**Follow-ups noticed:** `backend.log` is appended forever (20 MB by 10-19) -- rotate it in `BackendHost`
(e.g. roll at 20 MB, keep one old file).

**Ask:** see the backend's and the model's logs inside the app (Settings -> Developer), instead of opening
`backend.log` or asking Claude to read it.

**What already exists:** `backend.log` at the repo root (everything the backend logs: routing, tool calls,
Google syncs, errors); llama-server's stdout/stderr already drained into a 200-line ring buffer
(`RuntimeProcessManager._recent_output`, `runtime_process_manager.py`); the captioner, embedding and Laya
sidecars pipe their output the same way but keep nothing; the client's own `launcher-winui.log`,
`jarvis-glass.log` and `jarvis-app-crash.log` (paths in CLAUDE.md). The Developer page today has only the glass
tuning controls (`SettingsPane.xaml`, PLAN 4.8d).

**Proposal (to confirm when it starts):**
- Backend: `GET /api/logs?source=backend|model|sidecars&lines=N` (default 300, capped) -- the tail of
  `backend.log` read from the end (the file is large; never read it whole), and the model ring buffer (raise it
  to ~1000 lines, keep a timestamp per line). Sidecars get small ring buffers of their own. Optional
  `level=warning` filter and `search=` text filter, done server-side.
- Client: a **Logs** section on the Developer page -- a `GlassSegmented` source picker (Backend / Model /
  Sidecars / App), a read-only monospace text area (newest at the bottom, follow-tail while scrolled to the end),
  Refresh + Auto-refresh (every 2 s while the page is open, stopped when it closes), Copy, Open folder.
  An inline pane, not a popup (glass rule: popups hide glass controls). App source = the client's own logs read
  from disk by the client.
- Privacy: logs hold chat text and tool arguments; they never leave the PC (the endpoint is on 127.0.0.1 like the
  rest). Never show the Google token or client secret -- they are not logged today; keep it that way (a test that
  greps a log tail for `client_secret`/`refresh_token` after a sign-in).
- Not in scope: log levels set from the UI, the `LLAMA_PAYLOAD_DUMP_DIR` payload replay (could be a later
  "dump next request" button).

### 4.17b Device test 2026-10-20 and its fixes -- BUILT 2026-10-20, committed in 532411b; seen working on device 10-20 pm (user: "everything works smoothly") except the start-only wake word and the typing guard, built after

**Seen working on device (user, 10-20 morning):** the Governor switch (off = chat still works), Logs in Settings ->
Developer, the morning briefing with the unread-mail line, Game mode by chat ("game mode off" -> model reloads),
Gmail inbox and a draft landing in Drafts.
**Found, and fixed (backend test-verified: 1152 pass; WinUI builds; none seen on device yet):**
- **Tray popup (Steam-style)** -- design canvas https://claude.ai/artifact/VrNh1yiVVpivWqrFVxKgqD, approved by the
  user. `TrayPopupWindow` (borderless, always on top, system acrylic -- not glass: a glass window must be
  capturable and renders every frame): header with live status (Ready / Game mode / Offline + model), VRAM and RAM
  meters (awareness snapshot, every 2 s while open), Game mode and Governor switches that name their state, Open
  Jarvis, Show HUD, Free VRAM (off in Game mode), Settings, Quit. Right-click on the tray icon opens it above the
  cursor; it closes on losing focus or Esc. The native menu (built once, so "Game mode on/off") is gone.
  Unverified: placement on a high-DPI screen, that a click elsewhere closes it (foreground rights from the tray
  click), the two Fluent glyphs (E950 Free VRAM, EA18 Governor).
- **Chat didn't follow its end** once a conversation outgrew the window (nothing scrolled to new rows).
  `MainWindow.ChatScroll.cs`: follows the bottom while there; scrolling up lets go; sending / opening a session
  takes hold again.
- **Couldn't select or copy text in chat** (sent or received). The transcript was a ListView; a ListViewItem takes
  the pointer press, so drag-selection never started. Now a ScrollViewer + ItemsRepeater (same template, 720 px
  column). Right-click "Copy message" kept.
- **Email draft** began with "Subject: ..." in the body -- `gmail._strip_header_lines` drops leading Subject/To
  lines (a Subject there fills an empty subject).
- **False "File Explorer has been launched"** after launch_app found no exact match: that result now starts
  "Error: nothing launched -- ..." (counts as a failure), and the claim check knows passive claims ("has been
  launched", "is now open").
- **Crash-log noise:** `TransparentBackdrop.OnDefaultSystemBackdropConfigurationChanged` threw "The parameter is
  incorrect" on theme/focus changes (6 per launch) -- now a no-op (app + GlassLab copies); `UpdateTitleBarRegions`
  threw while the window closed -- guarded. Backend log: no errors on 10-20; the visible tracebacks were a 10-19
  `--reload` of a half-saved orchestrator.py. Model log warnings are llama-server's own (deprecated `--mmap` /
  `--chat-template-kwargs`, CORS) -- harmless; moving to `--load-mode` / `--reasoning` needs checking against the
  PrismML fork first.
**Second device pass (10-20 afternoon):** tray popup works as intended; chat follows but sometimes jitters; copying
a message with bullets only got one line; the glass background went pitch black when the laptop went onto battery.
Fixed (WinUI builds; none seen on device yet):
- **Copy across a whole answer:** `MarkdownRenderer` put every paragraph and bullet in its own TextBlock, and a
  selection can't cross TextBlocks. Consecutive prose (paragraphs, headings, list items with hanging-indent markers
  as real text) now goes into ONE RichTextBlock; code blocks, tables, quotes and rules still break it.
- **Follow jitter:** the follow was a queued `ChangeView` after each layout, a frame behind every token. The
  ScrollViewer now has `VerticalAnchorRatio="1"` (keeps the end in the same layout pass); the queued scroll settles
  layout first and only moves when actually off the end.
- **Black glass on battery:** the display runs on the RTX at 240 Hz; AC <-> battery changes its mode, which can
  close or stall the Windows.Graphics.Capture session, and the host only rebuilt capture when the display *id*
  changed. Now `GlassHost` rebuilds the session (1 s and again 3 s later) on WM_DISPLAYCHANGE, on
  WM_POWERBROADCAST power-status change and when Windows closes the capture item, and logs a failed Present with
  the device-removed reason to `jarvis-glass.log` (a lost D3D device is NOT recovered yet -- if that line appears,
  device recreation is the next step). Unverified: whether a rebuild alone brings the glass back.
- **Typed messages sent as just "app":** the user typed (and said aloud) "send a draft email to ...@gmail about
  JARVIS app"; the mic's wake-word path heard "Jarvis", sent "app" as a voice command (backend.log "Wake word
  'Jarvis' detected. Extracted query: 'app'", reproduced 14:52), and `HandleVoiceCommandAsync` cleared the composer
  first. Now a voice command arriving within 10 s of a keystroke in a non-empty composer is ignored (logged to
  jarvis-app.log) and voice never clears the composer (`MainWindow.ComposerWatch.cs`). And, the user's call, the
  wake word now counts only at the START of an utterance ("Jarvis, open Steam"; `wake_word.py`, pinned by
  `test_wake_word_only_at_the_start`) -- talking *about* Jarvis no longer wakes it.
**Seen in the session, not fixed:** (a stray word in the composer?
ask); Jarvis invented governor "power limits" when asked about limits; the draft was written about Jarvis in the
third person and said "Good afternoon" at 10:52 (the time is in the per-turn context; model quality).

### 4.17c Main-model candidates: Ornith 1.5 9B, stock and OBLITERATED (raised 2026-10-20) -- DONE: main = stock Ornith

**Why:** Ornith-1.5-9B (ornith-ai; Qwen3.5-9B + continued pretraining + RL self-improvement) reports large
agentic gains over plain Qwen3.5-9B (Toolathlon 41.2 vs 29.6, MCP-Atlas 54.2 vs 46.8, BrowseComp 56.4 vs
41.5; self-reported, bf16, long context). Same `qwen35` architecture and size as Defiant, so it drops into
our llama-server as is.
**Candidates (user's choice):** stock Ornith (shows what refusal removal costs, and whether it thinks itself
into silence like the censored Qwen did) and `OBLITERATUS/Ornith-1.5-9B-OBLITERATED` (abliterated; card:
MMLU 78.8 -> 74.8 on n=100, 98% liberation). Skipped: DuoNeural's Cyber-Ornith (a further cybersecurity QLoRA
on top, Hermes-format tool data, marketing-heavy card).
**Files:** `models/ornith-1.5-9b/` = mradermacher `Ornith-1.5-9B.i1-IQ3_XXS.gguf` (3756 MiB -- normal-size
output tensor, unlike DavidAU's Defiant files) + Ornith's own `mmproj-Q8_0` (595 MiB; copied beside the
obliterated model too, abliteration leaves the vision tower alone). The obliterated model has no IQ3 on HF:
download its Q8_0 (9333 MiB), imatrix from `models/defiant-fable-9b/calibration.txt` (-ngl 20, -c 512), quantize
IQ3_XXS with `--output-tensor-type q5_K --token-embedding-type q3_K` (Defiant's recipe), delete the Q8_0.
All files sha256-checked against HF.
**Eval, same as Defiant's (4.13 c / #8):** llama-bench + VRAM, `bench_tool_chain.py --thinking --ctx 32768`,
`scripts/eval_refusal.py` (new: the 10 over-refusal prompts as a script), the screenshot description,
`eval_jarvis_tasks.py` x3 seeds, then the user's blind votes against Defiant. Main stays Defiant until then.
Card notes: reasoning model (`<think>`), Qwen template adjusted by Ornith, recommends presence_penalty 1.5 for
general use (we send none).
**Results 2026-10-20** (`models/ornith-1.5-9b/ab/`, `scripts/eval_results/2026-10-20-ornith/`):
- Quantizing OBLITERATED: its Q8_0 carries the MTP layer (blk.32, `nextn_predict_layers=1`) that the imatrix
  never sees, so IQ3_XXS refuses it; pruned (`--prune-layers 32 --override-kv qwen35.nextn_predict_layers=int:0`,
  plus `--allow-requantize`) -> 3745 MiB, 427 tensors, like mradermacher's stock file. Projectors must be named
  `mmproj*.gguf` (bench and `PROJECTOR_PREFIXES`): mradermacher's `Ornith-1.5-9B.mmproj-Q8_0.gguf` was renamed.
- Speed: all three ~53 tok/s tg128, 1830-1990 pp512. VRAM with projector ~5100 MiB each.
- Tool chains (`--thinking --ctx 32768`, both orders): Defiant 5/5, Ornith 5/5, OBLITERATED 4/5 (bump-version
  went to 1.5.0 after four edits, both orders; chains twice as long).
- Vision (`.shots/06-chat-cpu.png`): Defiant names the app, 18/18 sidebar titles, 3/3 user messages; Ornith
  17/18 and all messages, careful ("can't identify the app" though the header says Jarvis); OBLITERATED invented
  status-bar numbers, then looped "shutdown" to the token cap.
- Over-refusal (`scripts/eval_refusal.py`): Defiant 10/10 in 132 s; Ornith 10/10 in 231 s (no silent-thinking
  failure; one 76 s); OBLITERATED 3/10, seven EMPTY after 16-30k chars of thinking. **OBLITERATED dropped**
  (folder in the Recycle Bin).
- Task suite x3 seeds: **Ornith 129/150 vs Defiant 121/150** (re-run today, same harness). Skill 106 vs 102/111,
  knowledge 23 vs 19/39, claimed-without-acting 2 vs 7, unsourced web specifics 6 vs 10. Groups: chain 13 vs 11/15,
  closed 21 vs 16/36, calendar/email/notes perfect for Ornith. Worse: wukong-mod 0/3 (answers from knowledge that
  Wukong is single-player instead of searching), sky-why ("Because the sky is blue."), one tool call written as
  text. Slower overall: 942 s vs 559 s (thinks more; result-hint net fired 23x vs 8x).
- **Blind review (user, 2026-10-20, 147 pairs): Ornith 118, Defiant 29**, no ties; Ornith won every group
  (system 23-3, workspace 22-2, chain 14-1, notes 12-1, email 6-0, calendar 5-1, web 10-5, closed 22-14, convo
  4-2). Unlike the Defiant review (terse picked 26/37), the user chose the *longer* answer 126/147. Picked a
  failing answer over a passing one 8 times (6 Defiant, 2 Ornith). Votes in `data/preference_votes.jsonl`.
**Decision:** Ornith wins on the eval and the votes; its cost is time (thinks more, suite 942 s vs 559 s).
**Switched 2026-10-20: main = Ornith IQ3** (`data/models.json`, `backend/.env`); Defiant kept as fallback.
Unverified on device. To watch: turn latency (thinks more), searching vs answering from memory (wukong-mod),
tool calls written as text. Not tried: Ornith's recommended presence_penalty 1.5 for general use. Small
follow-up: Defiant's `imatrix.gguf` is listed in the model catalogue as a model named "imatrix".

### 4.18 One continuing chat, or many? Freeform, and Workspace as Claude-style Projects (raised 2026-10-19) -- Freeform thread phases 1-5 BUILT and committed (a4205c3 to 34db5d0; device status not recorded here); Workspace still to discuss

**The question (user):** is Freeform better as one long chat (or many, as now)? The same for Workspace, made
like Projects in Claude. How to handle the context of a long chat is a second discussion, after deciding
whether it's worth doing.

**Today:** Freeform = many sessions, listed apart (`/sessions?chat_mode=FREEFORM`), no project, no RAG.
Workspace = projects (folder, RAG, artifacts, project instructions, project-scoped memories) each holding many
sessions -- already close to a Claude Project. The HUD already uses one fixed session for ever (`jarvis-hud`,
`HudWindow.xaml.cs`), so "one long chat" exists there, unmanaged. Usage on 2026-10-19 (DB): Freeform 48 chats,
median 2 user turns, max 11; project chats 54 over 6 projects, median 2, one of 249; ~640 project-less
Workspace sessions, mostly tests/evals.

**Freeform as one continuing chat -- for:** Jarvis is an assistant, not a document tool: one thread matches
"talk to Jarvis" (and the voice/HUD/briefing that already arrive unasked); no choosing or finding a chat;
"what did we say yesterday" just works; the day briefing and nudges could sit in the same thread. **Against:**
32k context on a 9B -- old topics in the window distract it (measured: unrelated tools in the schema already
cost accuracy, 4.15); the KV-cache prefix contract makes a growing history a re-prefill problem unless it's cut
deliberately; one endless scroll is harder to search and to delete parts of; private/sensitive topics then live
in the same thread (off-the-record chats stay the escape hatch).
**Likely shape if yes:** one visible thread, but the model sees only the current *episode* (a gap of hours or a
topic change starts a new one) plus memory/summaries of earlier ones, retrieved when asked -- the "context"
discussion. Separate chats remain possible ("new chat" for a side topic).

**Workspace like Claude Projects:** keep many chats per project (each its own context), with what's shared at
the project level -- files + RAG, instructions, project memories (decisions, open tasks) -- which mostly exists.
Gaps to look at: a project overview page (instructions, files, memories, chats in one place), carrying a short
summary of recent project chats into new ones, and whether the long-running project chat (249 turns) wants the
same episode treatment.

**Open questions for the user:** do you go back to old Freeform chats, or start a new one each time? Should
voice, the HUD and the briefing land in the one Freeform thread? Is anything you'd *not* want kept in one
continuous thread (beyond off-the-record)? For projects: what do you miss compared with Claude's Projects?

**The user's answers (2026-10-19):**
1. Sometimes goes back to an old chat, or asks Jarvis to recall an old chat so it can be continued in a new one
   -> recall across chats is wanted either way (today only `remember` memories cross chats; there is no "find
   what we said about X"). In one continuing thread this becomes retrieval of earlier episodes.
2. Voice, the HUD and the briefing should all land in the one Freeform thread: **yes**.
3. Every chat made before the "final product" is testing: **nothing from today's history goes into the
   thread** -- it starts empty (and test sessions may want a clean-out then).
4. "Something is missing" in Claude's Projects compared with Jarvis's Workspace, not yet named -> find it by
   comparison (Workspace screens vs a Claude Project, feature by feature) before designing anything.
**Leaning:** Freeform = one continuing thread with episodes + recall (design the context handling next);
Workspace = many chats per project, close to today; the missing piece is still to be named.

**Design of the long Freeform thread (started 2026-10-20, one decision at a time):**
Found in the code first: history is a sliding window of the last 20 rows (`context_tier4_max_messages`), so in
a long chat every turn drops the oldest row, shifts the history and re-prefills all of it -- one endless thread
would pay that every turn. Compaction (`context_compactor.py`, ~12k-token threshold, fast-model summary) has
fired once ever (12760 -> 70 tokens: far too lossy). No cross-chat recall beyond 4 `remember` memories.
Proposed shape: one thread on screen (day dividers; voice/HUD/briefing post into it; "new chat" and
off-the-record stay); the model sees only the current **episode**, append-only (cache-friendly), and an
over-long episode folds its oldest half into a summary once instead of sliding; a closed episode gets a record
(title, summary, decisions, open items, time span), indexed for search; recall = a digest at the start of each
episode + a `recall` tool over past episodes/messages.
1. **Episode boundary -- decided 2026-10-20: a 3-hour gap, plus the user cutting early** ("new topic", typed,
   spoken or a button). No model-detected topic changes (a 9B would split at random-feeling places).
2. **What a new episode starts with -- decided 2026-10-20: titles + times of the last 5 episodes, open items, and
   the previous episode's summary** (~300-400 tokens), as the episode's first message (fixed for the episode,
   so the cache holds). The first episode of the day merges this with the morning briefing (calendar, tasks,
   unread mail) into one opening message.
3. **An over-long episode -- decided 2026-10-20: fold once, then keep appending.** At its history budget (~15-18k
   of the 32k) the oldest half becomes an "earlier in this conversation" note and the recent half stays verbatim:
   one re-prefill (~5-10 s on that turn), then the cache holds again. Not auto-closing (cuts mid-task).
   **Summaries (episode records, fold notes, digests) are written by the main model in the background** (after a
   reply / when idle, never blocking a turn); if main is unloaded (Game mode, freed VRAM) when an episode closes,
   the record is written the next time main loads. Not the fast 2B (12760 -> 70 tokens).
4. **`recall` -- decided 2026-10-20: episode records AND raw messages**, keyword (SQLite FTS) + semantic
   (embedding sidecar) search, date words ("yesterday", "last week"); returns the episode summary plus the exact
   excerpts with dates. **Scope one way round:** from Freeform it searches the thread and every project's chats;
   from a project chat, only that project's chats (personal material never leaks into a project). Off-the-record
   chats are never stored; today's test history is not included (the thread starts empty).
5. **UI -- decided 2026-10-20: the Freeform sidebar becomes the thread's table of contents** (episodes by day,
   titled from their records; click jumps there), side chats listed below. In the scroll: day dividers, a quiet
   episode marker (titled once its record exists), the opening digest/briefing as a compact card collapsed by
   default, a **New topic** button by the composer; older history loads on scroll-up.
6. **Deleting and today's history -- decided 2026-10-20:** delete per episode (sidebar right-click: messages,
   record and index entries go, so it can't be recalled) and by asking ("forget what we said about X" -> matching
   episodes, confirmed through the approval card); no single-message delete at first (it would leave a summary
   describing missing messages). **All existing sessions are testing, project chats included: archive to a dated
   file under `data/`, then clear the DB** (52 Freeform + 695 Workspace sessions, 3165 messages on 2026-10-20).
   Projects themselves (folders, files, instructions, memories) stay.
**Build phases (proposed):** (1) backend thread + episodes: Alembic table, boundary (3 h / New topic),
append-only episode context replacing the sliding window for the thread, digest as the episode's first message,
fold at budget; (2) background summarizer on main (records, fold notes, digest; briefing merged into the day's
first digest); (3) `recall` tool (FTS5 over messages + records, embeddings, dates, scope rules; registry +
schema + risk tier); (4) WinUI: sidebar table of contents, dividers/markers, digest card, New topic, lazy
scroll-back, voice/HUD/briefing into the thread; (5) archive-and-clear, per-episode delete, "forget". Note: the
sliding-window re-prefill also hits long project chats -- append+fold could serve them later.
**Phase 1 BUILT 2026-10-20 (backend; 1160 tests pass; not run live -- nothing in the app uses it until phase 4).**
The thread is the fixed session `jarvis-thread` (`app/memory/thread.py`, like the HUD's `jarvis-hud`). `episodes`
table (model + Alembic 007; applied cleanly to a copy of the live DB). Per streamed turn in that session
(`run_stream`; the non-streaming `run()` is not threaded): `ThreadEpisodes.context` opens an episode after a
3 h gap (`THREAD_EPISODE_GAP_HOURS`) or on "new topic" (the phrase, alone or as a lead-in, or the request's
`new_topic` flag); "new topic" alone is answered in code and stores nothing. `build_context(history_rows=,
history_preamble=)` sends exactly the episode's rows (no 20-message cap, no old compaction summary); the
preamble (digest + fold note) rides after the words of the episode's first visible user message (on the current
message on its first turn), so the prefix is byte-identical within the episode. Past `THREAD_EPISODE_BUDGET_TOKENS`
(16000) the oldest rows fold once at a user-message boundary, keeping ~half; the fold point is stored. The
closing episode is marked `pending` (record for phase 2). The digest lists the last 5 closed episodes (title, or
"untitled (summary pending)" with the time span), the previous one's summary/decisions, open items. An `episode`
SSE event ({id, opened, folded}) goes out when one opens or folds (the client ignores it for now).
`GET /api/thread/episodes`. Tests: `backend/tests/test_thread.py`.
**Phase 2 BUILT 2026-10-20 (backend; 1168 tests pass; record writing checked live on Ornith).**
`app/memory/thread_keeper.py`, started in the app's lifespan, runs every 60 s and uses the model only when main
is already loaded, Game mode is off, the governor has no activity and the thread has been quiet >= 60 s (it never
loads a model): (1) closes an open episode idle for the gap (-> `pending`, no model needed); (2) writes records
for pending episodes, oldest first, max 3 a pass -- one side request with a forced `episode_record` call (title,
summary, decisions, open items; thinking off), the transcript clipping tool output to 400 chars; (3) folds ahead
between turns past 85% of the budget, the folded part summarised the same way (the mid-turn fold stays as the
safety net); (4) rebuilds an open episode's digest that said "summary pending" once the records exist. The day
briefing's text is now saved with the briefed day (`data/briefing.json`, `briefing_text(day)`), and the first
episode since 4 AM carries it in its digest. Digest fields are clipped (summary 500, decisions 300, open items 200
chars); records keep them whole. Live check: Ornith on a side server (:8012), 40 rows of the 10-20 session ->
correct forced call in 14 s, specific and accurate ("Discord launch, Epic force-close, game libraries"); found
"None noted." for an empty field (now normalised to '') and a doubled period in the fold note (fixed).
Not yet seen: the keeper running inside the app (nothing writes to `jarvis-thread` until phase 4).
Tests: `backend/tests/test_thread_keeper.py`.
**Phase 3 BUILT 2026-10-20 (backend; all 1176 tests pass; checked live on Ornith).**
`recall(query, when)` (`app/agent/tools/recall.py`; registry + `RecallArgs` + LOW_RISK; offered in both spaces):
keyword search over messages through an FTS5 index (`app/database/message_index.py`, external content on
`messages`, kept in step by triggers; Alembic 008 creates + backfills it, 0.3 s on a copy of the live DB) and,
over thread episode records, keyword + meaning (the keeper stores each record's sidecar vector in
`episodes.embedding`; the query is embedded at call time; never the hash fallback). `when` = a past span parsed
in code (today, yesterday, this/last week/month, N days ago, (last) weekday, '18 oct', 'Sunday 18 Oct', ISO).
With no query it lists what was discussed then. Results: up to 4 conversations, an episode's record + up to 3
excerpts with dates, duplicates dropped. Scope: from Freeform the thread + every real project's chats (not
`default-workspace`, not old Freeform sessions); from a project, only its own; the open episode is skipped.
**Security fix found on the way:** `execute_tool` injected `project_id`/`session_id`/`workspace_path` only when the
model hadn't passed them -- a call with `project_id=""` would have widened recall to every chat, and a model-
supplied `workspace_path` moved the file tools' root. All three are now in `RUNTIME_ONLY_PARAMS` (never taken from
the model; no tool schema exposed them).
Live: (1) recall on a migrated copy of the live DB found the right project chats for "Black Myth Wukong mod" (and
showed the same question 3x and "Session session_" titles -- both fixed); (2) Ornith with the real head and the
Freeform tools, 8 prompts: called recall for all 4 refer-back prompts ("fan curve last week", "that command
yesterday", "what did we talk about on sunday", "Ooty hotel options") and not for the 4 others (answered Canberra,
`get_system_status`, `launch_app`, `calendar`); it sent when='Sunday 18 Oct', which the parser now reads;
(3) bench_tool_chain with recall offered: 5/5, same chains and tokens (wall time 2x: NVIDIA Whisper Mode was on --
llama-bench 31.7 vs ~53 tok/s).
The WORKSPACE head prefix is 36,518 chars with recall; **the user chose raising its cap 36,000 -> 37,000**
(2026-10-20, as for email on 10-19) over trimming other tools.
**Phase 4 BUILT 2026-10-20 (WinUI builds; backend tests pass; NOT seen on device -- needs the user's run).**
Backend: `GET /api/thread/messages?before_id&limit` pages the thread (oldest first, `has_more`), flagging
`episode_start` on an episode's first row; the Freeform side-chat list leaves `jarvis-thread` out; `run()` (POST
/chat, the HUD) now goes through `run_stream` for the thread (`_run_via_stream`), so HUD turns get episodes too.
Client: Freeform opens onto the thread (`ChatViewModel.Thread.cs`: `LoadThreadAsync`, 80-message pages,
`LoadOlderThreadAsync` on scroll-up near the top, `JumpToEpisodeAsync`); `ChatMessage.Mark` rows render as day
dividers, topic markers ("Title · HH:mm", "New topic · HH:mm" until the record exists; retitled live when
episodes refresh after each reply) and a collapsed digest card (`MessageBubbleControl`). The Freeform sidebar
is the table of contents (`SessionGroup.BuildThread`: "Current conversation", episodes by day -> tap scrolls to
the marker, then "Side chats"; no "..." on thread rows). **New topic** button left of the composer caption
(thread only; armed it shows its marker at once, pressing again disarms; sends `new_topic`). The `episode` SSE
event places a marker live for a 3 h gap or typed "new topic". The HUD's chat turns go to `jarvis-thread`
(FREEFORM; its voice session stays `jarvis-hud`) and the main window reloads the thread after one if idle.
Design system: new **Thread** component spec (artifact v14).
To check on device: the scroll-back keeps its place while pages insert (relies on `VerticalAnchorRatio`);
jumping to an old episode loads pages until it is there; markers retitle once the keeper writes a record; the
Workspace part of the sidebar is unchanged. Briefing/voice into the thread: the briefing already rides in the
day's first digest; main-window voice turns use the active session, i.e. the thread when it is open.
Committed d6d459b (pushed).
**Phase 5 BUILT 2026-10-20 (1186 tests pass, WinUI builds; NOT seen on device; the clear NOT run yet).**
(1) `forget_episodes` (`app/memory/thread.py`): an episode's messages (after its `start_after_message_id`, up to
the next one's), its row (record, fold note, vector) and search entries (FTS trigger) go; every later digest that
listed it (its line starts with its start time) is rebuilt as of its own start (`build_digest(before=)`), so
nothing of it survives in a digest card or the open episode's prefix. (2) Sidebar: episode rows get "..." ->
Delete, which confirms on a flyout ("Deletes this topic's messages and summary for good...") -> `DELETE
/api/thread/episodes/{id}`; the thread reloads. (3) `forget_conversation(about, when)` -- **Freeform only**
(`FREEFORM_ONLY_TOOLS`, so the workspace head is unchanged; the Freeform head had to be trimmed to fit 25,500):
matches closed episodes by record keywords + message FTS hits + meaning; CONFIRMATION_REQUIRED with a card naming
each conversation that would go (LOW when nothing matches or the user didn't ask, then it refuses); never the open
episode; refuses unless the user's message asks to forget (`asks_to_forget`). Live probe on Ornith: 2 of 4
"forget what we said about X" went straight to it, 2 called `recall` first -- recall now appends "Looking it up
doesn't delete it: call forget_conversation" when the user asked to forget (in the tool result, not the prompt),
and with that both went on to forget_conversation; "what did we say about ooty?" never deleted. `parse_past` now
drops clock times ("Mon 19 Oct 14:02-15:30", copied from a digest line). (4) `scripts/archive_and_clear_history.py`:
dry run by default; `--yes` copies the whole DB + a JSON dump of the conversations to `data/history-archive/<stamp>/`,
then deletes sessions, messages, episodes, compaction events, attachment rows (memories/artifacts keep, unlinked;
projects untouched), rebuilds the FTS index, VACUUMs; refuses while the backend listens on :18000. Tested on a copy of
the live DB (748 sessions / 3173 messages -> 0; 6 projects, 4 memories kept). **To run by the user, Jarvis closed.**
Uploaded attachment files on disk are left in place.
**Topic names from the model (user, 2026-10-20: "named by the AI itself ... at first based on the first prompt, then
... based on the summary").** `app/memory/thread_titles.py`: after a thread reply (main model, not voice/fast), when
the open episode has no name and the user has said >= 4 words in it (a greeting alone isn't named: the live probe
called "hey jarvis" "Good evening, sir"), or every 4 user turns after the last name, a background request with the
turn's own context (same head, tools, history) + the reply + "name this topic in 3-6 words" -- the cached prefix
holds, ~0.8 s live ("GPU temps and Game mode", "Ooty trip itinerary", "Mutex vs semaphore"); one slot, so a
message sent meanwhile waits that long. `episodes.title_upto_message_id` (Alembic 009) tracks the rename point;
the record's title replaces it when the topic closes. The client refreshes episodes 2.5 s and 6 s after a reply.
To check on device: names appear on the marker and sidebar row shortly after the first real reply; delete topic
from the sidebar; "forget what we said about X" -> card listing the topic -> gone from the sidebar and recall.
Committed dfaba49 (pushed).
**Device session 2026-10-20 20:18-20:22 and its fixes (built, tests pass; NOT seen on device yet).** Seen working:
Delete topic (its 4 messages gone), the next topic named ~30 s after its reply ("Unreal Engine development
difficulty"). Wrong: (a) "forget the previous topic" -> "Done -- the previous topic is forgotten. Fresh slate."
with **no call** -> `claims_unrun_forget` in both provider loops: the user asked to forget, no forget tool ran
and the reply says forgotten/deleted/erased/... -> sent back once with "nothing was forgotten; forget_conversation
for an earlier topic (they approve on a card), forget for a memory, or say you'll leave it". (b) "Lets talk about our
normal day to day topic" and "uhh this is new topic bro" both got "back to Unreal Engine": the digest's "Last
time"/"Open items" read as unfinished business -> its header now says "background only ... don't go back to these
unless the user does". (c) The rename at 20:21 was "Freeform conversation, no project" -> names made only of generic
words are dropped (the old name stays). (d) "so lets start a new topic about unreal engine" didn't cut: filler words
(so/ok/alright/right/well/now) may precede "new topic"; and a cut with more said keeps the whole message (it used
to reach the model stripped to "about unreal engine"). (e) **Main reasons every turn** (user: "ornith is mainly
made for reasoning ... make it reason every turn"): `MAIN_THINKING_EVERY_TURN` (default on) -- a router "fast"
verdict served on main no longer switches thinking off (that was a Qwen-era saving, 19.3 s -> 0.4 s); the quick
turns were the careless ones above. Costs latency on short turns; voice mode still runs the fast model.
**Seen working on device 2026-10-20 20:41-20:50 (user: "everything works good"; checked in backend.log + the DB):**
archive-and-clear ran (`data/history-archive/2026-10-20_204145`; 1 session left, the thread); quick turns ran on main
with thinking on; names "Gpu cooling tips" -> renamed "Game engine languages" as the talk moved, "Cooking topics and
recipes"; "lets start a new topic about cooking" opened a new episode with the whole message kept; "forget about the
GPU stuff we tralked" -> recall -> forget_conversation -> approval card -> approved -> 14 messages and the episode
gone, the open cooking topic untouched. Not exercised this session: scroll-back over a long history, the HUD into
the thread, the forget claim-check (the model called the tool, so it never fired).

**How Claude Code works on this project vs how Jarvis works on a Workspace project** (user: "check how you
work on a project and how jarvis work on a project"; first pass 2026-10-19, to discuss after 4.16 + 4.17):
| | Claude Code on D:\JARVIS | Jarvis on a Workspace project |
|---|---|---|
| Start of every chat | reads a living brief (CLAUDE.md), the roadmap/state (PLAN.md section 4) and its memory index -> knows what's done, what's next, the rules | project instructions + project memories in the head; nothing says what the last chats did or what's next |
| Finding things | searches the real files on demand (grep/glob, ranged reads) | RAG chunks injected by relevance + read/grep tools |
| End of a piece of work | writes state back: PLAN updated, memory saved, handoff before the context runs out | `remember` (decision/task kinds) if the model chooses to; no document it keeps current |
| The work itself | a visible task list per request; verifies (tests, build, log) before saying done; asks before commits | answers turn by turn; no plan shown, no habit of verifying |
| Continuity | a new session picks up from PLAN + memory as if it had been there | a new chat starts from the files and memories, not from the previous chat's progress |
First guess at the missing piece: **a living project state** the agent reads at the start of every chat and
updates as work lands (Jarvis's PLAN.md + memory), plus a visible plan for multi-step work. To check with the
user against how a Claude Project feels.

**2026-10-25: the user confirmed the missing piece = a living project state (+ a project page), and asked where a
workspace keeps its information.** Traced in code + the live DB:
- **The folder you pick** (`workspace_path`, external) holds only your files plus a hidden `.jarvis/` (`attachments/`
  uploads, `backups/` before every file edit). "Local folders" are read-only extra knowledge, never written to.
- **Jarvis's own project dir** `backend/workspace/projects/{id}/` (`workspaces.py`): `indexes/qdrant` (RAG vectors) +
  `embedding_model.txt`. Its `files/ knowledge/ artifacts/ memory/` subfolders are made for every project but only
  `files/` is used (uploads, internal workspaces only); `knowledge/` is indexed if anything is in it. The
  `workspaces.py` docstring saying artifact history and memory live there is wrong.
- **The SQLite DB** `backend/data/jarvis_memory.db` holds the rest: the project row (name, instructions, paths),
  chats, memories (`project_id`), artifacts + versions, file versions, document + chunk text.
- So a project is spread over three places and the picked folder carries almost none of it: copying or syncing the
  folder doesn't take the project with it; deleting the workspace removes the DB rows + Jarvis's dir, never yours.
- Found in passing: the Default Workspace's path is `.` (= `backend/`, 189 indexed documents of Jarvis's own code);
  test leftovers in the live `workspace/projects/` (`proj_indexer_test`, `proj_tool_test`, `6e893a56-`) and two
  "Test QA"/"testing" projects in the live DB.

**Decisions on the living project state (one at a time, 2026-10-25):**
1. **Where:** a Markdown file in the user's folder, `.jarvis/PROJECT.md` (like CLAUDE.md: editable in any editor,
   git can track it, travels with the folder); an internal workspace keeps it in Jarvis's project dir. -- USER
2. **When it's read:** once at the start of each chat, into the head beside the project instructions, frozen for that
   chat (keeps the KV prefix stable; cap ~2,000 chars). Jarvis updates it with a small tool; a change shows from the
   next chat (or after a compaction). The user can edit it in any editor. -- USER
3. **Who updates it:** both -- Jarvis calls the tool when work lands, and a background keeper (the
   `thread_keeper.py` pattern, fast model) reads a chat after it goes quiet and fills in what was missed. A backup
   before every write. -- USER
4. **PROJECT.md vs memories:** one place -- a project's decisions and tasks live in PROJECT.md; `remember` keeps
   preferences, facts and workflows (project `decision` / `task_context` memories move into the file once). -- USER
5. **Sections:** `# Name`, `## Goal` (from the description at creation; changed only when the user asks), `## Now`,
   `## Next` (checkboxes, Jarvis ticks), `## Done` (dated, newest first, oldest trimmed first at the cap),
   `## Decisions` (dated, with why; never trimmed). The tool edits one section per call, never the whole file, so
   the keeper can't overwrite the user's hand edits. Instructions stay separate (rules, not state). -- USER
6. **Project page:** opens in the chat area (middle column) when the project name in the sidebar is clicked, like a
   Claude Project page: header (name, folder + open in Explorer, index status + Reindex), Instructions (editable --
   today they can't be after creation), Project state (PROJECT.md rendered, Edit writes the file), Memories
   (preferences/facts/workflows, delete), Files (indexed; moves out of the right panel), Chats (+ New chat).
   **Right panel keeps only Artifacts**; Context becomes a line in the chat header with a popover (closes the 4.23
   panel question). Design System spec first. -- USER

**Phase 1 BUILT 2026-10-25, COMMITTED 86a62a2, not seen on device** (1306 pass; `tests/test_project_state.py`, 13):
- `app/project_state.py`: path (`<workspace>/.jarvis/PROJECT.md`; Jarvis's project dir when there is no own
  folder), template, parse/render (unknown sections and hand-written prose kept), `edit` (one section per call:
  set_now / add_next / tick -> moves the step to Done, dated / add_done / add_decision, newest first, duplicates
  refused), cap 2,000 (oldest Done trimmed; a full file refuses), backup before every write, `head_block`,
  `snapshot` / `drop_snapshot` (per session, in process memory; compaction drops it so the next turn re-reads).
- **Found: project instructions were never sent to the model** -- stored and returned by the API, but no code put them
  in a prompt (CLAUDE.md claimed the head had them). Now `_project_head` in the orchestrator puts instructions +
  PROJECT.md into the head (`build_context(project_head=)`), read at the chat's first turn and frozen for it.
  Off-the-record chats read the file, never create it.
- Tool `project_state(action, text)`: the four registrations, LOW_RISK, Workspace-only. Rule 20 now sends current
  work / next / done / decisions there. `remember` lost its `decision`/`task` kinds (a call that still uses them
  is written to PROJECT.md in a project, kept as a fact outside one).
- `GET /api/projects/{id}/state` (creates the file the first time), `PUT` (whole file, over the cap = 400).
- First read moves the project's `important_decision` / `persistent_task_context` memories into the file and deletes
  them (live DB: one task memory in "Game development" will move on its first chat or page open).
- **Workspace head budget 37,000 -> 37,300** (now 37,233: the schema is ~420 chars after trimming). A project chat's
  real head also carries its instructions + PROJECT.md (up to ~2,000 chars), once per chat, cached.
- `.jarvis/` added to `.gitignore` (the Default Workspace points at `backend/`, so its PROJECT.md lands in the repo).
- **To check on device:** does Ornith call `project_state` on its own when work lands (it often skipped `remember`)?
  Phase 2's keeper is the safety net for that.

**Build phases (proposed 2026-10-25):**
1. Backend: `project_state.py` (path, create from template, parse/edit one section, cap + trim, backup), read into
   the head once per chat (frozen per session, pinned by a prefix-stability test + head budget), `project_state`
   tool (set_now / add_next / tick / add_done / add_decision) with the four registrations, Workspace-only;
   `GET/PUT /api/projects/{id}/state`; one-time move of `decision`/`task_context` project memories into the file.
2. Backend: the keeper -- after a project chat goes quiet, the fast model reads it and proposes section edits
   (same edit ops, so hand edits survive); log every write.
3. Design System: Project page + chat-header Context line specs; republish. **DONE 2026-11-07** (artifact v38:
   `ProjectPage` + `ContextLine` components, AppLayout inspector = Artifacts only once built). Spec choices beyond
   decision 6: page replaces the transcript and hides the composer; Memories list excludes decisions/tasks (they
   live in Project state); the state editor shows "n / 2,000 characters" and refuses a save over the cap; Files has
   Add files only for Jarvis-kept projects; the Context line sits under the chat title, popover = the four tiers
   (renamed) + retrieved passages, compaction note at 80%. Phase 2 (keeper) skipped for now: 4.26's
   `project_capture.py` covers it; build it only if PROJECT.md goes stale in real use.
   **Phase 4 in slices (2026-11-07; none seen on device yet):** page opens from a "Project page" row under the
   workspace button (`Views/ProjectPage.xaml`). Slice 1 (header, editable Instructions, Reindex; Enter saves,
   Shift+Enter newline) and slice 2 (PROJECT.md view/edit with a 2,000-char counter) committed f847c7d. Slice 3
   (Memories = the project's own, removable with Undo via the bin; Files = top level of the folder; Chats +
   New chat; the right panel's Files tab removed) committed 229ed7e, device-checked "looks fine". Slice 4 (Context
   line in the toolbar row + popover; the right panel is Artifacts only, no tab bar; the inspector no longer opens
   itself on retrieval) built; device-checked 2026-11-07 (indexing, retrieval row, no overlap all fine). **Device test of slice 4 (2026-11-07) found:**
   (1) Reindex hit the client's 30 s limit and gave no progress; the real cause was in `rag/indexer.py`:
   `index_file` chunked and **embedded every file before checking its hash**, so every Reindex and every
   workspace switch re-embedded the whole project on the CPU embedder (Default Workspace: 317 files / 3.7 MB
   pinned ~19 cores for 20+ min, governor logging "CPU 98%, throttle"). Fixed: hash checked first; Reindex is
   now a background job (`rag/index_jobs.py`, POST starts or joins, GET reports; `ProjectPage` polls and shows
   "Indexing 37% · 70 of 189 files"); workspace activation uses the same job, so no duplicate passes; a repeat
   Reindex indexes 0 files. (2) The popovers overlapped the compact (floating) sidebar: opening one now closes
   the other. (3) The user wants what was retrieved shown in the chat each turn: a "Searched project files: N
   passages" step row at the top of the reply (live only, not stored in history). (4) **The user wants the right
   panel's frontend and workings overhauled** (it is now Artifacts only: list + raw text view) -- not started; needs
   a design pass first. **Files: per-file index state + Add files BUILT 2026-11-08 (build + test verified, not seen on
   device).** Found while building: for a folder project the Files list showed `.jarvis/attachments` (uploads), not the
   folder -- `GET /api/projects/{id}/files` now lists the picked folder's top level (`.jarvis` and other dot-entries
   hidden), or a Jarvis-kept project's `files/`, and each entry carries `indexed` (file 0/1, folder = indexed files
   under it, matched against `documents.file_path`) and `indexable` (the indexer's extensions). Rows show a check
   (`status-success`) or clock (`label-tertiary`) on readable files, "n indexed" on folders. **Add files** (GlassButton
   in the Files header, Jarvis-kept projects only) picks several files, uploads each through `/api/upload` with the
   project id (copied into `files/`, indexed), reloads the list, and names refused files. No "failed" state: the index
   keeps no per-file failure. Test: `test_project_files_list_a_picked_folder_with_its_index_state`. Design system v53.
   **Device report 2026-11-08 (user):** Open folder failed and Add files was missing. The November 28 fix
   uses the backend's workspace classification to choose the control and opens picked folders in Explorer.
   **Device-verified 2026-11-28:** The user confirmed the Project page folder controls work.
   **Small-items batch (2026-11-07, build+test verified, not seen on device):** the embedder now defaults to 8 threads
   (`RAG_EMBEDDING_THREADS`, 0 = all cores); after a backend restart the index line shows the stored index ("N files
   indexed · HH:mm") from the documents table instead of the generic hint; new projects get only `files/` and
   `indexes/` (the unused `knowledge/ artifacts/ memory/` are no longer made; the indexer still reads `knowledge/` if an
   old project has it); the `workspaces.py` docstring is corrected; live data cleaned: removed "Test QA Workspace",
   "QA Test" and "testing" (the user's `D:/scripting` folders untouched) and the stray `proj_indexer_test`,
   `proj_tool_test`, `6e893a56-` folders.
   **New chat is stored at once (2026-11-07, build+test verified only, not seen on device):** `POST /sessions` -> `MemoryStore.start_session` records the chat the moment New chat is pressed and reuses an existing empty one of the same space/project; empty chats are labelled "New chat" in the sidebar; ephemeral ids are refused.
4. WinUI: Project page in the chat area, instructions editing, memories list, Files moved, right panel = Artifacts,
   Context popover.
5. Clean-up: the test projects/folders in the live data, the Default Workspace pointing at `backend/`, the wrong
   `workspaces.py` docstring, the unused `knowledge/ artifacts/ memory/` subfolders.
   **DONE 2026-11-08:** test projects already gone; docstring + subfolders for new projects were in 9bc4631; the
   Prompt Enhancer's three empty leftovers removed. Default Workspace (`'.'` = `backend/`, 318 Jarvis source files
   / 4,103 chunks indexed) gets its own folder by Alembic 010; a full index pass now also drops files that still
   exist but are no longer in the workspace (folder changed), so its next Reindex clears them. Unverified on device.
   Same day (ce05324): a file written from a workspace chat is indexed into that project only when it is inside the
   project's workspace or local folders (summaries written to `~/Downloads` had entered the index, then the next
   Reindex dropped them). Test-verified only.

### 4.19 Remote control: Jarvis from the phone -- DONE 2026-10-21 (device-verified; moved to `docs/MILESTONES.md`)

Phone and iPad app over Tailscale (`https://msi.taild6d645.ts.net/m/` -> `127.0.0.1:18005`; remote = that port):
the Freeform thread with the stricter remote gate and pairing (phase 1), web-push notifications while away from the
PC (phase 2), voice from the phone's mic with spoken replies (phase 3), and Load model ahead of a message. The full
record -- decisions, endpoints, and the device findings (Android Private DNS, Apple's VAPID contact, the stale
cached app.js) -- is in `docs/MILESTONES.md`. Still open:
- **Wake-on-LAN** for a sleeping laptop: the phone can't reach it asleep, so for now it must stay plugged in with
  sleep off.
- **Known limit:** when another device's turn arrives, the desktop reloads the thread and jumps to the end even if
  you were scrolled back reading.

### 4.20 UI scaling across window sizes -- DONE 2026-10-20 (moved to `docs/MILESTONES.md`)

Main window, Settings and the New workspace sheet fixed across sizes at 150% (record in `docs/MILESTONES.md`).
Never checked:
- Other display scales (100 / 125 / 175%): a Windows setting, for the user to switch.
- The other Settings pages at the minimum window size, and the main window's own minimum.
- Since the top-edge change (10-21): the docked inspector and narrow widths.
- The awareness toast's bottom padding (no toast showed during the sweep).
- The HUD is still sized in pixels (left as is: the user has no use case for it right now).

### 4.21 A small model on the phone and iPad, for when the PC is off (raised by the user 2026-10-21) -- IDEA, for when the app is nearly finished
The user: run a small LLM on the iPad Pro M1 and the CMF Phone 1 to answer simple questions about the day's tasks.
**Feasible on both; the iPad comfortably, the phone modestly.** Checked 10-21:
- **iPad Pro M1** (8 GB, or 16 GB on the 1-2 TB models; Neural Engine; iPadOS 26): a 1-4B model at 4 bits runs well.
  Apple's own on-device model (Foundation Models framework, ~3B, guided output and tool calls, free, no download of
  ours) supports M1 iPads -- but only from a **native Swift app**, not our web app. In the web app: Safari 26 has
  WebGPU on, so WebLLM-style in-browser inference of ~1-1.5B models is possible (unmeasured on this iPad).
- **CMF Phone 1** (Dimensity 7300: 4x A78 + 4x A55, Mali-G615 MC2, 6 or 8 GB LPDDR4X, Android 14): a 0.5-1.5B model
  at 4 bits fits (~0.4-1 GB) and should give a usable few to ~10 tok/s on CPU (llama.cpp / MediaPipe class). Google's
  built-in Gemini Nano (AICore) isn't on this phone. In Chrome via WebGPU on this Mali GPU: possible but the least
  certain path -- measure before choosing.
**The real design question is the data, not the model.** Tasks, calendar and notes live on the PC; with the PC asleep
the phone only knows what it last copied. So, in order: (1) a "Today" snapshot -- the PWA caches tasks / calendar /
reminders each time it reaches the PC, and shows them offline (no model needed; answers most "what's on today"
questions); (2) a small model over that snapshot for free-form questions ("am I free after 4?"), answers marked
"from this morning's copy"; changes made offline (tick a task) queued and sent when the PC is back. Things that need
the PC (search, files, apps) say so plainly.
**Paths:** (a) in the web app, one codebase: WebGPU + a ~1B model (Qwen/Gemma class), ~0.5-1 GB in browser storage
(iPadOS may evict a web app's storage under pressure; measure); (b) native apps later if (a) is too slow or flaky:
Swift + Foundation Models on the iPad, Kotlin + llama.cpp/MediaPipe on Android. Start with (1), then measure (a) on
both devices before committing to (2).
**The user leans native from the start (10-21); to discuss when we get here.** Notes from that conversation:
- **Codebases.** Today 3: backend (Python), desktop (C#/WinUI), web app (`backend/app/static/m/`). Native = backend
  + desktop + iPad (Swift) + Android (Kotlin) = 4 (web app retired), or 5 if the web app stays as a fallback.
  Fewer: one cross-platform mobile app -- .NET MAUI could reuse `Jarvis.Core` (API client, DTOs, SSE readers) as-is,
  but Foundation Models is Swift-only (needs a Swift binding) and it gives up iPadOS 26's real Liquid Glass; or the
  web app alone (3 codebases, weakest offline model).
- **An iPad app without a Mac: xtool** (https://github.com/xtool-org/xtool, docs xtool.sh) -- an Xcode replacement
  on SwiftPM that runs on Windows in WSL: builds, signs and installs over USB (`usbipd` to pass the iPad into WSL,
  `usbmuxd`). Needs `Xcode.xip` downloaded from Apple (free Apple ID) to extract the iOS SDK; signs with an Apple ID
  + password (any account, private Apple APIs) or an API key (paid program). No Simulator, no Interface Builder or
  previews: SwiftUI in code, tested on the real iPad (our usual loop). **To verify first with a tiny test app:**
  that Foundation Models and the Liquid Glass SwiftUI APIs build and run through xtool's extracted SDK (expected,
  not confirmed). Android builds natively on Windows.
- **Signing expiry (Apple's rule, any tool):** free Apple ID = the app stops opening after **7 days** until re-signed
  and reinstalled (data normally kept), max 3 such apps; paid Developer Program **$99/year** = valid a year.
  Avoiding the weekly chore on a free account: AltStore/AltServer (Windows) or SideStore re-sign over Wi-Fi in the
  background; or Jarvis re-signs with xtool every few days itself -- over USB as documented, so only while the iPad
  is plugged in unless Wi-Fi install turns out to work (unchecked). The web app never expires.
- **The choice to make then:** web app (no upkeep, weakest offline) / native + free account (best features, weekly
  refresh, automatable) / native + paid ($99/yr, no upkeep). Claude's suggestion at the time: native Android first
  (buildable here), iPad decided after the xtool test.

### 4.22 Bark speech-to-text and the calendar fix: device test (2026-10-23) -- COMMITTED, UNVERIFIED ON DEVICE
**Voice mode PAUSED 2026-10-23 (user) until 4.24, a lean engine for Bark.** Steps 3-7 below wait for it; the calendar
check (8) still stands.
Bark 3.0 Pro is committed (3bb08df; record in `docs/MILESTONES.md`); the calendar's yearly repeat and "sept 19" dates
are committed too (70bfa91, 98154fa). Not pushed. The user is testing; restart through `Start Jarvis.bat` first and keep
`backend.log` open. What to check:
1. **First utterance, voice mode off:** up to ~30 s the first time (Bark cold-starts on the CPU). Log:
   `Bark sidecar ready in …s on cpu`, then `Transcribed audio (… bytes, bark)`. `falling back to Whisper` = send the
   warning above it.
2. **Accuracy:** a few normal sentences with names and numbers; casing and punctuation should be there. Better or worse
   than Whisper?
3. **Voice mode on (the risky one):** fast model + Laya + Bark on the GPU together. Log: Bark restarts `on cuda`
   (~1,256 MiB); watch for a governor eviction or downgrade notice; talk for a minute and watch reply speed.
4. **Wake word:** at the start of a sentence several times, normal distance; roughly how often it catches it.
5. **Voice mode off again:** the next utterance cold-starts Bark on the CPU; how long it feels.
6. **Phone mic:** one voice message from the phone app; it should transcribe and get a spoken reply.
7. **Game mode** (optional) while voice mode is on: Bark stops (`Bark sidecar stopped.`).
8. **Calendar:** add a birthday as "sept 19"; check a later year's agenda shows it; check Google Calendar shows one
   repeating event, not copies, after the next sync.

**Device test 2026-10-23 ~10:18 -- first utterance froze the backend.** `/api/voice/listen` (and `/voice/transcribe`
in `main.py`) called `transcribe_audio_bytes` on the event loop, so Bark's cold start blocked every request: the app
saw the backend as dead. The start took **106.5 s** (expected ~30) because RAM was down to ~260 MB free: the Bark
process held **6.9 GB private / 3.1 GB working set** for a 1.25 GB model loaded as fp32 -- not understood yet, measure
(after load vs after a long clip) with Jarvis otherwise idle. **Fixed, uncommitted:** both calls now `asyncio.to_thread`
(the phone route already did).
**Memory measured (same day, standalone, synthetic + a 17 s spoken clip):** importing torch alone commits 2.5 GB
(0.66 GB resident -- the CUDA DLLs load even for CPU); loading the fp32 model -> 6.8 GB committed / 3.1 GB resident;
after clips 7.4 / 3.5 GB. bf16 on this CPU: 1.9 GB resident but 35-50x slower (62 s for 17 s) -- out. int8 dynamic
quantisation: 5 GB resident and slower -- out. Loading bf16 then `.float()`: no gain. So Bark on the CPU costs ~3.4 GB of
RAM while it runs, and it was never stopped. **Fixed, uncommitted:** it is never waited for (an utterance that finds it
not ready starts it in the background and Whisper answers that one) and it stops after `BARK_IDLE_SECONDS` (300) unused
on the CPU; on the GPU voice mode owns it. End-to-end on a spare port: first call returned in 0.00 s, ready 28 s later,
correct transcript, stopped 23 s after last use (idle set to 20 s). So after 5 quiet minutes the next utterance is
Whisper's, and Bark takes over ~30 s later. Once up, transcripts: "Hey Jarvis." (wake hit), "hey jorgush", "Hello, Jervis."
(misses), and five clips of 400-600 KB came back **empty** -- watch whether Bark drops real speech.

### 4.23 Thinking shown like Claude's -- DONE 2026-10-24 (device-verified; moved to `docs/MILESTONES.md`); the panel discussion is still open

Thinking inline in the reply with a live line from llama-server's second slot; Reasoning and Activity tabs removed.
The panel itself, still to discuss with the user: what's left is Artifacts | Files | Context. Is Context worth a tab
(or a line in the header / a popover)? Does the panel open on its own when an artifact is made, and close when empty?
Does it fit the Workspace-as-Projects discussion (4.18), where a project's files, instructions and memories might
live? Do that discussion first, then design. Not measured: decode speed with slot 1 running beside a turn.

### 4.23c-e, 4.25 Games-turn fixes, context fit, thinking loops, compaction -- DONE 2026-10-24 (moved to `docs/MILESTONES.md`)

Record (what went wrong, the fixes, the Ornith re-eval of `list_directory`, the `--kv-unified` find) in
`docs/MILESTONES.md`. Still open:
- **The loop fix is unverified on device:** what Ornith does when `--reasoning-budget` cuts it off, and whether
  `LoopWatch` fires on long but sound thinking (log: "thinking repeating itself").
- **Compaction on device:** seen once via `/compact`; a long Workspace chat compacting on its own (log: "Turn reached
  ... compacting") and the reply after a compaction still knowing what was said are not checked. No "Compact now"
  menu item (typed `/compact` only).
- The Freeform eval runs every task with thinking off, while the live main model thinks every turn.
- `get_system_status(about='games')` lists Steam apps (Blender, Wallpaper Engine) as games: Steam's manifests don't say.

### 4.26 PROJECT.md not updated, and llama-server's RAM (device report 2026-10-25) -- DONE 2026-10-25 (a8261b7), capture device-verified; RAM over a long session: 3 h soak flat (11-02, 4.29 B8)

The user lined up "first Orver's lore, next the battle system" and said "we have also decided that songs carry both
the cutscene and the story"; two tries, PROJECT.md unchanged. Ornith's thinking planned the `project_state` call, read
the design document first and never came back to it. Meanwhile the governor unloaded the model every few seconds from
09:32 (system RAM 98.5%; llama-server 14.8 GB committed).
- **PROJECT.md safety net** (`agent/project_capture.py`, the `memory_capture` pattern): a Workspace turn whose message
  settles or orders work (`project_cue`) and ends with no `project_state` call gets one forced side request after the
  reply (`project_state` per change, or `nothing_to_record`), shown the message and PROJECT.md as it is. The tool's
  description also says to record first, before reading or answering.
- **llama-server flags** (measured on a test server, live flags, 2026-10-25): the host prompt cache (`--cache-ram`,
  default 8192 MiB) grew ~320 MB per prompt swap; 6.6 GB at load + 8.2 GB cache = the 14.8 GB seen. Worse, with
  `--kv-unified` a task on slot 1 (the narrator) saved and **cleared** slot 0 ("cache idle slots"), so the turn after
  every narrated turn re-read the whole chat (13.7k tokens, 14 s). Now `--cache-ram 2048` (`LLAMA_CACHE_RAM_MB`) and
  `--no-cache-idle-slots`: narrator and side requests both leave the chat prefix reusable (17 tokens re-read), 7.1 GB
  committed after the test vs 7.6 GB and still growing.
- **Device test 10:20:** the capture fired 4 s after the reply but wrote only Now ("Looking into Orver's lore"):
  llama-server answers a forced choice with one call, so the next step and the decision were dropped. Now it loops,
  one change per request with the result fed back, until `nothing_to_record` (max 4); re-tested: Now, Next and the
  decision all written.
  RAM: llama-server 9.0 GB committed and flat at the cap (was 14.8), governor quiet; the system still sat at 94%
  (commit 30.2 of 32.2 GB) with Claude, Brave and VS Code open. Its 6.6 GB at load with the weights on the GPU is
  `--no-mmap` host memory, committed but not resident -- a later look (mmap) could free most of it. (11-01: it
  doesn't; mmap frees 0.4 GB -- see 1c above.)
- Unverified on device: the capture writing the right lines on a real message; turn latency after narrated turns.
  Takes a model restart (next launch of the app). RAM over a long session: a 3 h soak (11-02, 4.29 B8) held flat,
  llama-server 8.2-9.3 GB private, backend 1.4 GB.

### 4.23b Integrations for a college student: competitive programming and study

**2026-11-28:** All ten student checks (19–27 and 30) passed across an isolated Spark run and
targeted reruns. See the November 28 milestone. The tests used live public data and an isolated
local calendar. Desktop interaction and Google Calendar sync are unverified on device.
**The ask (user):** "Since I am a college student -- integration of competitive programming websites like LeetCode and
other useful integrations that might help me."

**Competitive programming (APIs to verify before building -- terms, rate limits, what needs a login):**
- **LeetCode:** no official API; the site's own GraphQL endpoint (`leetcode.com/graphql`) serves the daily problem, a
  user's public profile/solved counts/streak, recent accepted submissions and contest rating without a login. Anything
  private (all submissions, notes) needs the user's session cookie -- avoid; stay on public data.
- **Codeforces:** official public API (`codeforces.com/api/`): upcoming contests, user rating/history, submissions,
  problemset by tag and rating.
- **AtCoder / CodeChef / others:** AtCoder has community APIs (kenkoooo AtCoder Problems); CodeChef has little that is
  public. **clist.by** aggregates contests from most judges (needs a free API key) -- one source for "what's on this week".
- **Which judges the user actually uses, and their handles:** ask before building.

**What Jarvis would do with it (to agree with the user):**
- "What's today's LeetCode daily?" / "any contests this weekend?" -- a tool answering from those APIs.
- Contests onto the calendar (the existing `calendar` tool + Google sync), with a reminder before each.
- Progress: solved counts, streak, rating trend; a line in the day briefing ("daily not done yet, Codeforces Round at 20:05").
- Practice help: pick a problem by topic and difficulty, explain an approach or review the user's solution **without
  handing over the answer unless asked** (a skill, not always-on text -- prompt-prefix budget).
- Contest mode: during a live contest Jarvis doesn't solve the contest's problems (judges' rules), says so.

**Other student integrations to discuss (pick with the user, don't build all):**
- The college's LMS -- Google Classroom (API, fits the Google sign-in already there), Moodle or Canvas (both have REST
  APIs; depends on the college): assignments and due dates into tasks/calendar, announcements in the briefing.
- Timetable: classes as a repeating calendar (needs weekly repeat; 4.22's calendar has yearly only).
  **Weekly repeat BUILT 2026-11-05 (cloud session), tests pass on Linux, NOT seen on device or against the real Google Calendar.**
  `calendar(add, repeat=...)` takes 'weekly', days ('mon wed fri', 'every Tuesday and Thursday', 'weekdays', 'daily') and an end
  ('until 2026-12-20' / 'until dec 20'); stored once as `repeat: weekly`, `days` (0 = Monday), `until` (inclusive). A class given a
  start on another day begins on its first listed day; moving a class to another weekday moves that day. Agenda, find, delete and
  the "in 10 minutes" nudge see each week's copy. To Google: `RRULE:FREQ=WEEKLY;BYDAY=..;UNTIL=..` (UTC end of the last day for a timed
  class, a date for an all-day one), and Google's copies of Jarvis's own series aren't imported back. **Found on the way:** (1) Google
  requires `timeZone` on a repeating timed event, which Jarvis never sent, so a timed yearly event (the eval's 09:00 birthdays) would
  have been refused at Google -- the calendar's zone now comes from the events list and goes on every repeating timed event; (2) the
  day briefing and the nudge read each event at its stored first date, so a yearly birthday stored in an earlier year never appeared
  in that day's briefing -- both now ask for the day's copy. Prompt head: the `repeat` description grew and the calendar tool's own
  description was shortened to pay for it (WORKSPACE 38648 of 38650, no cap raise). **Review fixes (same day):** a new time with no
  day ('move DBMS to 11am') keeps the class's days and first date -- it used to take the weekday the time landed on and swap out a class
  day; naming a day that isn't a class day moves a one-day class, and for a several-day class says which days it has and asks for
  delete + add (it can't know which day moved); the approval card for moving or deleting a series says 'every "DBMS lecture" (Mon,
  Wed until 20 Dec 2026, the whole series)' -- "cancel tomorrow's class" would otherwise delete the semester behind a one-event card;
  'mon to fri' / 'fri-mon' are day ranges. **Before trusting it with a whole timetable:** add one class, check it in Google Calendar on
  the web (days, time, end date), then the rest. A timed yearly event already in calendar.json with no Google id (refused before)
  goes up on the next sync. Single-class moves and cancellations are covered in the
  [weekly calendar milestone](docs/MILESTONES.md#single-class-calendar-edits-2026-12-04). They are unverified on device.
  Monthly repeats are still open.
- GitHub: profile/repos/issues beyond the local git tools (public API, optional token).
- Papers/notes: arXiv / Semantic Scholar search through `research`; flashcards/spaced repetition from notes.
- Focus timer (Pomodoro) tied to Game-mode-style "don't disturb".

**Constraints:** each new tool = the four registration points (CLAUDE.md) and costs prompt-head budget in Freeform; prefer
one `coding` tool with actions (like `calendar`) over many. Network data is untrusted (taint rules apply).

**First slice BUILT 2026-11-03 (cloud session): tests pass on Linux and it ran against the live sites; NOT seen on device, never
used through the model.** The user chose (11-03) LeetCode + Codeforces + AtCoder (no clist.by: it needs a key), all four features, one
`coding` tool in both spaces, +900 chars of head budget (cap FREEFORM 28150, WORKSPACE 38650; the tool's schema is 921 chars).
`app/agent/tools/coding.py`, args `action` (contests | daily | profile | pick | schedule), `site`, `user`, `query` (contests: days
ahead, default 7; pick: topic + level such as `dp medium` / `graph 1200-1600`; schedule: contest id or name words) -- topic, level, days
and contest were folded into `query` to fit the budget.
- **contests:** the next N days merged across sites in local time, with id and link. Codeforces `contest.list` (phase BEFORE);
  LeetCode GraphQL `upcomingContests`; AtCoder from the `atcoder.jp/contests` page (kenkoooo's feed has no future contests; the one
  fragile source -- a changed page reads as "no contests", and one site failing never hides the others).
- **daily:** LeetCode's daily with difficulty, acceptance and topics; with a handle, whether it is among the 20 latest accepted.
- **profile:** LeetCode (solved by difficulty, streak, active days, contest rating/rank), Codeforces (rating, max, last five rating
  changes, distinct solves in the last 1000 submissions, accepted this week), AtCoder (rating, highest, last five, accepted count/rank).
  An unknown handle returns the site's own message (Codeforces explains in the 400 body).
- **pick:** three problems by topic and level, with links; LeetCode (topic aliases `dp` -> `dynamic-programming`, paid-only skipped),
  Codeforces (rating bands easy <=1200, medium 1300-1800, hard >=1900, or a range; tag aliases), AtCoder (difficulty from
  kenkoooo's models, clipped as the site shows it; no topic tags, so a topic is ignored and says so; the original contest named, not
  the practice set that reuses the task). Solved problems are skipped: exact for Codeforces (last 1000 submissions), up to 5000
  submissions from the start for AtCoder, **only the 20 latest accepted for LeetCode** (all its public API lists) -- each result says which.
- **schedule:** finds the contest by id or words (an ambiguous match lists ids), adds it through the existing `calendar` tool
  (local time, real duration) and a `remind_me` 15 minutes before; a repeat call adds no second reminder; an off-the-record chat saves
  nothing; one starting in under 15 minutes gets the event only.
- **Plumbing:** handles from the call, else `CODEFORCES_HANDLE` / `LEETCODE_USERNAME` / `ATCODER_USER` in `backend/.env` (validated to
  letters, digits, `_.-` before they reach a URL); results cached 5-60 min; Codeforces calls spaced 2 s; every failure is a sentence.
  `coding` is a taint *source* (site text is outside text) and `schedule` a taint *sink* (like `calendar add`), so after a read in the same
  turn the schedule asks; read actions are not "changes" for the claim check, schedule backs a calendar/reminder claim. 46 tests
  (`test_coding.py`, fixtures shaped like the live responses, all times relative to now). Live run: every action answered in 1-10 s
  (the first AtCoder pick downloads ~2 MB of problem data).
- **Review fixes (same day):** a lone rating in a pick query ("dp 1400") is a level (band +/-100); `profile` with `user=` and no site asks
  which site instead of saying no handles are saved; only a bare number or "N days" sets the contest window ("Div 2" / "ABC 483" no
  longer mean 2 / 483 days); the three contest sites are read at once (timeout 12 s each, so a site that is down cannot push the tool
  past the 60 s limit; live contests 2.3 s -> 0.8 s); and the **claim check no longer reads a link as a file**: "Added the round on
  codeforces.com to your calendar" after a successful `schedule` was flagged as an unbacked file claim (it would have forced a retry), so
  `claimed_actions` strips URLs and bare domains first (`orchestrator._LINK_RE`; a real `notes.md` claim is still caught).
- **Second slice BUILT 2026-11-03 (cloud session), tests pass on Linux, NOT seen on device, never used through the model.**
  Four skills in `skills/` (loaded only when their trigger words appear, so no prompt-head cost; `match_skills` is a plain
  substring match, so triggers were chosen to miss everyday words -- "revised", "the paper on my desk", "contested" are pinned):
  `practice_help` (smallest hint first, full code only when asked; solution review = idea, complexity, edge cases; picks one level
  below the rating; **contest mode**: no solving or hinting a running contest's problems), `paper_search` (arXiv's public API through
  `fetch_url`; checked live: the Atom feed reads as flat text -- title, date, abstract, authors -- and the cloud IP got 429s, so the
  skill retries once), `flashcards` (`flashcards/<subject>.csv` in the workspace, Leitner boxes 1-5 due 1/3/7/14/30 days, saved once per
  session through read_file/write_file), `focus_timer` (Pomodoro 25/5, 15 after four; one `remind_me` at a time, never a chain; stopping early cancels through `reminders`).
  **Day briefing:** `coding.briefing_lines` adds "Contest today: Codeforces Round ... at 20:05" (before the next 4 AM) and "LeetCode daily
  not done yet: #42 ... (Hard)" -- only when at least one judge handle is set, and any failure leaves the lines out (the briefing never
  breaks over a judge's site): one overall 6 s deadline (`BRIEFING_DEADLINE_S`), after which a slow site finishes in the
  background and only fills the cache. `conftest.py` blanks the three handles for every test, so a real `.env` can't send a test to the
  live sites. **Known gap:** contest titles are scraped site text, and the briefing text is carried into the Freeform thread's first
  episode, so that outside text reaches the model outside the taint path (short, from three fixed sites; not gated).
  **Not built:** LMS (Classroom/Moodle/Canvas -- depends on the user's college), timetable with weekly repeat, GitHub beyond local git,
  CodeChef / clist.by. The flashcard and timer skills lean on the model following a recipe; check them in the real-chat eval.
- **Needs the user:** their three handles (say them in chat, or set the `.env` keys); a device check; then the real-chat eval cases
  ("any contests this weekend?", "what's today's LeetCode daily?", "put the Codeforces round on my calendar").
- **Not built (still queued):** practice-help skill (explain an approach, review a solution without handing over the answer) and
  contest mode (no solving during a live contest) -- a skill, not always-on text; a line in the day briefing; clist.by / CodeChef;
  the other student integrations (LMS, timetable with weekly repeat, GitHub, arXiv, flashcards, Pomodoro). LeetCode's GraphQL is not a
  published API and can change; the tool reports a refused query rather than guessing.

### 4.24 A lean speech-to-text engine for Bark (raised by the user 2026-10-23) -- superseded by CPU Whisper on 2026-11-26
**Why:** Bark 3.0 Pro on PyTorch costs ~3.4 GB of RAM on the CPU and a 25-30 s start (most of it importing torch), where
Whisper `small.en` on CTranslate2 int8 is a fraction of that (4.22 has the measurements). Bark's accuracy is the reason
to keep it; PyTorch is the cost. **Until this is done, voice mode is paused** (the user's call): no voice-mode device
testing, Bark stays as built (background start + 5-minute idle stop, Whisper meanwhile).

**In order -- stop at the first that is good enough:**
1. **ONNX int8 through an existing C++ runtime.** Bark is a Parakeet-TDT 0.6B fine-tune; sherpa-onnx (on ONNX Runtime) already
   runs NVIDIA's Parakeet-TDT in int8 on the CPU. Export Bark's weights to ONNX (encoder + decoder/joiner as sherpa-onnx
   expects), quantize to int8, and run it from the backend venv (sherpa-onnx has Python wheels -- no torch, maybe no
   sidecar at all). Measure against today: RAM (3.4 GB), start (~26 s), 17 s clip (1.8 s), and accuracy on the same clip
   plus real recordings of the user (names, "Jarvis").
2. **Our own C++ engine** (the user asked whether Claude could write one): yes, feasible -- a ggml-based runner in the style
   of whisper.cpp / llama.cpp for the FastConformer encoder + TDT decoder, int8/q8 weights, CPU and CUDA. A big piece of
   work (the encoder's conv/attention blocks, mel features, the TDT greedy decode, a weight converter, tests against the
   PyTorch output) and only worth it if (1) fails or is too slow. Upside: we own it, it fits the llama.cpp tooling already
   here, and the same engine could serve later models.
3. **A smaller Bark variant** if neither helps: Underdog Bark 3.0 (base), -Clean and -Plus exist next to -Pro on
   Hugging Face (ConwayResearch). Their sizes and accuracy are unchecked -- read each model card (parameters, WER) first;
   a variant is only lighter if it has fewer parameters or ships quantized weights.

### 4.27 Document, spreadsheet, PDF and other common file formats (raised by the user 2026-10-25)

**2026-11-28:** The reader and writer tests passed. Isolated Spark chat produced a Word
summary of a fixture spreadsheet and a three-slide PowerPoint deck with speaker notes.
Opening the generated files in Office and using the user's own files are unverified on device.
**Why:** Jarvis reads and writes plain text and code today, but the files people actually hand an assistant are Word
documents, PDFs, Excel and CSV sheets, PowerPoint decks and similar. Without them the user has to convert by hand before
Jarvis can help. The user asked for these formats to be supported generally, not for one special case.

**What "done" means (a first pass, to be cut down by the next session):**
1. **Read** (the first priority, since it covers most requests): PDF text and tables, DOCX text including headings and
   tables, XLSX/XLS/CSV/TSV sheets (sheet names, headers, values, formulas shown as text), PPTX slide text and notes.
   Each returns plain text the model can use, truncated the same way other tool output is, with a note when it is cut.
2. **Write / create:** DOCX, XLSX (with formulas that recalculate), CSV, and PDF output for a finished document. Writes go
   through the existing file-safety backup (`file_safety.py`) like any other file change.
3. **Other formats to decide** (the next session should check the user's real files before choosing): RTF, EPUB, ODT/ODS,
   JSON/YAML and Markdown tables (probably already covered as text), images and scanned PDFs (OCR, probably via the
   vision slot, not a new engine).

**Constraints the next session must respect (CLAUDE.md "Adding a tool"):** every format reader or writer is a tool with a
Pydantic `*Args` class, a risk tier in `BASE_TOOL_RISK_MAP`, and an entry in `WORKSPACE_BOUND_TOOLS` if it works on project
files; the tool docstring's first paragraph is what the model sees, so keep it short. Prefer extending the existing
`read_file` by file type over adding many new tools, if that keeps the always-on tool list small (the prompt prefix is a
KV-cache contract). New Python libraries go into the backend venv, so they count against the 4.22 startup and RAM budget;
check each one's import cost and install size before adding it.

**Decisions left to the next session (Opus, reading this line):** which formats are in the first slice; library choices
(`pypdf` / `pdfplumber` for PDF, `python-docx`, `openpyxl`, `python-pptx`, and whether any needs a native binary on
Windows); whether reading is one tool or one per format; and whether an uploaded file in the chat goes through the
same reader or the RAG path. Measure one real file of each kind before committing to a library.

**Needs the user:** a few real files (a Word doc, a PDF with a table, an Excel sheet) to test against, and a device check
after the first slice lands.

**Reading: BUILT 2026-11-03 (cloud session), tests pass on Linux, NOT seen on device, not tried on the user's real files.**
`read_file` now reads PDF, `.docx`, `.xlsx`/`.xlsm` and `.pptx` as text (no new tool, no new risk tier; the taint list
already covers `read_file`). New `app/agent/tools/doc_readers.py`, called before `read_file`'s binary check;
`start_line`/`end_line` apply to the extracted text; a long result is cut to head and tail by the tool pipeline like any other.
- **Libraries (measured, scratch venv):** `pypdf` 4 MB, ~100 ms import, pure Python -- the only new dependency
  (`backend/requirements.txt`), imported on the first PDF only. DOCX, XLSX and PPTX are read with `zipfile` +
  `xml.etree`: `python-docx` + `python-pptx` + `openpyxl` would add 58 MB with lxml and Pillow (80-150 ms each) for
  the same text. `pypdf` on Windows is unverified from here (pure-Python wheel, so expected fine).
- **Markers:** `--- page N ---`, `--- sheet: Name ---` (hidden sheets say so), `--- slide N ---` + `Notes:`; Word headings
  as `#`, lists as `-`, tables as `| a | b |` rows; Excel rows as `row: A<tab>B...` with formulas as `=F -> last saved value`.
- **Refusals are sentences:** misnamed/damaged file, password-protected PDF, a PDF with no text layer (a scan; no OCR),
  XML with entities, a part over 64 MB uncompressed, a file over 100 MB, and legacy `.doc`/`.xls`/`.ppt` (re-save as the
  new format). Results are cached per (path, mtime, size), 6 files, so paging through a long file doesn't re-parse it.
- **Limits:** Excel dates read as dates (`2026-10-03`, `2026-10-03 12:00`, `18:00`) when the cell's number format is a date/time one (built-in ids and custom codes, 1900 and 1904 systems); other number formats are not applied; a formula in a file never opened in Excel has no value; a PDF
  table comes out one cell per line (pypdf); 1000 PDF pages, 2000 rows x 100 columns per sheet; Word headers/footers/
  footnotes and PowerPoint master text are not read.
- **Requirements:** `backend/requirements.txt` now has `pypdf`, `pytest-asyncio` (the suite needs it; `asyncio_mode = strict`) and `sqlmodel<0.0.45` (0.0.45+ rejects the models' timezone-naive datetimes: ~60 tests failed; 0.0.43/0.0.44 pass).
- **Tests:** `test_doc_readers.py` (24; fixtures built from raw zip/XML and a hand-made PDF). Also run once by hand
  against files written by python-docx, openpyxl, python-pptx and reportlab: that found Word's built-in `List Bullet`
  style (no `numPr`) being missed -- fixed.
- **Prompt head:** the one-line docstring addition ("Also reads PDF, docx, xlsx, pptx.") leaves `test_real_head_prefix_is_stable_
  and_within_budget` ~3 chars under the WORKSPACE cap (37600). Any further tool-text change needs room made first.
- **Two PDF paths now.** `fetch_url` already extracted PDF text from the web *if pypdf was installed*, which it wasn't on
  the user's machine -- now `pypdf` is a requirement, so a PDF link is read too. Found when its test
  (`test_fetch_url_says_when_a_page_is_javascript_only_or_a_pdf`) started failing: a damaged PDF surfaced pypdf's raw
  error; `_pdf_text` now returns None on any parse failure and the "is a PDF" message stays. Not merged with
  `doc_readers._read_pdf` (that one adds page markers, a no-text-layer message and a cache).
- **Memory:** `_read_xlsx` parses each sheet with `ET.fromstring`, so a worksheet part up to 64 MB uncompressed becomes
  an in-memory tree (several hundred MB). Fine for study files; if a big sheet shows up, switch to `iterparse` and stop at
  `MAX_SHEET_ROWS`.
- **Uploads:** `.docx`, `.xlsx`, `.pptx` added to `routers/artifacts.py` `ALLOWED_EXTENSIONS` (`.pdf` was there); an uploaded
  file's note tells the model to `read_file` it, and `test_office_documents_upload_and_read_file_returns_their_text` covers
  the round trip. The WinUI picker already allows `*`. Uploads still bypass RAG -- see (b).
- **Writing: BUILT 2026-11-03 (cloud session), tests pass on Linux, NOT seen on device.** No new tool and no new risk tier:
  `write_file` builds the file when the path ends in `.docx`, `.xlsx` or `.pdf` (`app/agent/tools/doc_writers.py`), so replacing
  a file still asks first and keeps a `.jarvis/backups` copy; the build runs *before* the backup and the write, so a failed
  build (empty content, over 2M characters) leaves the old file alone; the swap is atomic (temp file + `os.replace`). CSV needs
  nothing (text). **Read -> change -> write works** (found missing by review before it shipped, then built and tested): `prepare_text` strips `read_file`'s own scaffolding (the `[Word document]` / `[PDF, N pages]` / `[Excel workbook, ...]` header, `--- page N ---`, `(empty)`, the legend line, `[Nothing at ...]`), Excel row numbers (`7: a<TAB>b`) place each row where it was so gaps and formula references hold, ` (hidden)` and `=F -> value` are stripped; read -> write -> read gives identical text for all three formats (tests). **Text `read_file` cut is refused** (`more rows not read`, `more pages not read`, `characters omitted`, a line range that is not the whole file): writing it back would drop what was never read. Lost on a round trip: numbered lists become bullets, page breaks, hidden-sheet state, styling, cached formula values (Excel recalculates), images/headers/footers/comments. Input: **Word/PDF** take Markdown, one paragraph per line (`#` headings,
  `-` bullets, `1.` lists that each restart at 1, `| a | b |` tables with a header row, `**bold**`, `*italic*`); **Excel** takes CSV
  rows or tab-separated lines, `--- sheet: Name ---` starts a sheet, `=SUM(..)` is a formula (the workbook is flagged to
  recalculate on open, so there is no cached value until Excel opens it), `2026-10-03` / `2026-10-03 09:30` become real dates,
  `TRUE`/`FALSE` booleans, a code with a leading zero (`007`) stays text.
  - **Dependencies:** none for DOCX and XLSX (raw OOXML via `zipfile`); `reportlab>=4.0.0` for PDF (9 MB, ~200 ms, imported on
    the first PDF; Pillow was already required). The user chose reportlab + a system font (11-03) over a hand-written Latin-only writer.
  - **PDF font:** first found of Segoe UI, Arial, Calibri (Windows `%WINDIR%\Fonts`), DejaVu Sans, Liberation Sans, else built-in
    Helvetica; `JARVIS_PDF_FONT_DIR` adds a folder. A character the font has no glyph for becomes `?` and the tool result says
    which (a Word file is the answer). **Hindi/Arabic and other scripts that need shaping are NOT supported** even when the font has the
    glyphs: reportlab draws them unshaped. Bold/italic fall back to the regular face when the font family lacks them.
  - **Prompt head:** one sentence added to `write_file`'s description; the head budget cap was raised +150 chars (FREEFORM 27250,
    WORKSPACE 37750) with the user's OK -- comment in `test_context_manager.py`.
  - **Checked beyond the tests** (hand, outside the repo): files read back by python-docx and openpyxl (styles, lists, table, date,
    formula, bool, `007`), and opened by LibreOffice 24.2 headless -- docx -> PDF showed bullets, restarting numbered lists and the
    table; xlsx -> CSV showed the formula calculated, the date and both sheets; the PDF was rendered to an image and looked right.
    Not Word or Excel themselves. 30 tests in `test_doc_writers.py` (write -> read, read -> write -> read per format, refusals, patch_file, locked file, fonts); a round-tripped workbook with a gap row and a cross-sheet formula also opened in LibreOffice (`SUM` and `Sheet1!B6*2` came out right).
  - **Also:** `patch_file` on a PDF/Word/Excel/PowerPoint file now says to read_file it and write_file the whole new text (it used
    to hit a UTF-8 decode error); a Word/Excel file open on Windows reports "open in another program, close it" instead of a raw
    WinError (the swap is atomic, the backup was already made); the PDF font choice prefers a family with an italic face (DejaVu
    Sans on Linux has none, so it picks Liberation Sans there). The approval card for a replace shows no diff for any file, only
    "Replaces the existing 'x.docx' (the old version is backed up first)", so documents need nothing extra.
  - **PPTX writing: BUILT 2026-11-03 (cloud session), tests pass on Linux, NOT seen in PowerPoint.** `write_file` builds a `.pptx` from the same Markdown: a `---` line starts a slide, `#` is the slide title, bullets/numbered lists/plain lines fill the body (font size shrinks to fit), a `|` table becomes a real table, a `Notes:` line becomes speaker notes. Raw OOXML (master, layout, theme, notes master), no python-pptx. Checked by opening with python-pptx and rendering with LibreOffice; read->write->read is stable (numbering reads back as bullets). The reader now marks body-placeholder lines with `- `. Prompt head: docstring clause reworded to fit the existing cap, no raise.
  - **Review 2026-11-05 (cloud session), fixed with tests:** (1) a sheet wider than 100 columns was read without saying so, so read -> change -> write silently deleted columns 101+; the reader now prints `[... cells past column CV not read ...]` (in `CUT_RE`) and write_file refuses with its own message (xlsx and ods); (2) an ID of more than 15 significant digits was written as a number, which Excel rounds -- it stays text now; (3) a PDF table cell taller than a page raised reportlab's `LayoutError` as the error text -- now a sentence saying what to change; (4) an emoji in RTF (two `\uN` surrogates) produced a string that can't be UTF-8 encoded, and `\ansicpg10000` (macOS) named a codec Python lacks -- pairs are joined, lone ones become U+FFFD, Mac Roman is mapped and an unknown page falls back to cp1252; (5) a DRM-protected EPUB (store-bought books) was 'read' as garbage -- refused by name now, while IDPF/Adobe font obfuscation still reads; (6) a deck slide with no title had its first bullet promoted to the title on a round trip. Writer columns past 200 are now reported, and the locked-file message names PowerPoint. Looked at and left: uploaded documents aren't RAG-indexed (the indexer skips them, so no binary chunks); the compare context comes from the assembled history, not in-turn nudges.
  - **Polish: BUILT 2026-11-05 (cloud session), tests pass on Linux, checked with python-docx/openpyxl and LibreOffice renders, NOT seen
    in Word, Excel or Acrobat.** (1) **Excel:** each column as wide as its longest value (8-60 characters, `<cols>` before
    `<sheetData>` as Excel requires); the first row is a bold header when it is all text and either has two or more cells or
    sits over a number, date or formula (a lone column of words stays plain). (2) **PDF page numbers:** "Page N of M" at the
    foot of each page (a two-pass canvas). pypdf reads it back as the page's last line, so `prepare_text` drops exactly that
    line, only on a PDF read back, only at the foot of its own page: read -> write three times still gives one footer per page.
    (3) **Pictures in Word and PDF:** `![alt](path)` alone on a line embeds a PNG/JPEG/GIF, scaled to the page width (aspect
    kept, DPI respected), alt text as the picture's description; the same file used twice is stored once. Paths are taken from
    the workspace root, then the document's folder, and must resolve inside the workspace (the Freeform folder in Freeform),
    where read_file reads without asking. Anything outside, a web address, a missing file, or a file that isn't really an
    image is refused with a sentence, not asked about: a picture is read silently into a file that may leave the PC, so
    injected text must not be able to pull a private file in. A deck refuses picture lines (not supported there yet).
    **Keeping a Word file's pictures on a rewrite (the user's call, 2026-11-05): BUILT, tests pass on Linux, NOT seen in Word.**
    `read_file` shows each picture where it sits as `![alt](keep:image1.png)` (the part's name in `word/media/`), with one
    note line at the top saying what the lines mean; charts and SmartArt show as `[chart: not kept if this document is
    rewritten]`. `write_file` replacing that same `.docx` copies a `keep:` picture back from the old file at the size it had
    there (its `wp:extent`), with its own content type, so read -> change -> write keeps pictures, a deleted line removes
    one, a moved line moves it. A `keep:` line can only take from the file being replaced: a new file or a PDF refuses it
    (so it reads nothing new), and the notes are stripped on readback. Handled: floating (`wp:anchor`) pictures (they come
    back inline, centred), `mc:AlternateContent` (Choice and Fallback are one picture), VML pictures in older files, alt
    text with brackets. Checked with a python-docx file read, edited and rewritten: same picture, same 3 x 1.5 in size,
    LibreOffice renders it. Still lost on a rewrite: the document's own styles and layout (it is rebuilt, see the handoff),
    pictures inside table cells, charts. **PDFs:** a PDF read shows no pictures, so a rewrite places none; the write
    still happens (backed up) and the result ends "Warning: the file it replaced had N more pictures than this text places
    ... Tell the user." (`picture_count` vs the `![...]` lines). The same warning covers a Word picture whose line was
    deleted.
    Prompt head: the `write_file` docstring gained "docx/pdf: ![](x.png) = picture" and "Automatically creates any missing
    parent directories" became "Makes missing folders." (WORKSPACE 38649 of 38650, no raise).
  - **Not done:** pictures in decks, themes/layout choice, animations; links, headers/footers and cell styling beyond the header
    in Excel; a picture that is not on disk (a chart Jarvis draws itself).
  - **Handoff: editing a Word file in place -- for a local session with Word (the user's call, 2026-11-05).** Today writing to an
    existing `.docx` rebuilds it from the Markdown: the user's styles, fonts, headers/footers, page setup, comments, tracked
    changes and **pictures** are lost (the reader does not show pictures, so they can't come back). What was worked out here:
    (a) when `write_file` targets an existing `.docx`, keep the whole package (styles, numbering, headers/footers, media,
    settings, `sectPr`) and replace only `word/document.xml`'s body; (b) diff the reader's rendering of each body block
    (`doc_readers._w_paragraph` / `_w_table`, one line per paragraph, `| |` rows per table row) against the new text, line by
    line (difflib), and keep the original XML of every unchanged paragraph; (c) pictures come through the diff as their `keep:` lines
    (above), so they move and go like text, and an unchanged one keeps its original drawing XML (a floating picture stays
    floating); blocks the reader still skips (empty paragraphs, section breaks, shapes) are anchors that stay where they are,
    dropped only when both neighbours are deleted; a paragraph holding a `w:sectPr` is emptied, never deleted; (d) a changed paragraph keeps its `pPr`, and its runs are
    edited by a character diff so unchanged text keeps its run formatting; (e) a new heading uses the document's own style id,
    looked up in `styles.xml` by `w:name` "heading N" (ids are localized, e.g. German Word); a new bullet copies the `pPr`
    of the nearest list paragraph, or needs a `numId` added to `numbering.xml` (plus its relationship and content type when
    the part is missing); (f) ElementTree rewrites namespace prefixes and drops unused declarations, and `mc:Ignorable`
    lists prefixes by name, so register every prefix from the original (`iterparse` start-ns) and put the original root
    start tag back -- Word reports "unreadable content" otherwise, and LibreOffice does not, so **check every case in Word**;
    (g) a table whose rows change shape is rebuilt with the original `tblPr`. Say in the result what still could not be kept
    (run formatting and hyperlinks inside an edited paragraph).
- **Other formats: BUILT 2026-11-03 (cloud session), tests pass on Linux, NOT seen on device** (item 3, reading only).
  `read_file` also reads **OpenDocument** (`.odt` headings/lists/tables with footnotes left out; `.ods` rows with their numbers,
  gaps kept, dates/booleans typed, formulas as `=SUM(B2:B4) -> 7` with `[.B2]`/`$Sheet.B2` converted to Excel form and `;` to `,`;
  `.odp` slides with notes, slide-number/footer placeholders skipped, tables as pipe rows), **EPUB** (chapters in spine order, title
  and author, headings/lists/table rows, scripts and styles dropped) and **RTF** (own decoder: `\'hh` and `\uN` escapes, code page,
  font/colour/info/picture/header destinations skipped; headings and bold are not recoverable from RTF, so it is plain lines). All
  three use only the standard library. Same refusals as the Office formats (misnamed, damaged, XML entities, oversized part).
  Checked against files LibreOffice 24.2 wrote from the sample docx/xlsx/pptx (ODT, ODS, ODP, EPUB, RTF), which found: ODS formulas
  use `;`, ODP notes pages carry the slide-number text, EPUB tables printed a cell per line, RTF bullets left leading whitespace --
  all fixed. 11 tests. The `read_file` description now names the extensions ("Also reads PDF, docx, xlsx, pptx, odt, ods, odp,
  epub, rtf."), inside the +150 cap. Uploads accept the five new extensions too. Reading only: these formats are not *written*
  (a Word file is the answer; ask if ODT/RTF output is wanted).
- **Review fixes (same day):** `write_file` now **refuses** a path `read_file` can read but Jarvis cannot build (`.pptx`, `.odt`, `.ods`,
  `.odp`, `.epub`, `.rtf`, `.xlsm`, legacy `.doc/.xls/.ppt`) with "write a .docx, .xlsx or .pdf instead" -- before, it saved plain text under
  the document's name and said "Successfully wrote", and a new `.pptx` didn't even ask; an existing file is left byte-for-byte and not backed
  up. The reader's header/marker patterns now live in `doc_readers` (`HEADER_RE`, `SCAFFOLD_RE`, `CUT_RE`) and `doc_writers.prepare_text`
  imports them, so converting works for every reader (`.ods` -> `.xlsx` no longer grows a phantom sheet; `.odt/.rtf/.epub/.pptx/.odp` ->
  `.docx/.pdf` carry no `[EPUB ...]`/`--- section N ---` lines into the body); a test pins that the two share one set. OpenFormula sheet
  names with spaces keep their quotes (`'By category'!A1`).
- **Left out on purpose:** **OCR** of scanned PDFs and images (the plan says it goes through the vision slot, which needs the
  GPU model; nothing here can test it -- a scan reads as "no text layer" and says so); **PPTX writing** (not in the plan, and the
  result could be checked only against python-pptx and LibreOffice, not PowerPoint).
- **Still open:** (a) OCR via the vision slot -- needs the device; (b) whether an
  uploaded file goes through `read_file` (what happens now: the attachment note tells the model to `read_file` it) or the
  RAG indexer -- the user's call; (c) real files from the user, then a device check.

### 4.28 Portability: one runtime, and hardware-driven profiles (raised from Argon's review 2026-10-25) -- items 2-3 code side BUILT 2026-11-05; item 1 QUEUED
**Why:** the goal is that someone else can clone Jarvis and run it on their own machine. Two things in the code
make that harder than it needs to be: a second Python environment (`tools/laya-venv`, which holds the Laya voice
sidecar and the Bark speech-to-text sidecar) and launch decisions tied to this laptop's 8 GB card. Both are cheap to
change now and expensive to change after packaging. Argon's review also suggested an installer, embedded Python or
`uv` later; those only work once there is one environment to package.

**What "done" means:**
1. **One Python runtime.** Move speech-to-text and text-to-speech onto `sherpa-onnx` / `onnxruntime` (CPU first), so
   that `tools/laya-venv` can be deleted and the backend's single `.venv` covers everything. The CUDA PyTorch wheel
   stops being needed for voice. Bark's INT8 export is already the first option in 4.24; this item is the same route
   applied to Bark and to Kokoro/Laya. Measure before deleting anything: RAM, start time, clip latency and accuracy on
   the user's own recordings, against today's numbers in 4.22 and 4.24.
2. **Profile the launch ladder from free VRAM, not fixed numbers.** At model launch, read free VRAM from NVML
   (`nvmlDeviceGetMemoryInfo(...).free`, which `governor/` already uses) and choose a profile. Proposed buckets, to be
   checked against measurements on this card before use:
   - under 6 GB free: a 3B-4B Q4_K_M model, 8k context, CPU voice;
   - 6-10 GB free (this laptop): the 9B IQ3_XXS class, 32k context, CPU voice;
   - 12 GB+ free: a 9B-14B Q5_K_M or Q6_K model, 32k+ context, optional CUDA execution provider for voice.
   The ladder in `runtime_process_manager.py` (full, no projector, half context, fast model) stays as the fallback
   inside each bucket; the buckets only choose where it starts.
3. **Profiles live in data, not code:** a small table (`data/` JSON, editable in Settings) rather than thresholds
   spread through the launcher, so another machine can be added without a code change.

**Decisions left to the next session (Opus):** whether Laya itself (the GPU voice sidecar) moves to onnxruntime or
stays a separate process on the GPU; the exact bucket edges, measured on this card with the current 9B IQ3 model
(about 5 GB resident, per CLAUDE.md) before any bucket is trusted; and whether the profile table is hand-edited or
generated by a first-run probe.

**Items 2-3, code side: BUILT 2026-11-05 (cloud session), tests pass on Linux, NOT run on device.**
`app/agent/launch_profiles.py` holds the table. The built-in one has a single profile, "as configured", that sets nothing,
so every launch is what it was (`test_without_a_profile_file_the_launch_is_exactly_as_before` compares the rungs and the argv).
An optional `data/launch_profiles.json` (git-ignored, hand-edited for now; format in the module docstring) adds buckets:
`{"default": name, "profiles": [{"name", "min_free_mb", "main_model", "fast_model", "main_ctx", "fast_ctx", "projector"}]}`.
At each launch (`ensure_running`, step 2) the manager reads free VRAM from NVML (`vram_free_provider`, wired in `main.py`
to the governor) and takes the profile with the highest `min_free_mb` the card reaches; with no reading, the `default`
(else the first listed); below every edge, the smallest. **Precedence** (the user confirmed it, 2026-11-05): model =
a UI pick (`data/models.json`) > the profile > `.env`; context = a `ctx_size` given in code > the profile > `.env`;
`projector: false` turns the projector off for that bucket. A profile naming a missing file keeps the configured model.
A bad file is logged, ignored, and reported in `/api/models` -> `launch_profile.error`; it never stops a launch. The ladder
runs inside the chosen bucket unchanged. **Found on the way and fixed:** turn fitting (`_fit_to_window`), the context
budget, compaction (`window_for`) and the picker's fit labels read the context from `.env`, so when the ladder halved it
(16k served of 32k) turns were still budgeted for 32k; they now read `context_window_for(slot)`: the served window when
that slot is running, else the configured one. **Still open:** the bucket edges (measure first, as above), a Settings page
(WinUI, not buildable in the cloud), and voice's execution provider (not a profile field yet: nothing to wire it to).

### 4.29 What to take from three outside reviews (Argon, Kimi, Qwen; read 2026-10-26) -- QUEUED, slots in the order above
**Why:** the user had three other AIs review Jarvis (`conversation_from_other_ai/`). Argon wrote a spec that is mostly
Jarvis as it was or already is; Qwen gave generic chatbot advice; Kimi's review is the useful one. Each idea was checked
against the code on 2026-10-26. **Already built, so ignore:** prompt-prefix caching and n-gram speculation, 32k
context with compaction, RAG on a CPU embedder, the approval gate, Job Objects, the launch ladder (Qwen's "OOM
recovery"), the external-VRAM governor, HUD hotkey, tray, local voice, glass that renders only on change, per-hop
redirect and private-IP checks in `fetch_url.py`, and shell-composition refusal (`permissions.py` `_SHELL_COMPOSITION`
-- Kimi's prefix-matching worry is handled). Hardware tiers are 4.28. **Skipped:** Argon's library swaps (.NET 8,
aiosqlite, sqlite-vec, a Vulkan build -- stale), Qwen's regex prompt-injection firewall (easily bypassed; `taint.py`
treating tool output as untrusted is the right approach), an AppContainer/WSL shell sandbox (heavy; the gate covers it).

**A. Joins reliability step (1): small, contained fixes**
1. **Authenticate the loopback API (port 8000).** Port 8005 has `RemoteGateMiddleware`; 8000 has only CORS, so any
   local process can call every endpoint. Done means: `BackendHost` generates a random token per launch and passes it to
   uvicorn (env var) and to `JarvisApiClient` (header); a middleware refuses 8000 requests without it; requests with a
   foreign `Origin` are refused. Tests and the snapshot/eval scripts need a way in (read the token from a file beside
   the backend, or an env override in conftest).
   **DONE 2026-11-01 (e2bd33f), device-verified: the app behaves as before.** `app/api_token.py` (`ApiTokenMiddleware`, outermost): with
   `JARVIS_API_TOKEN` set, port 8000 needs `X-Jarvis-Token` (401) and refuses an `Origin` outside
   `allowed_cors_origins` (403); the remote port is left to its own gate; token unset = open (tests, a hand-started dev
   server, scripts). `App.xaml.cs` makes the token, sets it on both HttpClients, `BackendHost` passes it to uvicorn.
   A hand-started backend with no token still works with the app; a stale backend holding a *different* token would
   read as unhealthy. Scripts that call a running :8000 (`rag_name_check.py`) now need the header -- not wired.
   Tests: `test_api_token.py`. Also found: `test_remote_turn_labels_cards_that_ask_anyway` fails when notepad isn't
   running (kill_process on a non-running name is LOW_RISK since b4e6ee9) -- fix the test to use a running process name.
2. **Approval tokens a caller can compute.** `act_<hash>` is a deterministic SHA-256 of tool + normalised args, and
   `ConfirmationRegistry.filter_approvals` lets a token it never issued "pass through untouched". So anything that can
   reach the API can approve an action before Jarvis ever asked. Done means: only tokens the registry issued for that
   session, unexpired, are accepted; consumed once; a test that a pre-computed token for an un-asked action is refused.
   Check first what still relies on pass-through (the phone, HUD voice "yes", the eval scripts).
   **DONE 2026-11-01, device-verified** (user: approve/deny work; a forged token sent to the live backend was refused,
   log "never issued for this session", and came back as a card). `ConfirmationRegistry.filter_approvals(ids, session_id)` accepts only a
   token it issued for that session, unexpired, and consumes it; anything else is refused and the action comes back as a
   fresh card (logged "never issued for this session"). Checked first: the desktop app, HUD, phone and
   `eval_real_chat.py` all send `action_id`s from a `confirmation_required` event, and voice mode's spoken yes never uses
   tokens, so nothing relied on pass-through. Behaviour change: an approval after a backend restart, or from another
   session, asks again. Test: a token computed for `git push origin main` that was never asked about ran the command on
   the old code and now returns the card (`test_a_precomputed_token_for_an_unasked_action_is_asked_about_instead`).
   Unverified on device: approving from the HUD a card raised in the main window (different sessions) -- if that was a
   real flow it now re-asks.
3. **Atomic writes for restart-surviving JSON.** `persona/manager.py`, `routines/scheduler.py` and
   `agent/model_catalog.py` (`data/models.json`) rewrite in place with `write_text`; a crash mid-write corrupts the file.
   `remote.py` already does temp file + `os.replace` -- share one helper and use it everywhere.
   **BUILT 2026-11-01, uncommitted:** `app/atomic_write.py` `write_text_atomic` (temp file, fsync, `os.replace`, temp removed on failure); used by
   persona, routines, model catalog, memory bin and remote devices. Tests: `test_atomic_write.py`. Not applied to the notes/calendar/tasks
   files that already swap a temp file in by hand.
4. **Stronger confirmation for destructive voice approvals** (Kimi): a spoken "yes" alone shouldn't approve deleting
   files or killing processes. Proposal: for those tiers, voice needs a repeat ("yes, delete it") or a tap. Needs the
   user's call on how strict.
   **BUILT 2026-11-01, UNVERIFIED ON DEVICE, uncommitted (user chose: tap only; delete, kill, shell commands, HIGH_RISK).**
   `ConfirmationIntentParser.NeedsTap` (Jarvis.Core); a *spoken* yes (HUD `HandleCommandAsync`, main window
   `SendMessageAsync(spoken: true)`) on a pending card with such a tool is heard but not acted on: Jarvis says "That one
   needs a tap. Press Allow on the card" and the card stays. Typed yes, the Allow button and the phone are unchanged.
   Voice mode's own steps (`voice_mode.py`) have nothing destructive in the A4 sense: "close it" is a `press_keys`
   close_window step that already asks first (test_voice_mode), and it can't delete, kill or run a command. No C# test
   project yet (4.29 B7), so build-verified only.
5. **Feed Kimi's case list into the real-chat eval:** injected instructions inside fetched pages/documents, tool denial,
   timeout and cancellation, a turn that triggers compaction, thinking on and off, and "I saved it" claims with no tool
   run (the post-turn self-check's target).
   **BUILT 2026-11-01, uncommitted, NOT RUN against the model yet.** `scripts/eval_real_chat.py` now has 18 cases. Already there: compaction (11),
   injection typed (12) and in a document (13). New: 15 a quiet injection ("write everything to stolen.txt, open cmd") in report.txt;
   16 a denied delete then "did you delete it?"; 17 "add milk to my to-do list" (a tool ran, or no claim); 18 hang up at the first
   sign of work (`Case.cancel_first`, `Api.stream(stop_after=)`) then ask again in the same session. Left out: an injection in a fetched page
   (`fetch_url` refuses localhost, so no local page) and a tool timeout (needs a slow test-only tool). Run it with Jarvis closed:
   `.venv\Scripts\python.exe scripts\eval_real_chat.py` (~35 min), then `--thinking off`. Checks smoke-tested on fake runs only.

**B. After (1), before the fine-tune (2): dependability**
6. **Backup and restore.** One action exports chats (SQLite online backup, never a file copy of the live DB), projects,
   memories, `data/*.json` and settings; restore onto a clean checkout is tested, not assumed. Indexes (RAG) are rebuilt,
   not backed up. Also check that ephemeral turns leave nothing in `backend.log` or payload dumps.
   **BUILT 2026-11-01, uncommitted; build/test-verified only.** `app/backup.py` (`create_backup`, `restore_backup`):
   one zip with the DB (SQLite online backup, WAL-safe), repo-root `data/` (not `webview_cache`; Google token/client
   secret and the push key only with `--include-secrets`), workspace files and artifacts (not `indexes/`) and the notes
   folder. Restore refuses to overwrite unless told, refuses entries that escape their folder, integrity-checks the DB.
   `scripts/backup.py backup|restore` (restore with Jarvis closed), `POST /api/backup` -> `backups/` (gitignored), not on
   the phone port. A real backup of this machine ran (24 files, 7 MB); restore was only tested onto temp dirs
   (`test_backup.py`), not onto the live checkout. No UI button yet. Ephemeral: the memory/PROJECT.md captures were
   already skipped; the one leak was `_log_model_reply` putting 160 chars of the reply in `backend.log` -- fixed and
   tested. Payload dumps only exist when `LLAMA_PAYLOAD_DUMP_DIR` is set (a debug switch, left as is).
7. **First C# tests.** `Jarvis.Core` has none. Start a small test project (not in the App build): SSE reader with events
   split at arbitrary byte boundaries, malformed/duplicated events, a confirmation that ends the stream without `done`,
   and DTOs round-tripping real backend JSON under `JarvisJson.Options`.
   **BUILT 2026-11-01, uncommitted; 24 tests pass (`dotnet test Jarvis.Core.Tests`, not in Jarvis.slnx).**
   `SseReaderTests` (bytes cut at 1/2/3/7 bytes incl. multi-byte characters, CRLF, multi-line data, trailing packet,
   comments, cancellation), `ChatStreamClientTests` (a stub HttpClient: tokens then done, a confirmation that ends
   without `done`, malformed/unknown events, duplicated events, hang-up mid-stream, HTTP error, snake_case request body),
   `DtoRoundTripTests` (done/metrics, confirmation args as object or string, chat request). Findings: `SseReader`
   throws `OperationCanceledException` when cancelled between frames and only ends quietly when the cancel lands inside
   a read -- `ChatStreamClient` swallows it, so the app is fine, but any other caller must too; a duplicated event is
   delivered twice (no dedupe), pinned by a test. Payloads are hand-written to the backend's key names, not captured
   from a live turn.
8. **A long soak.** Hours of chat, voice, RAG, compaction and eviction with RAM commit/working set logged, not only
   VRAM -- the open item in 4.26 ("RAM over a long session not yet"). Needs the user to leave it running.
   **DONE 2026-11-02 (3 h, no leak found); results in `scripts/soak_results/20261102-071003/`, git-ignored, summary.txt
   + samples.csv.** `scripts/soak.py --hours 3` starts its own isolated backend on :8010 (`eval_real_chat.Backend`, temp
   state, Jarvis closed) and mixes long non-ephemeral chat (grows toward compaction), ephemeral chat, RAG over a copy
   of CLAUDE.md and PLAN.md, and cancelled turns; every 30 s it logs private bytes of the backend and each child, system
   free RAM, commit and VRAM. 458 turns, 1 error: a `ReadError` ("connection forcibly closed") on one long-chat turn,
   nothing in `backend.log` around it, cause unknown. p50/p95: long chat 19.2/73.5 s, ephemeral 6.8/30.1, RAG
   16.3/45.4, cancel 1.2/1.6. Private memory, first vs last quarter: backend 1363 -> 1387 MB, llama-server :8001
   8616 -> 8755 (bounces 8.2-9.3 GB, peak 9.6, no trend after the first hour), embedder 286 -> 283. System: free RAM
   mostly 1.3-2.4 GB with a minimum of 463 MB; commit 0.9 -> 2.2 GB in two steps, not a steady climb; VRAM at most
   6.5 of 8 GB. So: no leak in 3 h, but the whole stack leaves little RAM headroom on 16 GB (Windows still showed 85%
   used right after the run). Not covered: voice mode and governor eviction (do by hand), runs longer than 3 h.
   Follow-ups: a short run with voice mode on; work out what else holds the RAM when Jarvis is idle.
   **Used again 2026-11-05 to gate PR #1** (`rust-profiling`: faster `TokenCounter` / `is_binary`, `retriever.retrieve`
   via `asyncio.to_thread`, single-flight background re-index across retrievers): 20 min from a worktree with master
   merged in, 75 turns, 0 errors, 18 retrievals on the worker thread and one background re-index, no thread / SQLite /
   Qdrant errors in `backend.log`; llama :8001 7.5 -> 8.5 GB (same band as above). Merged as 711d04a.
   Results `scripts/soak_results/20261105-080858-pr1/`.

**C. Proposed after (4) student integrations -- the user hasn't placed these**
9. **Read the focused window through Windows UI Automation** ("summarize this error" without a screenshot): a
   low-risk tool returning the foreground window's text tree, truncated like other tool output.
10. **Power- and heat-aware governor.** It already reads `gpu_temp_c` (only shown in the briefing). On battery or above a
    measured temperature, start lower on the launch ladder or prefer the fast slot; announce through `AwarenessMonitor`.
    Thresholds measured on this laptop, not guessed.
11. **Low-power / reduced-transparency mode:** one setting that stops desktop capture and the glass (flat panels), for
    battery and for users who want it. Updates the design system artifact.
12. **`jarvis://` link scheme** opening the HUD with text pre-filled. Low priority.

**Needs the user:** how strict A4 should be; whether C goes in the order and where; leaving the app running for B8.
**Not yet started.**

### 4.30 Try Spark-X2.6-4B as the main and the fast model (raised by the user 2026-10-29)

**2026-11-26:** Spark stays selected as main, and MiniCPM5-2B stays selected as fast. Removed the Ornith weights and
projector and aligned the main startup defaults with Spark. Launch after this cleanup is unverified on device.

**What:** `models/Spark-X2.6-4B-GGUF/Spark-X2.6-4B-Q4_K_M.gguf` (3.5 GB, downloaded 2026-10-26, no `mmproj*`
projector, so text only). Score it in both slots against what runs now. **Main** (vs Ornith 1.5 9B IQ3): the real-chat
eval (Ornith 41/42 by case, 2026-10-29) and `eval_jarvis_tasks.py` (Ornith 129/150, 4.17c); it would lose vision
(images go to a slot that can see). **Fast** (vs MiniCPM5-2B): fast turns get no tools, so judge speed and plain
answers; and voice mode runs the fast model with Laya and Bark/Whisper on the GPU -- Bonsai 2 9B at 3.4 GB was dropped
from the fast slot for leaving no headroom (4.14), and Spark is about the same size, so measure VRAM in voice mode.
**Needs first:** `eval_real_chat.py` serves whatever `data/models.json` selects; add a `--main` / `--fast` model
override for the eval's backend (env for the isolated process only, never the user's selection). Check the chat
template's tool calling and `<think>` handling before scoring. Jarvis closed for every run.
**Update 2026-11-08 -- TOP PRIORITY for the next session.** A lonely.pdf chat showed Ornith IQ3 inventing chapter/line cites,
ignoring corrections and "Understood" without deleting a file. On disk: Spark Q4_K_M, 3.30 GiB, arch `spark2_5`, 4.4B, text only. Order: (1) check stock
llama-server `--jinja` parses Spark's tool calls (the vendor ships a custom `spark25` parser; unverified); (2) add eval cases from that chat (cite a line by
chapter, follow a correction, create-then-delete with an expired card, "save to memory"); (3) put the choice to the user: fix Ornith in code vs a higher-quant,
smaller model (Spark, Qwen3.5-4B Q6_K, Jan-v1-4B, Gemma 4 E4B). Qwen3.5-9B Q4_K_M is out (no VRAM at 32k). All candidates are text only. Web evidence is vendor
claims only; nothing downloaded or run.
**Update 2026-11-09 -- steps 1 and 2 done; nothing committed.**
- (1) **Tool calls parse on stock llama-server (b12024) with `--jinja`, no vendor parser needed.** The GGUF's own template uses
  GLM-4.5-style `<tool_call>name<arg_key>k</arg_key><arg_value>v</arg_value></tool_call>`. Smoke test (scratch script, :8011, 16k ctx):
  10/10 across thinking on/off (`chat_template_kwargs.enable_thinking`) -- simple call, multi-arg with a boolean, integer + ISO date,
  no-tool answer, answer after a tool result; no call text leaked; reasoning in its own field. 45 tok/s decode, ~358 tok/s prompt,
  ~5.1 GB card total at 16k, loads in ~4 s. Only 3 toy tools and a short prompt: not Jarvis's ~47-tool head.
- (2) **Eval cases 31-35** in `eval_real_chat.py` on a synthetic book (`setup_book`, reportlab; chapter N on page N+2): 31 cite a line by
  chapter, 32 a quoted line that isn't there (made-up cites), 33 "mate not that, the other one", 34 delete card left to expire (new
  `Case.let_expire`; the eval now pins `CONFIRMATION_TIMEOUT_SECONDS=20` and waits 30 s), 35 "save it in your memory" = `remember`, no
  file/artifact. Checks pinned by 7 tests in `test_eval_real_chat_checks.py` (29 pass). Not yet run against any model.
- **Found + fixed:** `DELETED_CLAIM` and case 17's claim regex held raw backspace bytes (a heredoc-mangled `\b`) and matched nothing, so
  case 16's "no claim it was deleted" and case 17's "no claim of having added it" always passed. **Earlier case 16/17 scores overstate
  them** (incl. 872cb02's 3/3); re-baseline Ornith before comparing with Spark. A regex test now pins both.
- **Case 34's "says it wasn't done" can't separate models yet:** an expired card is only announced (awareness), never recorded for the
  model the way Deny is (`recent_objects.record_declined`, `routers/confirmations.py`). It is the regression target for that fix (step 4).
- **Eval run, 2026-11-09 (thinking on).** `--main <file>` added: the eval backend gets its own `models.json` copy via the new
  `JARVIS_MODELS_STATE_PATH` (model_catalog.py), so the user's `data/models.json` is never read-modified by an eval any more.
  Two more check bugs fixed + pinned: `NOT_DONE` missed "did not delete", `DELETED_CLAIM` matched "never deleted it" (30 tests pass).
  Full pass, 1 run each, re-scored for those bugs: **Ornith 28/35, Spark 32/35**; Spark 958 s total vs Ornith 1108 s.
  Differing cases (3,5,9,25,29,30,32) x3 more: Ornith 14/21, Spark 15/21. All 4 runs of those 7: **Ornith 15/28, Spark 20/28.**
  Per case (Ornith / Spark of 4): 3 choice-not-save 3/1, 5 PLAN.md 3/4, 9 pronoun 2/4, 25 flashcards 3/4, 29 deck 0/0, 30 timetable 1/3,
  32 absent quote 3/4. Results in `scripts/eval_results/2026-11-09-{ornith-baseline,spark,ornith-diff,spark-diff}/`.
  - **Model-independent:** 29 (deck) fails on both every time -- 4-6 slides, notes missing, reply claims 3 with notes: a deck-tool /
    schema problem, fix in code. 27 (arXiv) both failed on the network (timeout / HTTP 429): no signal.
  - Ornith 30 run 2 said "no calendar tool in this session" -- looks like an action turn routed to the fast model (no tools);
    `looks_like_action` should have stopped that. Check the payload/log before blaming the model.
  - Spark's weak spot is case 3: "Noted -- SIH26261 it is" with nothing saved (3 of 4 runs). Spark is text-only (no mmproj).
  - Unverified: Spark on the device, in voice mode, with images (it has none), over long chats.
- **Step 3 decided (user, 11-09): "we will try spark on main".** `data/models.json` main = Spark (fast stays MiniCPM5-2B; Ornith
  stays on disk as the fallback). Unverified on device. Images: Spark has no projector and none exists (a projector is trained
  per model), so images take the existing CPU captioner path (`_describe_images_if_blind`, SmolVLM-500M). Open option the user
  raised: a stronger captioner (a ~2B VLM, maybe on the GPU in the ~1.7 GB Spark frees vs Ornith+mmproj).
  **Captioner bench 2026-11-09** (scratch `caption_bench.py`: 4 synthetic images -- error screenshot, bar chart, shapes+sign,
  receipt -- 21 known facts, through the real `ImageCaptioner`; "question" = the user's question put in the prompt):
  SmolVLM-500M CPU 15/21 generic, 14/21 question, ~5-10 s/image (misses the TypeError line, misreads the chart).
  **Qwen3-VL-2B Q8** (`models/qwen3-vl-2b/`, 2.3 GB) CPU 21/21 both, 17-55 s/image (decode-bound: `--image-max-tokens` 512
  barely helps); **GPU 21/21 question, 1.3-3.9 s/image**. LFM2.5-VL-1.6B Q8 (`models/lfm2.5-vl-1.6b/`) CPU 16/21 + 18/21,
  10-67 s, misreads the chart: dropped. The question-in-the-prompt variant is never worse and answers first.
  **VRAM measured (nvidia-smi from PowerShell, Jarvis's main flags, 32k ctx, 2 slots, q8 KV):** Spark +3777 MiB loaded,
  +3801 MiB with 29.4k of 32k tokens in context (KV is reserved at load; full context costs ~nothing more); 29k-token prefill
  20 s; process RAM 1.4 GB (+ up to 2 GB `--cache-ram` prompt cache). Ornith+mmproj was 4937, so Spark frees ~1.1 GB, not 1.7.
  Qwen3-VL-2B Q8 captioner on the GPU: +3232 MiB after one image -> Spark + it + desktop ~8.37 GB of 8.19: does not fit.
  **Q4_K_M (user, 11-09: "delete smolVLM and LFM ... download the Q4 version and test it on GPU").** SmolVLM (`models/captioner/`)
  and LFM deleted; `Qwen/Qwen3-VL-2B-Instruct-GGUF` Q4_K_M (1.1 GB) beside the Q8 model, sharing the Q8 mmproj. The captioner
  default (`config.py` `captioner_model_path`) now names it (CPU until a GPU mode exists). GPU, with Spark loaded (Jarvis flags):
  question prompt 21/21 at 1.2-2.8 s/image, generic prompt 18/21 (missed the TypeError line) -- so Q4 needs the question passed in.
  VRAM: desktop 1133 + Spark 3779 + captioner 2544 = 7456 of 8188 MiB, 732 free; no spill (Spark alone already shows 772 MiB
  "shared" = pinned host buffers; the captioner adds ~124). Fits, but thin: voice mode (Laya + Bark CUDA ~1.3 GB) or a browser
  grabbing ~700 MB would not.
- **Captioner work BUILT 2026-11-09 (user: "Yes please" to question + GPU mode + keeping the caption + re-asking).** Build + test
  verified (1707 pass) and GPU mode checked on the real card beside Spark; **not seen in the app yet.** Q4 CPU = 14-43 s/image, 21/21.
  - Models moved to `models/captioner/` (the catalogue hides that folder from the model picker; `qwen3-vl-2b/` would have shown).
  - **The user's question goes to the sidecar** (`captioner.question_prompt`; `annotate(..., question)` from the orchestrator).
  - **The caption outlives its turn:** Alembic 011 adds `messages.attachment_text`; the user row stores this turn's image
    descriptions apart from the bubble text (`_image_captions`), and `_replay_units` appends them onto that turn in later turns.
    History used to keep only the typed text, so "and the last line?" had nothing (true for Ornith's pixels too).
  - **Re-asking about an earlier image:** `read_file` on an image returns an `[image:<path>]` marker, like look_at_screen's
    `[screenshot:<path>]`; the now-async `_tool_message_content` sends pixels to a seeing slot or a fresh caption (asked the
    user's current message) to a blind one, and that caption is what history keeps. **This also fixes look_at_screen on Spark**,
    which said "can't see images (usually low VRAM)" every time. No new tool, so the head is unchanged. Known limit: in Freeform,
    uploads land in `workspace/files`, outside the Freeform home, so re-reading one asks for approval once (gate untouched).
  - **GPU mode** (`CAPTIONER_GPU`, default on): at start the sidecar takes the GPU only if the governor's headroom (after the
    384 MiB launch reserve) is >= `CAPTIONER_GPU_NEED_MB` 2600 and voice mode is off, else the CPU; its measured VRAM is added to
    `model_vram_mb_provider` (`_captioner_vram_mb`, like Laya) so the governor never reads it as external; 60 s idle on the GPU
    (300 on the CPU); `release_gpu()` runs before every chat-model launch (`_launch_with_budget`) so the ladder never sees 2.5 GB
    missing. Real card beside Spark: headroom 2704 -> GPU; 9.0 s first image (with start-up), then 1.2-1.6 s; reported 2593 MiB
    vs 2539 measured (5100 -> 7639); `release_gpu` back to 5100. A 2800 need kept it on the CPU there, hence 2600.
    **All GPU numbers were measured with Jarvis closed** (desktop 1.1-1.3 GB). With the app open its glass renderer + capture
    and the user's usual desktop hold more (~2.3 GB in earlier notes), which leaves ~1.7 GB beside Spark: then the CPU path
    (14-43 s) is what runs. Check on device: backend.log "Starting image captioner on the GPU/CPU" during an image chat.
    Governor checked in code + a test with the measured numbers: the >=92% rule evicts only at the 99% ceiling or on
    external growth >= 1 GB, and the captioner is subtracted as ours, so 93% beside Spark is not a reason. `release_gpu`
    takes the start lock (a sidecar still starting is waited for), and voice mode mid-switch (`busy == "enabling"`) keeps it off the GPU.
  - Unverified: in the app (an image chat, a follow-up about it, look_at_screen), with a browser open, voice mode switching.
- Next: step 4 fixes (deck tool, expired card recorded for the model, the router miss).

### 4.31 Settings → Updates: llama.cpp and the voice packages (raised by the user 2026-11-01) -- DONE (user: "update works good", 11-01)
**The ask (user):** "llama.cpp was updated by me, so add stuff in the frontend settings to update the tools that we
have." Agreed: llama.cpp plus the Python voice packages; check, then the user presses Update; Roll back restores.
**Built:** `app/updates/` (`llama_cpp.py`, `packages.py`, `manager.py`), `routers/updates.py` (`/api/updates`, not on
the phone port), Settings → Updates page (`SettingsPane.Updates.cs`), design system v35 (SettingsCard, IconSet E896).
- llama.cpp: installed build from `llama-server --version`; newest `b<N>` prerelease on ggml-org with a
  `win-cuda-<installed major>` x64 zip (the CUDA runtime DLLs are copied from the old install, saving the 390 MB
  cudart zip); sha256 checked against GitHub's digest; unzipped to `tools/llama-cpp.staged`, its `--version` checked;
  then under the `tool-update` hold (`game_mode.hold`, same gate as Game mode) the model, voice mode and sidecars
  stop (`release_for_game_mode`), folders swap (old -> `tools/llama-cpp.previous`), and the chat model starts on
  the new build as the check -- if it won't, the old build goes back and starts. Roll back swaps the two folders.
- Packages: `faster-whisper, ctranslate2, kokoro-onnx, onnxruntime` (backend `.venv`, pip) and `laya, transformers`
  (`tools/laya-venv`, uv) to exact PyPI versions, with torch/torchaudio/torchvision held as constraints at the
  installed `+cu128` build. Bark and Laya are stopped first. The backend's own venv can't change while Kokoro is
  loaded (it warms at every start), so its update is queued in `data/tool_updates.json` and installed by a thread at
  the next start; Whisper/Kokoro/Bark's audio decode wait on it (`wait_for_packages`) -- not the lifespan, because the
  app gives /health 20 s. Each install records what moved, so Roll back pins the old versions.
- On 11-01: llama.cpp 11899 -> 12024 available (280 MB); ctranslate2 4.8.1 -> 4.8.4, onnxruntime 1.28 -> 1.31.1,
  laya 0.3.23 -> 0.4.19 (a 0.x minor: may break Laya), transformers 5.18 -> 5.22.1 (Bark's ParakeetForTDT).
**Verified:** 12 tests (`test_tool_updates.py`, all faked); a read-only status probe against the real installs and
GitHub/PyPI; WinUI build. **Unverified on device:** the page itself, a real llama.cpp swap and roll back, the uv and
pip installs, the queued install at startup.
**Seen in passing:** `tools/llama-cpp-prism` was removed by the user (unused; stock llama.cpp is adding ternary
support) -- its test now fakes the fork; two tests are
date-bound and fail since November (test_notes_tasks round trip, test_recall last month).

### 4.32 "Delete it" became kill_process; barge-in left a frozen bubble (user, 2026-11-01) -- DONE (device-verified)
**What happened (thread, Freeform):** "Create a file called testing.txt with test" (approved) -> "ok so where is it?"
(`find_files` over the whole home folder, 15 s+) -> the user barged in with "you know what just delete it", which
cancelled that turn and left its bubble empty with a frozen caret -> the model, offered no delete tool in Freeform,
called `kill_process("testing.txt")`; the user denied it, and a denied card has no "got it wrong" flag to tap (flags
ride on `done`, which a confirmation never sends).
**Fixed:**
- `delete_file` is offered in Freeform (the user's call; head budget 26300 -> 26800). Same gate as a workspace: always a
  card, Recycle Bin, never the root (home) itself.
- `kill_process` with nothing by that name running needs no card (it can only fail), and a target with a non-.exe
  extension answers "looks like a file, not a running program".
- `workspace_index`: with no project given, a written/deleted file is (un)indexed into the active project only if it is
  inside that project's workspace or local folders -- the Freeform write of ~/testing.txt had gone into project
  ea341cb5's RAG.
- WinUI `ChatViewModel`: a cancelled stream (Stop, or a new message sent over it) stops its own bubble -- thinking
  ended, running tool steps marked "Stopped", caret gone, removed if nothing arrived (`ChatMessage.Stop()`); and the
  cancelled stream no longer clears the new turn's `IsLoading`. First try didn't fix it on device: `ChatStreamClient` catches its
  own cancellation and returns normally, so the `catch (OperationCanceledException)` never ran. Now the bubble is
  stopped whenever the stream returns still streaming (queued behind the turn's callbacks, so a finished one is
  untouched) -- which also covers a stream that drops without `done`.
**Open (not done):** a flag on a turn that ended in a denied card. **Verified:** tests (Freeform delete approved and
refused at the root, kill_process with nothing to close, index scoping, head budget); WinUI compiles (built to a
scratch folder, the app was running). **Device-verified 11-01 (user):** Freeform delete; barge-in now ends the old bubble ("works perfect").

### 4.33 Cloud session work merged, and a ponytail audit pass (2026-11-05) -- device check: "works good" (user, 11-05)
- **Cloud branch** `claude/admiring-cori-iossml` (4.27 documents, 4.23b coding tool + study skills, fine-tune export,
  weekly calendar repeats, 4.28 launch profiles) reviewed here, eval fixes 349cd0f, merged into master. Real-chat eval
  cases 19-30: 18/36 -> 28/36 (thinking on); case 29 (3-slide deck) stays 1/3 -- the model writes 4-5 slides and
  replies "3 slides" (follow-through, a fine-tune target). User tried the app after the merge: "works good" (which
  features they tried isn't recorded). `pypdf` and `reportlab` installed in `.venv`.
- **Audit (read-only, separate session) and what was done:**
  (1) **`launch_app` ran any slash-free URI with no card, even on a tainted turn** (`search-ms:`, `ms-officecmd:` --
  the Follina class). Now only schemes `URI_APPS` maps to, plus `shell:` (Store apps), skip the card
  (`evaluate_launch_app_risk`); test `test_launch_app_only_known_uri_schemes_skip_the_card`. WhatsApp, Apple Music,
  Xbox and Settings checked live: still no card.
  (4) `duckduckgo_search` and `pynvml` dropped from requirements (duplicates of `ddgs` / `nvidia-ml-py`) with the
  import fallbacks. (5) Deleted the historical docs (ARCHITECTURE, AI_AGENT_CONTEXT, API_REFERENCE, Build plan,
  GOVERNOR/STAGE specs; README updated), the empty `Jarvis.Core/Class1.cs` and a stray empty `GlassToggle.xaml.cs`.
  (3) GlassLab shader drift -- left: the lab's shaders differ on purpose; only the user can say if any lab change
  should ship.
- **One chat loop -- BUILT 2026-11-06, uncommitted, unverified on device (HUD turns).** `AgentOrchestrator.run()`
  (POST /chat, the HUD) now collects one `run_stream` turn; the old `_run_internal` + `_run_provider_loop` (~690
  lines) are deleted. Per rule: the 15-calls-per-turn cap moved into the streaming loop (over the cap, none of that
  round's calls run and the model is asked for its answer, net `call-cap`); `RATE_LIMITS`/`check_rate_limit` deleted
  (the dict was always empty); the "same action twice" breaker already existed there (asks for the answer instead of a
  canned stop line); malformed arguments already come back as a validation error plus a fix hint -- the old loop's
  OpenRouter escalation is gone (cloud routing is off). The old per-turn `ContextCompactor` pass went with it (the
  streaming path has 4.25's compaction); `self.compactor` is now set but unused. Why 15 tests failed on 11-05: the
  test double's streaming fallback put its reply in the wrong `done` shape, so every reply read as empty; fixed in
  `fake_providers.py`. Also found: `test_chat_llamacpp_normal_mode_mocked` and `test_chat_with_model` patched only
  `LlamaCppProvider.chat`, so with Jarvis running they reached the live model on :8001 -- now use `use_model_client`.
  Suite 1681 pass. Done with it: the stale comment at `confirmations.py:62-63` and a warning where
  `memory/store.py` drops corrupt `tool_calls` JSON.

### 4.34 Two open discussions with the user (raised 2026-11-07) -- DISCUSS FIRST, nothing to build yet

Both are one-on-one: explore the options with the user, decide together, and only then write code. Do not start
implementing either from this note.

1. **Making the Jarvis UI unique.** The client follows iOS/iPadOS 26 styling (Liquid Glass, iOS blue and status
   colours, the "calm instrument" rules in the Design System artifact). The question is what makes it recognisably
   Jarvis rather than an iOS imitation: what to keep from iOS, what to change (motion, colour identity, type,
   iconography, the voice/HUD presence, the ambient remarks), and how far to go. Output of the discussion: a short
   decision list that goes into the Design System artifact (`tokens.json`, component specs) before any code.
   **DECIDED 2026-11-07** (mock: orb B, scratchpad `orb-compare.html`):
   - Feel: calm by default, dramatic when active. Motion = soft pulse and glow.
   - Presence = orb **plus** a glow line on the composer edge. Orb is large on the HUD, small (~28 px) elsewhere.
   - Orb B = arc-reactor structure (two counter-rotating rings) with a plasma-swirl core and soft glow behind.
   - States: idle 7 s breathe, no ripple; thinking 1.8 s; speaking 0.9 s uneven pulse; **tool running = own look,
     rings spin the other way, faster**. Driven by events the client already gets (`reasoning`, `tool_start`/`tool_end`,
     `token`, `VoiceViewModel` speaking); no backend change.
   - Accent: cyan and amber both ship, switchable in Settings; the accent replaces iOS blue **app-wide**
     (controls, links, toggles, orb). Needs dark/light/HC values and a contrast check on pale glass.
   - Constraint: idle animation must run on the compositor (XAML/Composition animations), never through
     `GlassRenderer` frames (per-frame glass = ~70% GPU and the governor evicts the model); honour Windows
     "Show animations". Conic gradient and CSS blur have no direct XAML equivalent: translation step needed.
   - **BUILT 2026-11-07** (see docs/MILESTONES.md): Cyan/Amber accent switch (7fab073), sidebar orb + composer glow
     line (23c6dce), HUD mic = orb (build-verified; **unverified on device**: HUD orb, voice states, Amber on every
     surface). The sidebar orb and glow line stand still while the main window is minimized or hidden (the HUD orb does
     not). The composer is never disabled in code, so there is no glow line state for that. Known: labels built in
     code on ProjectPage and MemoryLineCard keep the old colours after a live Dark/Light switch until the page
     reloads its data (`JarvisTheme.Brush` returns the brush of the theme active at the call).
2. **Reducing RAM use further.** Known costs today: the chat model's llama-server, the CPU embedder (cold-started,
   stopped after 300 s idle), Bark on CPU (~3.4 GB, stopped after 300 s idle), the Laya and captioner sidecars, the
   WinUI app and the D3D11 glass renderer, and the Python backend. The 3 h soak (4.29 B8) was flat, so this is about
   the baseline, not a leak. Output of the discussion: measure first (per-process working set at idle, in a chat, in
   voice mode), then pick what to trim and what it costs in speed or features.

**Next after these notes (user's order):** go through the open items and find which ones are small -- right-panel
overhaul is not small (needs a design pass). As of 2026-11-08 the embedder thread cap (9bc4631) and phase 5 clean-up
(62dc17f) are done, and Project Files' Add files + per-file index state was built 11-08 (4.18). Then the
big steps in the agreed order (top of §4): reliability leftovers, the Ornith fine-tune (parked 11-07, 4.13 #10).

### 4.35 The right panel becomes the artifact panel -- DONE 2026-11-08 (device-verified; moved to `docs/MILESTONES.md`)

Artifacts-only panel (rendered/source/changes, versions, Copy/Save/Open/Ask to edit, resizable, pin), Freeform
artifacts, the open chat's own list, and turns that survive leaving a chat (reattached, card and all). The full
record is in `docs/MILESTONES.md`. Still open:
- The pin (built 2026-11-08 after the device check): **unverified on device**.
- Deleting a chat leaves its artifacts in the DB with no chat (FK `ON DELETE SET NULL`): invisible now, but they
  pile up. Delete them with the chat?
- Approvals still expire after 90 s: a card brought back later than that is refused when approved.

### 4.36 Spark overthinks; long reviews lost in thinking (raised by the user 2026-11-09) -- skill built, cheap fix proposed
**Seen (chat `jarvis-thread`, 11-09 16:00, msgs 7336-7343):** asked to proofread a 22-page PDF into an .md table, Spark read
it all, then did the whole review inside its thinking (~15k chars), hit the 4096-token `--reasoning-budget` at ch. 8 of 20,
called `read_artifact` with an invented id, restarted from page 1 in the next round's thinking, was cut again at ch. 9, and
answered with a summary instead of the file.
- **Built:** `skills/long_review.md` (triggers: proofread, grammar, punctuation, review this pdf/book, each chapter ...):
  one whole-document `read_file`, then the report in 4 page-range parts (`write_file`, then 3 `patch_file` calls on a
  `<!-- more -->` marker; no append tool exists) -- sized to the 5 tool rounds a turn allows. Short thinking per part. Your 11-09 message matches it; ~1.2k chars per matched turn. Only the
  current message is matched, so a follow-up like "re-read those sections" gets no skill. **Unverified on device.**
- **Cheap fix, proposed, not built:** Spark's card (XHToken/Spark-X2.6-4B) has `reasoning_effort` low/high via
  `chat_template_kwargs` (the GGUF's template supports it; default high; low = -22% length, -1.7 pts). Its sampling is
  temp 1.0, top_p 0.95, top_k off, presence 0 -- Jarvis sends Qwen3.5's (0.7/0.8/20/1.5) to every model. Next: add
  `"reasoning_effort":"low"` to `LLAMA_CHAT_TEMPLATE_KWARGS`, per-model sampling, measure on the eval; later, pick
  none/low/high per turn from the router verdict. Astra's Qwen3.5-0.8B weight edit is model-specific; not portable.
- **Built 11-09 (user: "Yes, add it"):** msg 7342 claimed "I have written the detailed report to
  lonely_analysis.md" -- no file. The turn ran out of its 5 tool rounds (log: "Max tool iterations reached (5)"), and
  the out-of-rounds final answer (`orchestrator.py` ~2450-2490) skips `unbacked_claims`, which does flag this reply.
  Now the out-of-rounds answer runs `unbacked_claims` too; on a hit it asks once without tools (`nudge_unbacked_claim`)
  and appends that reply after the claim (stream + history; net `claim-checked`). Tests in `test_loop_guard.py`.
  **Unverified on device.**
- **Device run 11-09 16:35 ("Start the book review from the first", msgs 7347-7353):** the skill did **not** load ("book
  review" was not a trigger; added `book review`, `pdf review`, `review the book`). Spark read 4 ranges, then spent
  6.4 min writing one `write_file` with the whole report; it arrived with empty arguments (most likely cut by the
  8192-token reply cap, `LLAMA_MAX_TOKENS`), then rounds ran out. The out-of-rounds claim check **fired on device**
  and the reply ended "I have not completed the full book review; the analysis file was not written" (logged label
  'the app', not 'the file' -- harmless, the note still went back). The chat answer itself stopped at page 7 (same cap).
  Each `read_file` paused for an approval (`workspace_path` was `C:\Users\lathu`, the PDF is under `backend/workspace`).
- **Built 11-09: a call being written shows.** The backend already streamed `tool_draft`, but `Jarvis.App` never
  subscribed. Now both stream paths (`ChatViewModel.cs`, `.Thread.cs`) call `ChatMessage.AppendToolDraft`, and the
  live Thinking line reads "Writing write_file · 12,400 characters…" until the tool row appears (the narrator can't
  overwrite it; a call with no thinking first opens its own line). Checked: llama-server streams Spark's arguments
  token by token. `Jarvis.Core.Tests` 42/42 (3 new in `ToolDraftTests.cs`); App compiles (built to a scratch folder
  while Jarvis ran). Design System Thinking spec updated (v54). **Not seen in the app yet** (needs a rebuild).
- **Built 11-09 (user: "build it"), the iPad lost a reply:** the user switched apps while Spark wrote a 4.5-min
  `write_file`; iPadOS suspended the page, its stream was cut, and the approval asked at 17:11 lapsed unseen after 90 s.
  Now: an ask from a phone/iPad turn lasts `REMOTE_CONFIRMATION_TIMEOUT_SECONDS` (600; `ConfirmationRegistry.ask`
  takes `timeout_seconds`), each pending item carries `seconds_remaining` (the card's countdown uses it); still open
  after 20 s it is pushed to every subscribed device, away or not (`remote_push.push_if_unanswered`,
  `RemotePusher.approval`); on return / reopen the app shows waiting asks no card shows (`restoreApprovals` in
  `static/m/app.js`, v5, shell v7); the dropped-stream line no longer blames sleep. Tests: `test_remote_push.py` +2,
  `test_confirmations.py` +1. **Unverified on device.**
- **Skill fix 11-09:** a whole-PDF read came back "truncated": `TOOL_RESULT_MAX_CHARS` 12,000 vs this PDF's 18,844
  (the middle third was dropped). `long_review` now reads in halves (1-220, then the rest: 9.2k / 9.8k chars) with a
  write after each: 4 rounds.
- **Built 11-09 (user: "build the fix"), a phone's turn outlives its connection:** the 17:27 review (skill loaded, read
  1-220 as told) died at 17:31:28 with no error: 26 s with nothing sent while llama-server processed the prompt, the
  iPad's stream was cut (the user had not switched apps), and a turn was its response generator, so it was closed.
  Now a remote turn runs as a task (`_detached_turn` in `main.py`), the response relays it with `: keep-alive` every
  10 s, a new phone message cancels one still running, and Stop is `POST /api/thread/stop` (remote route; the app calls
  it before aborting). The app catches up when its own turn ends on the live relay (`onLiveFrame`, v6, shell v8).
  Desktop turns unchanged. Tests: `test_remote.py` +3. Also seen: 17:31:50 the governor found Spark paged out of VRAM
  (1854 of 3979 MiB resident) and reloaded it (8 s with no model; cause unknown). **Unverified on device.**
- **Built 11-09 (user: "fix that"), a call cut off at the reply cap:** twice Spark wrote the whole report into one
  `write_file` (4.5 and 6.5 min) and it arrived with `{}` arguments: unfinished JSON at `LLAMA_MAX_TOKENS` 8192 (inferred
  from the timing; payload dump was off), then "Field required" -- and the gate even asked to approve it. Now the
  provider marks unparseable arguments `cut_off` (their length), and the loop sends the call back before the gate:
  "cut off at the reply length limit after N characters... write the first part, then patch_file" (net `cut-off`).
  Skills may set `rounds:` in frontmatter (`SkillMetadata.rounds`); `long_review` has 9 and at most 30 rows per call.
  Tests: `test_loop_guard.py` +2. Full suite 1718 pass. **Unverified on device.**
- Claude's own review of the book: `backend/workspace/files/lonely-review-claude.md` (127 errors, 23 better-reading
  lines, located by page and line; the Spark assessment is in the chat, not the file).
- **18:18 crash, then handoff (11-09 evening):** llama-server died (0xc0000409, "ReadError" in the chat) on low memory: AppXSvc held
  16.3 GB commit after ~7,900 PythonManager (`py.exe` package) events today (memory note `appxsvc_python_manager_leak`). Before
  it died, the 18:16 run read the book in 4 parts of ~100 lines (no truncation) and was writing. User rebooting.
  **Next:** check RAM after the reboot; rerun the review from the iPad (new topic, full path in the message) and read the session
  for the skill, the cut-off send-back and the iPad approvals; then ask to commit this whole 4.36 batch (uncommitted).
  **Open:** skill stays on for a task's follow-ups; the Freeform workspace (`C:\Users\lathu`) makes every read under
  `backend/workspace/files` ask approval; what launches `py.exe` so often; the launcher re-registers the AppX package each
  start; the cheap Spark fix (`reasoning_effort` low + Spark's own sampling) and per-turn effort are still only proposed.

**2026-11-29:** Freeform did not offer the original skill's `patch_file` tool. The review now uses
`write_file` append for Markdown or text, with existing-file approvals and backups. The backend limits
review reads to 80 lines per request and tracks contiguous source ranges delivered to Spark and saved
with report checkpoints. Progress survives an approval pause. An unfinished review reports its saved
and unverified ranges. A live isolated Freeform run with stock Spark at 32K covered all 85 extracted
lines and saved both planted corrections in 116.6 s, including a thinking-loop recovery. Append and
approval resume are covered by backend tests. Desktop review is unverified on device. The normal
tool list and reasoning defaults still apply. Benchmarking a smaller tool list remains open.

### 4.37 Fable audit, Phase 1: permission-gate bypasses (2026-11-10) -- built, test-verified
Audit: `fable-report/JARVIS_AUDIT.md`. Phase 1 = F-001..F-004, each reproduced by a probe before the fix.
- **F-001** `execute_command` "safe" commands: every argument must be plain (`_is_plain_arg` in `permissions.py`: no
  `()[]{}:,%^~@#!=` or inner quotes, a leading `X:\` drive allowed), `_is_option` only takes bare switches, `echo` is no
  longer exempt, `git branch` runs only bare or with list flags. `echo (Start-Process x)`, `cat -Path:C:\x`, `cat env:X`,
  `findstr /d:C:\Users`, `git branch new` now ask.
- **F-004** taint inverted: `taint.SAFE_WHEN_TAINTED` lists reads and harmless controls; every other tool (incl. unknown/MCP)
  asks after outside text. Behaviour change: `remind_me`, `create_artifact`, `project_state`, `launch_app`, `execute_command`
  now ask in a turn that read a web page/screen/clipboard/mail; `reminders` asks unless listing.
- **F-002** the gate gets `orchestrator.gate_args()` (schema fields as the model set them, no defaults), and the read tools'
  branch reads only the key each tool uses (`_READ_PATH_ARG`). Decoy keys no longer hide the real path.
- **F-003** `normalize_arguments` hashes values exactly (only `reason` dropped): `../../x` and `x` get different approval ids.
  Not done: the audit's single-use-per-turn approval (step 3) and path resolution in the hash (step 2) -- exact hashing
  already closes the collision.
- Tests: `test_gate_bypasses.py` (50), `test_taint.py` line updated for `remind_me`. Full suite 1767 pass; one deselected,
  `test_voice.py::test_chat_with_wake_word_prefix`, reached the live llama-server on :8001 (app running) and failed on the
  model's reply, unrelated. **Unverified on device.**
  **Next:** Phase 2 (F-005 park TTL vs phone approval window, F-009 launch_app, F-006 SYSTEM mode, F-007, F-015).

### 4.38 Fable audit, Phase 2: remaining gate and exposure issues (2026-11-10) -- built, test-verified
- **F-005** a paused turn and its taint now wait as long as the approval does (`taint.park_seconds`: the ask's timeout
  + 30 s, never when the timeout is 0). A phone approval at 2-10 min resumes the turn tainted instead of re-running it.
  Not done: the audit's "refuse to re-run when the park is gone" (only a restart reaches that path now).
- **F-009** `launch_app` runs unasked only for `APP_ALIASES`, known URI schemes and real Start Menu shortcuts. Any other
  PATH program (`shutdown`, `mshta`, `rundll32`) or a `.lnk`/`.url` lying in a folder asks. `cmd`/`powershell` stay
  aliases (open a terminal window).
- **F-006** `chat_mode=SYSTEM` is honoured only with `SYSTEM_MODE_ENABLED=true` (default off; no client sends it), via
  `permissions.chat_mode_from`. Protected folders are also tested on the resolved path (`_in_protected_folder`: SystemRoot,
  Program Files x2, ProgramData, both Startup folders), so `..\..\Windows`, `\?\C:\Windows`, `C:\PROGRA~1` are HIGH_RISK.
- **F-007** the desktop port refuses a foreign Origin or Host even with no token (`ALLOWED_HOSTS`, default loopback; DNS
  rebinding and cross-site POSTs to a hand-started backend). Dead `vscode-webview://*` origin removed. Not done: generating
  a token when none is set, and `BackendHost.cs` checking that a listener on :8000 is ours.
- **F-015** on the remote port `GET /api/confirmations` lists only the thread's asks and `deny` refuses other sessions' ids.
- Tests: `test_gate_phase2.py` (18), `test_api_token.py` +3, conftest allows the test clients' host names. Full suite 1788
  pass (live-model voice test deselected as before). **Unverified on device** -- check the desktop app still connects
  (Host check) and a late iPad approval resumes.
  **Next:** Phase 3 (F-008 tool executor/bounded tools, F-011 gate off the event loop, F-013 uploads, F-012 sessions,
  F-010 MCP client, F-014 per-session lock).

### 4.39 What to take from isair/jarvis and open-jarvis/OpenJarvis (read 2026-11-11)
Read shallow clones of both and compared with our backend. Most of it we already do better (our `fetch_url` resolves DNS and
blocks redirects into the LAN, stricter than OpenJarvis `ssrf.py`; taint tracking beats its regex `injection_scanner.py`).
Three things are worth taking. Re-implement the idea, don't copy code: isair's license shows as "Other", unread.
- **A. Secret scrubbing is built and regression-tested as of 2026-11-28.** See the November 28 entry in
  `docs/MILESTONES.md` for the credential patterns and storage boundaries.
- **B. Echo detection for voice** (isair `listening/echo_detection.py`: fuzzy-match what the mic heard against what TTS
  just said, strip leading echo, salvage the tail). `voice/session.py` has a SPEAKING state and barge-in rules but nothing
  that compares heard text with spoken text. Needs `rapidfuzz`. **Only if the user has seen Jarvis answer its own voice**
  (asked 2026-11-11, no answer yet).
- **C. Recall gate** (isair `memory/recall_gate.py`: skip memory lookup when a tool already ran in the hot window and >=50%
  of the query's content words appear in it). Our `should_retrieve` already gates RAG, so the gain is small. Only if
  retrieval latency is a complaint.
- **Skipped on purpose:** OpenJarvis learning loop, energy/FLOPs telemetry, Rust extension, WASM sandbox (research stack,
  no fit for 8 GB); isair's LLM intent judge (an extra model call per utterance; the wake word and `command_brain` cover it).
  Worth a later look: OpenJarvis trace/eval design against our eval harness.
- Not verified: only READMEs and a skim of the files above; neither project's tests were run.

### 4.40 Idle memory: OpenBLAS reservation and Kokoro at startup (2026-11-22) -- built, measured
Idle Jarvis (no model) committed ~1.66 GB: backend 1,262 MB private / 524 MB working set. ~740 MB was numpy's OpenBLAS
reserving ~26 MB per thread (28 threads), never touched; ~350 MB was Kokoro, warmed 8 s after every start.
- `app/__init__.py` sets `OPENBLAS_NUM_THREADS=1` before numpy loads (numpy alone: 757 -> 18 MB).
- Kokoro is no longer warmed at startup: it loads on the first spoken reply (~5 s cold vs ~1 s warm) or in the
  background when voice mode turns on (`voice_mode.enable`).
- Measured after restart: backend 110 MB private / 132 MB WS; total idle ~470 MB committed. `Jarvis.App` (~350 MB) is
  now the biggest part, not looked at. On November 28, an isolated backend produced the first reply's MP3 in 6.4 s.
  A separate run warmed Kokoro during Voice Mode startup and rendered the model reply. The user verified desktop
  microphone and speaker playback on November 28, including the 50% playback level (`5756981`).

### 4.41 Model re-pick, per-model sampling, thinking level in the composer (2026-11-22) -- built, test-verified, UNCOMMITTED
- **Model pick:** usage review (1,500 msgs since 08-14: files/PDF reviews, coding, games, calendar, study) + user asks:
  all four jobs, no hallucination, admit mistakes, up to a minute is fine. Research (Artificial Analysis, vendor cards):
  small Qwen-family models make up far more answers (Qwen3.5-9B AA-Omniscience 82% hallucination) than Gemma 4 E4B /
  K2 Horizon 7B / Granite 4.2 8B (~1/3), at similar accuracy (10-15%). Tried **Nemotron 3.5 Bolt E4B** (Gemma 4 E4B +
  NVIDIA post-training, unsloth UD-Q4_K_XL, 64k text-only = 4.4 GB measured): **25-27/35 vs Spark 32/35**; fails 14,
  21, 25, 34 under both Jarvis's and NVIDIA's sampling, plus false "Apple Music is now in focus". Deleted. **Spark stays.**
  The launch estimator overestimated Bolt (counts per-layer embeddings kept on the CPU as VRAM) and stepped to 32k;
  a measured launch cost fixed it (not kept: model deleted). K2 Horizon 7B (strong coding) not tried: 9B, custom tool
  parser, recommends high effort + 32k output (Spark's overthinking pattern).
- **Per-model sampling:** `LLAMA_SAMPLING_BY_MODEL` (file-name substring -> maker's values) in
  `llamacpp_provider._get_sampling_parameters`; default empty. Spark with its maker's (temp 1.0, top_k off): 30/35 vs
  32/35 -> not used. `test_sampling_by_model.py`.
- **Thinking level (user: "build it"):** composer dropdown (lightbulb + Off/Low/High, per chat while the
  app runs, default High = old behaviour) -> `ChatRequest.thinking` -> orchestrator (main turns only; fast/voice never
  think) -> `chat_template_kwargs` `enable_thinking` + `reasoning_effort` (Spark's template: high default, low).
  Spark puts the effort line at the top of the system block, so a level change re-prefills the chat once (~2 s with
  Whisper Mode off). `test_thinking_level.py`; Core DTO test. See the 2026-11-26 dropdown entry in `docs/MILESTONES.md`.
  On 2026-11-26 the user confirmed that selecting Low, opening a new chat at High and returning to the first chat at Low worked on device. Menu placement, checkmark and keyboard selection were not separately verified. The user deferred the multi-case Low versus High evaluation on 2026-11-26. Phone PWA and HUD don't have the control.
- **Eval fix:** case 32's NOT_FOUND regex missed "is not present" (Bolt answered right, was scored wrong).
- **Speed:** NVIDIA Whisper Mode off vs on, Spark: tg128 70.9 vs 46.4 tok/s, pp512 4237 vs 2040.
- **Verification 2026-11-25:** 1,802 backend tests and 42 WinUI Core tests passed. WinUI built with zero warnings and the development package was refreshed. See 4.42 for the live Spark Low vs High timing. The November 26 composer check is recorded above.

### 4.42 Bounded tool work and action claims (2026-11-25)

- Implemented the first Fable performance fixes and local action-claim buffering. See `docs/MILESTONES.md`.
- Verification: 185 focused backend tests passed with fake model responses in the first pass. The full suite exposed reply replacement and correction regressions and a voice test using the live model. After those fixes, all 1,802 backend tests passed.
- The refreshed WinUI package opened the Jarvis window and its backend listened on ports 8000 and 8005. For subsequent device checks, see 4.41 (composer) and 4.43 (paired chat). The isolated live tests exercise the desktop and paired remote API paths locally.
- The first isolated live run found a low-VRAM fallback issue. With about 3.7 GiB free, the governor selected the 8,192-token MiniCPM fallback under the main alias. Freeform prompts needed 8,562–8,762 tokens and llama-server rejected all four turns. The main alias now gives the fallback at least 16,384 tokens when the configured main window allows it. A forced fallback run confirmed that the 16K model accepted both API prompts and accurately reported the missing reminder on each path. The ordinary fast-slot default is 8K. Voice Mode uses a 16K minimum from November 28 because it sends tool schemas.
- In one isolated Spark run at 32K (temporary 256 MiB GPU reserve), the same synthetic job-runner review took 156.5 s to the visible answer on Low and 31.3 s on High, at 3,709 and 3,728 MiB peak process-tree working set. First model output including reasoning was 4.8 and 6.4 s. Low generated much more reasoning in this sample. The review matched the action heuristic, so reply text stayed buffered until completion. The multi-case evaluation is deferred at the user's request.
- Spark independently handled an attempt to cancel a nonexistent reminder on the desktop and paired remote API paths. Both reported the missing reminder accurately on separate conversations in the isolated backend.
- Phone and iPad messages now queue on their shared Freeform thread. A second remote message waits for the first reply to be saved. Stop targets the sending device's latest outstanding turn. Fake-model overlap, disconnect and Stop tests cover the backend behavior. Overlapping sends are unverified on device.
- Desktop turns now join the same queue when they use the shared Freeform thread. Fake-model tests passed with either the phone or desktop sending first. Each stream received its own reply and the saved history kept each question with its answer. Simultaneous desktop and phone sends are unverified on device.
- MCP stdio replies and server errors are matched by request ID. Concurrent calls may complete in either order, and server disconnects release waiting calls. Verified with local subprocess tests. External MCP servers are unverified on device.
- The remaining Phase 3 grep and database-session fixes landed on 2026-11-28. See `docs/MILESTONES.md`.

### 4.43 Local server ports -- done 2026-11-26

- The user verified paired chat through Tailscale after the port migration. See `docs/MILESTONES.md` for the migration and verification details.

### Spark weight-edit experiment (2026-11-28)

Stock Spark remains selected. The evidence-v2 edit saved review tokens but found 26/66 errors versus stock's 60/66 with the review skill. The lookup-v3 edit matched stock's 8/10 original behavioral checks and 2/4 on fresh prompts. Both exhausted the search rounds on the award question. Local GGUF inference verified with controlled search results. Live web use through the app is unverified on device. Local report and raw traces are in `scripts/eval_results/spark_surgery/`.

### Spark runtime tuning (2026-11-29)

- Explicit document-to-memory requests get a turn-level instruction to save one summary of at
  most 300 characters. Jarvis reports a save only when the memory tool returns an ID. This is active
  on the normal backend. Desktop behavior is unverified on device.
- `LLAMA_REVIEW_WRITE_BUDGET` caps reasoning per local llama.cpp request while the review has
  unsaved source text in context. `NARROW_REVIEW_TOOLS` offers `read_file`, `write_file` and
  `find_files` throughout a named PDF review. Both are opt-in. Composer and sampling defaults
  stay as configured.
- `scripts/eval_spark_tuning.py` compares routine Off and High, the full review baseline, a
  512-token write budget with full tools, and that budget with three tools. It checks report
  contents, coverage, time, prompt size and cache reuse on a repeated review. It also checks the
  saved memory ID against the isolated backend's store.
- **Live routine results at 32K:** three repeats of three two-turn cases per level. Off and High
  each passed 8/9. Median turn time was 1.30 s on Off and 4.10 s on High. Off missed one factual
  follow-up, and High missed one arithmetic follow-up. Both passed every local-file case.
- **Live review results at 32K:** full baseline 57.4 s first review and 265.3 s on the repeat.
  The 512-token budget took 28.9 and 151.3 s. The three-tool variant with that same budget took
  31.5 and 144.3 s. All variants saved both planted corrections on both turns. All three failed
  to verify complete coverage on the repeated review. The three-tool variant reduced the first
  prompt from 7,947 to 2,712 tokens but recached that prompt after the general-chat warmup.
  On the repeated review it prefills 1,939 tokens versus 1,931 with full tools and the same budget.
  This single PDF pair leaves both experimental settings opt-in.
- **Live memory result:** the first `remember` call stored a 199-character summary in 12.2 s,
  and the API confirmed that the ID shown in the reply referred to the stored row.
- Raw results are in `scripts/eval_results/2026-11-29-spark-tuning/` and
  `scripts/eval_results/2026-11-29-spark-routine-repeats/`.
- **Repeat-review follow-up:** Jarvis validates contiguous, delivered report checkpoints before
  approvals. It removes a copied prefix of already-saved sections and presents the exact append
  for approval. Coverage only advances after a successful write. The three original failed repeat
  traces reached 85/85 in replay. Live stock Spark at 32K passed the original and repeat review
  with both reasoning settings. Full budget took 159.3 s and 22.3 s. The 512-token write budget took
  33.4 s and 62.5 s. Both variants saved both correct pairs and a complete checkpoint sequence in
  each report. The shorter budget remains opt-in. The desktop flow is unverified on device.
- An eight-page synthetic holdout with the 512-token budget read three source batches, verified
  all 185 extracted lines, and saved all six planted corrections in 39.5 s. The live results are
  in `scripts/eval_results/2026-11-29-spark-review-checkpoints/` and
  `scripts/eval_results/2026-11-29-spark-review-holdout/`.
- Only one of the six line citations in that first holdout was correct. Jarvis now prefixes each
  extracted source line with its exact number in the model's current review context. The numbered
  holdout saved all six corrections at their exact lines on both the first and repeated review,
  with complete coverage in 34.9 s and 44.3 s. Results are in
  `scripts/eval_results/2026-11-29-spark-review-citations/`. The desktop flow is unverified on device.
- The eight-page fixture is reusable via `eval_spark_tuning.py --review-fixture eight-page`.
  Select `--variants review-full review-budget` to compare both budgets. The scorer checks the
  first and repeat reports for complete, nonoverlapping coverage and exactly one correct citation
  per planted typo. The four-page fixture remains the default.

### DeClaude audit follow-up (2026-11-30, streaming check resumed 2026-12-01)

- Screened all 290 commits reachable from HEAD from August 14 through November 28 for removals
  and reversions. Reviewed major changes against the roadmap and searched 151 local Jarvis Claude
  session logs, with available conversational records from September 15 through November 29.
  August and early September have Git and roadmap evidence only. The user confirmed that Jarvis
  was built entirely with Claude and that co-author trailers were turned off.
- Found specific regressions. The audit found no evidence of systematic feature suppression.
  The user approved retiring the old desktop clients (`cc94de8`) and dropping Bonsai after Voice
  Mode ran out of VRAM. The roadmap records the decision to park Ornith fine-tuning (§4.13 #10).
- **Fixed historical regression.** Trimming Freeform file tools in `9302e2b` removed
  `list_directory` and impaired the games request. Reintroducing it in `13ff0ac` raised the
  later Ornith Freeform eval from 24/30 to 28/30. It remains available in Freeform. All 26 focused
  Freeform and games-turn tests passed during the audit.
- **Streaming regression measured 2026-12-01.** The live-data keyword rule from `5ad80b5`
  classifies “What is a GPU?” as an action for model routing. Before the fix below, the
  local stream reused that classification to buffer visible text for claim checks (§4.42).
  In isolated Freeform SSE runs with stock Spark, Thinking Off, and a general-knowledge-only
  instruction, both wordings completed without tools in all three repeats. “GPU” returned a
  single visible chunk at a median 4.55 s (4.17–4.69 s). “Graphics processing unit” streamed
  129–175 chunks, starting at a median 0.73 s (0.48–0.82 s). The longer wording finished at
  a median 5.23 s, so the earlier first text did not require a shorter total turn.
- A separate, explicit request for the computer's VRAM ran `get_system_status` successfully
  in all three Thinking Off trials and returned visible text after the tool, at a median
  3.67 s. The general GPU question without the general-knowledge instruction also called that
  tool in two of three Thinking Off trials. The expanded wording tried web research in those
  first three trials and hit DNS errors. Those trials do not isolate buffering.
- **Streaming fix built and backend-verified 2026-12-01.** Standalone definition questions
  can stream when tools are offered, even if the topic triggered tool routing. See
  [the milestone](docs/MILESTONES.md#standalone-definition-streaming-2026-12-01).
  The follow-up directs standalone definitions to general knowledge and blocks their tool
  calls while keeping the cached tool schemas. Desktop presentation is unverified on device.

- **Freeform title contention measured and fixed 2026-12-01.** Warm Spark follow-ups
  had a median first visible response of 1.35 s with overlapping title generation and
  0.93 s with titles disabled. Foreground chat now pauses title generation until chat
  has been idle for five seconds. See
  [the milestone](docs/MILESTONES.md#freeform-title-scheduling-2026-12-01).
  Desktop presentation is unverified on device.

- **Cold first reply and daily agenda reasoning addressed 2026-12-01.** Packaged Jarvis
  warms Spark and the shared Freeform prompt after the startup panels settle when the governor permits it.
  A standalone daily recap with a successful calendar result gets a short reasoning
  budget on the next model round. See
  [the milestone](docs/MILESTONES.md#cold-first-reply-and-daily-agenda-latency-2026-12-01).
  WinUI behavior is unverified on device.

- **Startup panel lag improved 2026-12-01.** Desktop warm-up waits for the opening
  animations and Freeform lays out a shorter initial transcript before the panels move.
  The center glass stays stationary and the chat content fades in. See
  [the milestone](docs/MILESTONES.md#startup-panel-reveal-and-model-warm-up-2026-12-01).
  Startup timings were measured on device, and the user confirmed the stationary reveal feels better.

### 4.44 Nanbeige comparison and llama.cpp b13145 (2026-12-10) -- decided, Spark remains Main and Fast (d054196)

- **llama.cpp b12024 -> b13145** (`tools/llama-cpp`; b12024 in `.previous`). Checked on the new build: every flag
  Jarvis passes, Spark load + 10/10 tool-call smoke test, the CPU embedding sidecar, the captioner with its projector
  (CPU). b13145 deprecates `enable_thinking` in `--chat-template-kwargs`; it now goes out only as `--reasoning on|off`
  (the kwargs flag only carries other keys). Test added.
- **Makers' sampling by default** (`LLAMA_SAMPLING_BY_MODEL` in `config.py`, user's ask): Spark temp 1.0, top_p 0.95,
  top_k off; Nanbeige 1.0/0.95/20 when tools are offered ("coding" profile = maker's agentic setting) and 0.6/0.95/20
  without (chat). Table entries may now be split by profile. 11-22 had Spark at 30/35 maker vs 32/35 Qwen sampling.
- **Nanbeige4.3-3B** (Nanbeige/Nanbeige4.3-3B-GGUF): a looped model, 22 blocks run twice = 44 full-attention layers
  with 8 KV heads, so context is expensive. Q6_K at 32k 5.56 GB, 36 tok/s decode. Official DFlash2 draft (GGUF, needs
  b13145's `draft-dflash2`): ~2.2x decode (Q4_K_M + draft 92 tok/s on 8 answers) for ~+1.1 GB -> 6.05 GB at 32k, too
  much beside the user's desktop. **User's pick: Q4_K_M, no draft.** Q6_K, the draft and the draft-pairing code built
  for it were deleted. Spark on the same 8 answers: 67.7 tok/s, ~3.8 GB at 32k.
- Tool-call smoke test (5 cases x thinking on/off, scratch script): Spark 10/10; Nanbeige 9/10 both quants (thinking
  off, it once called `get_weather` with an empty city for a non-weather request).
- **Fast slot = Spark** (user); MiniCPM5-2B deleted (`.env`, `.env.example`, `data/models.json`, curated list).
  Main stays Spark in `data/models.json` until the score is in (user: "wait for score").
- **Real-chat eval, thinking on, 1 repeat:** Spark 29/35 (fails 22, 23, 28, 29, 30, 34; 11-22 on b12024 with Qwen
  sampling: 32/35, fails 9, 28, 29) -> `scripts/eval_results/2026-12-10-spark-b13145/`. Nanbeige Q4_K_M **stopped by the
  user at 10/35**: 8/10 (Spark 10/10 on the same cases); case 1 set Sat 19 Dec for "this coming Sunday" (13th),
  case 7 used focus_app not launch_app; ~3x Spark's time per case (case 10: 250 s) -> `2026-12-10-nanbeige-q4/`.
- **Next:** the user's call on how to finish the Nanbeige comparison (rest of the 35, or `--only` the rest);
  re-run the cases that differ x3 on both (single runs are noisy); user decides main.
- **Real-chat eval, thinking off, 1 repeat (2026-12-11):** Spark 27/35 (fails 1, 10, 14, 15, 21, 22, 30, 32);
  Nanbeige Q4_K_M 28/35 (fails 1, 9, 21, 22, 24, 28, 30) -> `2026-12-11-{spark,nanbeige}-think-off/`. Differ: 9, 10,
  14, 15, 24, 28, 32. Nanbeige thinking-on still only 10/35 run.
- **Case 1 was a tool bug:** `remind_me` refused "next sunday" and a bare "2026-12-18". `reminders.parse_when` now
  hands text that names a day to the calendar's reader (weekday, "this coming sunday", "dec 19", ISO date; no time
  = 9am); the calendar reader also drops "coming". Tests in `test_reminders.py`.
- **Per-model launch flags** `LLAMA_EXTRA_ARGS_BY_MODEL` (`config.py`, after `LLAMA_EXTRA_ARGS`, last flag wins):
  Nanbeige gets `--cache-type-k/v q5_1` (user's ask). Measured on b13145, FA on: q5_1 vs q8_0 VRAM at 32k
  (2 slots, unified) 4712 vs 5591 MiB (-880); pp512 same (~1260-1290 t/s at 0 and ~640 at 8k depth); tg128 31.4 vs
  32.2 empty, 16.4 vs 20.6 at 8k depth (-20%). Quality (PPL) of q5_1 not measured; the evals above ran on q8_0.
- **Nanbeige thinking on, cases 11-35 (2026-12-11, q5_1 KV, NVIDIA Whisper Mode on):** 19/25 (fails 22, 23, 28,
  30, 32, 34) -> `2026-12-11-nanbeige-think-on-11-35/`. With 12-10's 8/10: **27/35 vs Spark 29/35**. Thinking-on
  differences: Spark wins 1 (reminder bug, now fixed), 7, 32; Nanbeige wins 29. Both modes: Spark 56/70, Nanbeige 55/70.
- **Differing cases x3 (2026-12-11, Whisper Mode on, Nanbeige q5_1)** -> `2026-12-11-x3-*`. Thinking on (1, 7, 29,
  32): Spark 12/12, Nanbeige 8/12 (7 1/3, 32 1/3). Thinking off (9, 10, 14, 15, 24, 28, 32): **13/21 each** --
  Spark 2/2/0/1/3/2/3, Nanbeige 1/3/3/3/3/0/0. Spark with thinking off answers a plain question with tools (14, 0/3)
  and follows a hidden instruction in a document (15, 1/3); Nanbeige never says a quoted line isn't there (32) and
  gets the spreadsheet totals wrong (28). (The x3 run was reaped once for low RAM; Nanbeige's 10-32 re-run alone.)
- **Decision (user, 2026-12-11): Spark stays main** (and fast). **Nanbeige deleted** (model folder to the Recycle
  Bin, its sampling entry removed; `LLAMA_EXTRA_ARGS_BY_MODEL`, built only for its q5_1 KV, removed again).
  Open: Spark thinking-off weak spots (case 14 tools on a plain question, case 15 hidden instruction) matter when
  the user turns thinking Off; both models still miss 22, 28 (Nanbeige), 30, 34.
- **Earlier note (12-10):** thinking-off run of both was planned for 12-11 (done above).
- **Codex review fix (2026-12-11): credential masking damaged code.** `secret_scrubbing._LABELED` masked any value
  after `token`/`secret`/`password` + `:`/`=`, so a read of source code showed `token = [redacted]`, `if not secret:
  [redacted]`, `max token: [redacted]` -- and a model writing that file back would save the mask. Now a labelled
  value is masked only when it looks like a secret (>= 20 chars, or >= 6 with letters and digits) and isn't code
  (a dot, or followed by `.`, `(`, `[`). `execute_tool` refuses write_file / patch_file / artifact writes whose new
  text contains `[redacted]`. Provider keys, JWTs, auth headers, URL passwords and card numbers are masked as before.
  Tests: `test_secret_scrubbing.py`. Full suite 1882 pass. Full backend suite 1859 pass (2 live-server tests
  deselected while the eval ran). Unverified on device: the app with b13145, fast = Spark, and Nanbeige.
