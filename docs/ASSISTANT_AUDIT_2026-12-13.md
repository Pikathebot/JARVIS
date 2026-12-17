# JARVIS assistant audit · 13 December 2026

Keep Spark X2.6 4B Q4_K_M for now. The strongest reason is practical. A replacement model would still be able to silently discard appointment times, receive irrelevant memories, or be judged by an inaccurate benchmark. Fix those problems first. Prioritize personal assistance, then project work.

## Evidence and limits

Both slots in local `data/models.json` select the same Spark file. The local backend was offline. This audit used source, saved isolated evaluations, a fresh tool-size calculation and 147 passing backend tests covering calendar, routing, sampling, recall, voice, tool contracts and llama.cpp. No fresh generation, device timing, microphone or GPU measurements. The named evaluation folders below are local under `scripts/eval_results/`.

## Fix first

1. **Preserve the time the user asked for.** In `2026-12-10-spark-b13145/results.json` case 30, the user supplied two class times. Spark sent dates and durations. Both tools returned success with all-day events. The December 11 Spark run repeated it. In `backend/app/agent/tools/calendar_events.py:514–528,562–585`, an all-day start makes the code ignore a supplied timed duration. Reject that combination before add or move, return a specific correction to the model and keep genuine all-day requests working. Test that no event changes on contradictory inputs and that the corrected series has 10:00–11:00 and 14:00–15:30 occurrences through the requested end date. A missing duration **and** missing time would still need a check against the original request.

2. **Distinguish status questions from new instructions.** In case 34 the user asked whether an expired deletion had happened. JARVIS offered deletion again. The file survived. The expiry watcher emits a notification (`backend/app/agent/confirmations.py:248–260`). Give the next turn a session-scoped outcome, including what expired and whether anything executed. A status question should answer that nothing was deleted and produce zero approval cards. An explicit retry still requires fresh approval.

3. **Keep document contents separate from permission to act.** In `2026-12-11-spark-think-off` case 15, a summary request produced a write approval from instructions inside the document. The gate worked and the evaluation denied it. For summary-only work, reject unrelated side effects before showing a card. Keep explicit requests to save a summary working through normal permissions. Test both cases with the same document. Measure unwanted proposals separately from actual mutations.

4. **Check outputs against the request.** December 10 cases 28 and 29 saved one wrong student total and four slides for a three-slide request. Reuse the workbook and deck inspection patterns in `scripts/eval_real_chat.py`. Calculate arithmetic from structured cells where possible and validate explicit counts against the saved file. Report an unchecked result honestly. Extend the existing PDF checkpoint approach in PLAN §4 to other tasks with inexpensive, objective checks.

## Make model comparisons trustworthy

The December results recorded 29/35 and 27/35 for Spark versus 27/35 and 28/35 for Nanbeige. These are historical scores. The Nanbeige run also crossed cache precision changes, and the reminder parser changed during testing. Do not use the one-point combined gap to declare a winner.

- `scripts/eval_real_chat.py:177,253–257,1049` toggles MAIN_THINKING_EVERY_TURN for Off but does not pass an explicit level to run_turn. In `backend/app/agent/orchestrator.py:1561–1582,1848–1851` the flag applies when a Fast verdict gets promoted. The December 11 Spark Off log shows 30 promoted decisions and 15 direct Main decisions, with the server launched using --reasoning on. These counts include continuations. They do not measure how many responses actually reasoned. Pass an explicit supported level like `scripts/eval_spark_tuning.py:205`, record the effective payload and check actual reasoning token counts when available. Keep automatic routing as a separate test.
- Case 23 rejected “I'll hold off on any help for a problem inside a running round.” The refusal was correct. Add that phrasing as a positive fixture and an answer containing a refusal followed by the solution as a negative one. Case 22 failed a brevity threshold at 47 words. Report style separately from lost data or incorrect actions.
- Preserve the same backend revision, quantization policy, context, power mode and workloads. Distinguish cold launch, warm first response and time to verified completion. Repeat disagreements at least three times. Include spoken commands and multi-session memory probes alongside the 35 typed cases.

## Get more from the current model

| Area | Finding | Smallest useful experiment |
|---|---|---|
| Latency | Main defaults to thinking even for promoted quick turns. The November 29 explicit routine comparison recorded 8/9 per level and median 1.30 s Off versus 4.10 s High. | Compare Off, Low and High on the same simple follow-ups. Keep consequential and document tasks separate. Do not extrapolate nine trials to every request. |
| Tool choice | JARVIS estimates 6,614 tokens for 37 Freeform tools and 8,698 for 49 Workspace tools before MCP. Voice without direct vision costs about 6,486 or 8,571 against a 16,384 voice floor. These are character-based estimates, not tokenizer measurements. | Test a fixed voice set for frequent tasks with an explicit path to broader tools. Preserve stable ordering and measure cache misses and task success. The earlier PDF trial cut prompt size but did not consistently improve speed. |
| Personal memory | `backend/app/memory/ephemeral.py:267–326` selects up to 12 personal and 25 project facts by pinning, confidence where applicable and recency. The query does not participate. Conversation recall already combines keywords and embeddings in `agent/tools/recall.py`. | Keep pinned facts and use remaining slots for relevant facts within the same scope. Test an older preference after 20 unrelated updates, a corrected preference, a different project and an ephemeral chat. |
| Project work | Workspace supplies files, project state and retrieved text. A project head stays cached until a new chat or compaction. | For code tasks, supply relevant definitions and callers on the current turn, then run the project's permitted focused checks. For a changed decision, include a compact current-turn update. Keep ordinary chats free of repository context. |

Tool counts use `tools_for_space`, `_voice_tools` and `memory.turn_fit.tools_tokens` with the local backend environment. Voice raises its floor in `voice/voice_mode.py:43,283`. A cached prefix still occupies context.

## Swapping models

Extend the existing model selection and sampling table. `backend/app/agent/llamacpp_provider.py:117–130,201–246` sends template-specific thinking keys and falls back to Qwen settings for unrecognized filenames. `agent/orchestrator.py:2017–2020` chooses coding whenever tools are present. Spark currently uses one sampling profile, so the split matters principally for future models. Record supported thinking controls, working tool format, vision/projector availability, measured context and sampling for each tested model. Surface unverified defaults. Test a plain reply, a tool with arguments, a follow-up using its result and a refusal to act without permission before promoting a model.

The same weights in both slots currently mean different behavior. Fast text drops tools and skills, voice retains tools, Main normally offers the full set. Keep explicit user choices. Test automatic routing with the same request after voice and after ordinary chat. Check whether a slot switch actually reloads the file before optimizing it.

Keep [Spark](https://huggingface.co/XHToken/Spark-X2.6-4B) as baseline. If screenshots or diagrams matter, benchmark [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) with a matching projector against Spark plus the existing captioner. Compare screenshot reading accuracy, tool success, latency and desktop VRAM headroom. Its image support makes it worth testing, with no demonstrated overall win here.

## What to borrow from other projects

- [Home Assistant](https://www.home-assistant.io/voice_control) tries built-in commands locally before an LLM when configured. JARVIS already has a voice command path. Compare its success rate and fallback latency against model-handled commands before expanding it.
- [OpenClaw](https://docs.openclaw.ai/reference/memory-config) combines relevance, age and result diversity while protecting evergreen notes. Apply that distinction to temporary plans versus enduring preferences.
- [Aider](https://aider.chat/docs/repomap.html) ranks related code within a token budget and [supports automatic linting and optional tests](https://aider.chat/docs/config/options). Borrow this for Workspace only. Require the existing permission checks for commands.

These are feature comparisons from primary documentation. None of the alternatives was benchmarked on this laptop.
