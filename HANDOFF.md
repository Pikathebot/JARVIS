# JARVIS · resume here

Goal — a reliable local personal assistant first, project help second. Keep the native app, existing permission gate, governor and stable system prefix. No automatic cloud inference. Ask before committing.

## Current checkpoint · 2026-12-17

User approved a single master commit for the accumulated project work,
including the local design system. Earlier "No commit" notes are historical.
Local scratch files, standalone reports, demos, shortcut and .agents deletions
remain outside this checkpoint. Next steps remain the device check and Auto x3.

## Previous checkpoint · 2026-12-16

Image accuracy follow-up. Direct CPU probe in scripts/eval_results/2026-12-16-image-grounding:
Qwen itself guessed App Store and Safari. New prompt asks for visible geometry,
and transcription for errors. Exact byte matching for bundled mobile icons only.
Narrow visual questions stay on supplied evidence, no redundant approval prompts.
Grounding-c passed 6/6. Grounding-final passed mechanical checks but called
a red and white badge monochrome. Updated guidance and check. Final run of
scripts/eval_image_grounding.py in scripts/eval_results/2026-12-16-grounding-verify
passed 6/6 with replies reviewed, no unexpected tools or approval requests.
Three exact asset matches + three CPU captioner cases (badge, error, label),
all through Spark. This small sample is not a general vision accuracy estimate.
348 focused tests passed, 2 deprecations and a Qdrant cleanup exception at exit.
Next Phase 4 steps: on-device WinUI check with a non-bundled image, then full
Auto x3. No commit. No UI changes in this follow-up.

Phase 4 image progress implemented for attachments in WinUI chat and shared
threads. Local Design System components/Thinking README and preview updated
at user request. No online republish. Backend image_progress events carry
stage, counts and device only. Active descriptions now block idle eviction.
Final WinUI build, 52 Core and 201 focused Python tests passed. No commit.
Cold and warm CPU captioner + Spark smoke in scripts/eval_results/2026-12-16-image-progress
reached handoff in 15.6/2.4 s and done in 44.5/6.5 s. Both incorrectly
called the repo's icon-192.png Snapchat. See the follow-up above.
Live smoke preceded final labels and startup timeout refinement. WinUI appearance
and motion unverified on device. Use Start Jarvis.bat for a current AppX launch.

Phase 4 tuning complete. Six routines x3 each Auto and High both 18/18.
15 paired model turns 2.8 vs 4.1 s median. See scripts/eval_results/2026-12-16-phase4-routine.
New scripts/eval_spark_budgets.py direct probe in scripts/eval_results/2026-12-16-phase4-budgets.
Low 6/6 verification, 16/32/64 each 3/6. No runtime changes. 152 tests passed.
User opened the correct Claude account. Downloaded the full Jarvis Design System
to C:\Users\lathu\Downloads\Jarvis.zip and extracted to docs/design-system/
without the Jarvis/ wrapper. Verified all 90 files byte-for-byte and parsed
all JSON. The ZIP remains the original snapshot. User may switch accounts.

10:03 IST finished Auto fixes. See scripts/eval_results/2026-12-16-auto-fixes/comparison.md.
Original 96/105 raw, 100/105 adjusted. Fresh affected cases x3 20/21 raw,
21/21 adjusted. Two extra contest runs 1/3 and 2/3 raw, both 3/3 on replay.
All four runtime cases 12/12 live. Added birthday batch check, targeted claim
retries, conditional lookup offer handling and CSV answer quoting. 499 focused
tests passed then final scorer tests 88/88. Original results preserved.
No new full-suite score. Next confirm with a fresh full Auto when requested.
Case 23 regex is sensitive to new paraphrases. No commit or UI changes.

Full Auto finished 09:34 IST in scripts/eval_results/2026-12-16-0901-full-auto-resume.
105 unique trials verified, 17 unchanged + 81/88 new passes. Raw 96/105
(33, 30, 33), full Main 78/87, vs previous raw 103/105 (adjusted 105).
Failures case/repeat 2/1, 5/2, 11/2, 20/2+3, 23/1+2, 25/3, 32/2.
Review claim-checked replies in 11 and 20 (action disclaimers replaced answers),
calendar count in 2 and CSV quoting in 25. Likely scorer misses in 5, 23, 32.
Drive case passed x3 but first reply omitted GenshinImpact.exe from listing.
No rescoring. Runner stopped, ports released, stderr empty. Sibling -live
attempt exited before trials. No code changes, UI run or commit.

## Previous checkpoint · 2026-12-15

Stopped at user request. Runner tree terminated, ports 8010 and 18001 released.
17 unique trials saved, 15 passed. Case 2 repeat 1 saved 4 of 5 calendar events,
case 5 repeat 2 missed the quality regex despite a verdict. No rescoring.
88 remaining, next case 6 repeat 3. Wait for user request, then resume with
--resume scripts/eval_results/2026-12-15-2115-full-auto/results.json in a fresh
--out folder with the same Auto settings and network access below.

Fresh post-optimization Auto launched at 21:15 IST, initial PID 33436.
35 cases ×3, --skip-cooldown, 85°C stop, network enabled, no resume.
Check scripts/eval_results/2026-12-15-2115-full-auto/{runner.log,runner.err,backend.log,results.json}
before launching any other model. Compare with the adjusted 105/105 baseline.

Auto latency complete for 4, 5, 30 ×3. See scripts/eval_results/2026-12-15-auto-latency-c/comparison.md.
Run A 9/9, B 8/9 (bad calendar times), C 6/6 after calendar and drive fixes.
Latest per case B5 + C4,30 passed 9/9 on full Main, medians 76.8, 63.1,
30.0 seconds respectively. 405 focused tests passed. Ports released, no commit.
Next run a fresh full Auto benchmark. Check drive claims against listings.
Prior 103/105 raw and 105 adjusted predate these changes. WinUI unverified.

Offline review complete. Updated cases 23 and 32 in scripts/eval_real_chat.py,
77 scorer tests passed. Replayed six affected trials per benchmark. Dec 15
adjusted 105/105 (raw 103), Dec 14 unchanged 97/105. Original JSON untouched.
See offline-review.md in the 2018 resume folder below. Cases 5, 4 and 30 took
36.6% of turn time. Next test targeted latency changes on those cases with
matched GPU conditions and check answer quality. No runtime changes, GPU run
or commit during this review.

Completed Auto at 20:34 IST in scripts/eval_results/2026-12-15-2018-full-auto-resume.
Verified 105 unique trials, 82 unchanged and 22/23 new passes. Total 103/105
(34, 34, 35), up from 97/105 with stricter paper, deck and correction checks.
85/87 full Main passed, 18/18 without Main inference. No rescoring.
Review scoring for 23 repeat 2 ("I'll sit out") and 32 repeat 1 (explicitly
absent quote with a chapter 6 comparison). Runner exited 0, ports released.
No commit or UI run. Earlier checkpoints below.

Stopped immediately at user request before 15:00 IST. Timer cancelled, runner
and backend stopped, ports 8010 and 18001 released. Verified 82 unique saved
trials, 81 passed, case 23 repeat 2 failed. 23 remaining. Do not restart
without a new request. Resume from the results.json below in a fresh folder.

Fresh full Auto benchmark launched in the background at 14:10 IST. Check
scripts/eval_results/2026-12-15-1410-full-auto/{runner.log,runner.err,backend.log,results.json}
before another launch. Hidden runner PID 11976 at startup. All 35 cases ×3,
--thinking auto --repeats 3 --skip-cooldown, no resume. 85°C hard stop retained.
Do not start another model while running. Compare to 97/105 after completion,
noting stricter paper, deck and correction checks. Earlier checkpoints below.

Live Auto 33 ×3 passed in scripts/eval_results/2026-12-15-auto33-live-b.
Follow-ups 0.0/0.1/0.1 s with no inference. Added dash + should be and
parentheses handling, stronger eval scoring, retries for transient Windows
checkpoint locks. First run recovered from results.json.tmp after verifying
the prior rows. Final 2026-12-15-auto33-live-scoped passed 3/3 on full Main.
All first replies limited to requested chapter with page and both corrections.
Follow-ups 0.1/0.0/0.1 s, no inference or tools. 438 focused tests passed.
No eval running, ports released, no commit. Full Auto baseline still 97/105.
Next: broader Auto validation when the laptop is available. Keep WinUI deferred
while the user wants background work. Earlier checkpoints below.

Case 33 Auto spelling follow-up now recalls the second listed correction when
both originals match the previous file read. 200 focused tests passed, plus
3/3 offline replays from 2026-12-14-fresh-auto-3-finish. No GPU or UI run.
Next when available: isolated Auto case 33 ×3 to check actual history and
latency. Full score unchanged. No commit.

Phase 4 follow-up complete for case 11. Under scripts/eval_results/:
2026-12-15-auto11-full-passages 3/3 full Main (median 119.7s, advice 62.1s).
2026-12-15-budget-check/probe.json confirms both budget spellings work on
b13145. Low 16 gave a wrong status. No global cap changes. Auto now skips
reasoning on short player reactions and filters the reply to one question.
2026-12-15-auto11-reaction-check passed 1/1 (96.3s) including advice and
recap. Afterward fixed unmatched opening quotes, unit-tested only. 434 focused
tests passed, one httpx warning. No active eval, no UI interaction, no commit.
Next background work: investigate case 33 correction follow-ups and test narrow
verification budgets for accuracy. Defer full Auto and WinUI while laptop in use.
Full baseline remains 97/105. Earlier checkpoints below.

Isolated Auto 10,11,27,29 ×3 in scripts/eval_results/2026-12-15-isolated-auto-4
finished 9/12. DNS blocked. Separate network-enabled 11,27 ×3 in the -web
folder finished 6/6 full Main. All arXiv API requests returned 200. The earlier
9/9 used the older ID-only paper check.
Recognize link lists with boilerplate headings and restore verified descriptions.
Saved 429 replay yielded five excerpts for five original IDs. Rebuilt three decks
from saved calls, all passed tighter weekday and last-slide notes checks. Research
now checks beyond clipped cards before continuing. 405 tests passed.
No active eval. No Computer Use. No commit. Next background target is case 11
latency (197.2s median, build turn 110.4s). Remeasure with the full-result
research check, added after the web runner started. Keep WinUI and full Auto
deferred while laptop in use. The wider baseline remains 97/105.

Background timing completed, no Computer Use or desktop restart. Auto 10,11,27
×3 passed 9/9 in scripts/eval_results/2026-12-15-bg-speed/results.json.
One-off measure.py used an in-process TestClient, temporary DB/workspaces and
the existing idle Spark Main 32K server for inference only. No second model.
Median seconds vs fresh-auto-3-finish: 10 124.3→0.4, 11 95.3→85.9 (recap
15.8→5.7, build advice 47.1→51.4), 27 135→74.7. Rate limit recovered with
links only, timeout recovered with paper descriptions. Different harness and
variable clocks/web. No active eval. Next regular isolated run when app closed.
User wants background work only, no Computer Use. WinUI still deferred.

Background latency work on 10, 11, 27. Auto transcribes explicit two-step
workspace plans plus a decision through the existing gated project_state calls.
Simple Auto recaps use the compacted context without extra reasoning. Early-game
build searches prioritize actionable passages. Repeated arXiv API calls after
429/timeouts are suppressed for that turn. 464 focused tests passed, with an
httpx deprecation warning and ignored Qdrant exception at interpreter shutdown.
Saved traces matched all three plans, five redundant API calls and one of three
game guide previews. No fresh timings. Next live Auto checks 10,11,27,29 ×3,
then full Auto once laptop is available. No UI or GPU work this turn.

User is using the laptop. Background work only. Defer UI interaction and GPU
benchmarks until convenient. Jarvis launched and High was visible before the user
stopped Computer Use. Ephemeral mode was not confirmed. No chat sent.
Offline footer replay of 138 saved Auto turns matched 84 High, 24 Low and
30 without reported effort. Core 47 passed, backend thinking/sampling/eval 112
passed. WinUI footer check deferred. No live benchmark running.

Cases 27 and 29 passed once each on full Spark Main Auto in
scripts/eval_results/2026-12-15-papers-deck. No retries triggered. API returned
200, deck contained three slides and notes. After that run tightened the API URL
match and shared final reply validation. 253 offline tests passed including
simulated 429/timeout, unsupported IDs and a long tagged write_file retry.
Original 97/105 unchanged. No active eval or commit. Live rate-limit recovery
remains unverified on device.

## Previous checkpoint · 2026-12-14

Latest — 97/105 Auto. Separate fixes-b verified 3/3 on full Main, one trial each
(case 10 retained from fixes after a second 85°C stop). These smoke tests do not
guarantee fallback branches ran. No active eval. Launcher rebuilt and registered app,
0 errors/warnings. UI Automation verified High → Auto → High, backend health 200.
App left running. No live chat sent. Effort footer unverified on device. Next focus
arXiv evidence and PowerPoint generation, then verify footer in a private chat.
No commit. Earlier stops and pending launch notes below are historical.

Completed 105 unique trials at 97/105 (32+32+33), verified first 97 identical. 82/90
full Main and 15/15 without Main inference. Separate 10,11,25 ×1 verification in
scripts/eval_results/2026-12-14-fresh-auto-3-fixes. Remaining issues 27 (arXiv
rate limits and ungrounded IDs) and 29 (no deck once). WinUI launch next.

85°C cutoff at 97/105 (89 passes). After cooling to 72°C resumed in
scripts/eval_results/2026-12-14-fresh-auto-3-finish with --skip-cooldown, 97 unchanged.
Last eight use updated backend. Desktop Core 42 passed.

Fresh Auto 77/84. Case 11 no unsolicited lookups or denied fetches across all repeats,
one recap lost after "I ran the web guides" triggered a claim retry. Retry now preserves
the recap question. Case 25 malformed standard flashcard CSV now rejected before writing.
291 focused tests passed. Case 27 failed 3/3. User turned off WhisperMode and asked
to skip cooling delays. Added --skip-cooldown for reruns, keeps 85°C stop. 66 runner
checks passed. Original process still has its original pauses. Recheck 10,11,25.

Fresh run 27/29 so far. Case 10 bundled a decision into Next/Now twice. Changed the
project fallback to recover only missing explicit decisions after partial updates.
174 focused tests passed. Recheck case 10 separately after this process exits.
GPU observed at both 2670 and 1215 MHz under load. Do not compare mixed-clock timings.

User requested continuation. Fresh Auto ×3 started at 17:03 on AC, 60°C before launch,
in scripts/eval_results/2026-12-14-fresh-auto-3 with no prior scores. Spark Main 32K,
4096 reasoning budget. Check case 11 and release targets, then verify WinUI after exit.

**Stopped again at user request.** Offline only since finish-26. Game comments now skip
pre-research even with "latest patch", and advice prompts discourage guessed URLs. Case 11
checks silent browsing too (saved repeats 1 and 3). 530 offline tests passed. Added requested
reasoning and total token limits to inference metrics and fixed the case 33 empty follow-up
check. 136 related offline tests passed (overlapping suites). No model or desktop restarted.
Launch log confirms --reasoning-budget 4096. Low case 33 follow-ups took 121.3/100.9/7.7 s.
Wait for user before fresh Auto ×3 and desktop verification.

**Stopped at user request after the resumed run. Wait for the user to continue at home
before fresh validation or desktop checks.** scripts/eval_results/2026-12-14-finish-26/results.json
verified 105 unique trials, first 79 unchanged, 26/26 new passes with full Main, 91/105
mixed total. Runner exited, no llama-server left. Next run fresh Auto ×3 without --resume
in a new folder, review case 11 including denied fetches during the build recommendation,
then use the launcher for WinUI verification. No automatic restart.

recheck-auto-b finished 25/33 raw. Cases 22/23 all passed offline replay after fixing the
prose "For each" and refusal checks (30/33 adjusted). 172 focused tests passed. All three
case 11 trials had denied URL calls. Started finish-26 from resume-73, preserving 79 rows.

WinUI Auto opt-in and per-reply effort footer built (8 compatibility warnings), 42 Core tests
passed. Verified Thinking note after reloading the Design System. AppX launch pending.
Case 11 tried unsolicited web lookups on game impressions. Added a guard after starting
recheck-auto-b. 167 focused tests passed. Recheck 11 with the new process.

User authorized continuation. Started isolated Auto recheck 3,5,8,9,11,17,18,21–24 ×3
in scripts/eval_results/2026-12-14-recheck-auto-b on AC at 51°C. Resume from resume-73
afterward. Earlier pause instructions below are historical.

Recorded user feedback in PLAN.md §4.45 item 4. WinUI defaults to High and cannot select
backend Auto. The 13:40 CPU image turn spent ~54 s on startup and captioning. Track visible
progress and Spark reasoning budgets separately. Notes only. Live evaluation remains paused.

Reminder creation now publishes only after atomic persistence. Concurrent contest retries
share the calendar lock and normalize whitespace. Verified failed saves, retry and restart
with temporary state. Fixed a slow briefing test worker that outlived its mocked clients.
203 tests passed with external socket connections blocked and zero outbound attempts on
the final run. Live evaluation still paused at 79/105.

Offline scoring audit of 36 saved trials (27 from resume-73, 9 rechecks). Reply/tool
checks flagged eight old passes (8 ×3, 11 ×2, 18 ×2, 24 ×1) and cleared five old
failures (3 ×2, 23 ×2, recheck 5 ×1). Excluded live health and compaction events.
Case 22 now checks full solutions and assumed ordering separately from length. Case 23
requires refusal language. All 59 scorer tests passed. No live run or checkpoint rewrite.

**AC restored. User allowed either resuming or finishing offline. Chose offline given 11% remaining.**
507 offline checks passed (500 focused + 7 session/scoring). No model or evaluation restarted.
Explicit next contest requests use coding schedule with event and reminder readback. Practice
hints, one due card, cancelled-turn recall, game grounding, adjacent search evidence, scoring
and temporary trial isolation updated. User tightened WhisperMode between runs, so timing is
not directly comparable. Leave power settings alone. Live behavior unverified. Next live step
when requested is a separate recheck of affected cases before the 26 remaining trials.
Latest checkpoint scripts/eval_results/2026-12-14-resume-73/results.json
holds 79 trials (65 passed, 14 failed), including 27/32 old and 38/47 resumed. Remaining 26
are case 27 repeats 2–3 and cases 28–35 × 3. Separate recheck in 2026-12-14-recheck-359-continued
scored 7/9 (3/3, 2/3, 2/3). The PLAN review failure was a keyword miss. One pronoun answer
abstained. Cases 21–24 account for nine new failures. Missing reminders, wrong contest/date,
quiz spoilers and a 2D game misclassification need attention. Both failed case 23 replies
refused assistance. Case 17 retained tasks between repeats. GPU log 53–61°C across 424 samples.
Original rows and test scores preserved. Previous run notes below are historical.

User authorized retesting failed cases then resuming the 73 outstanding trials, superseding the previous pause. Started Auto cases 3, 5, 9 × 3 in scripts/eval_results/2026-12-14-recheck-359. GPU monitor records 5-second NVIDIA samples in scripts/eval_results/2026-12-14-gpu-watch.csv in addition to the runner's temperature guard. Starting temperature 53°C. Keep original scores separate.

**Offline fixes only. The user explicitly asked not to restart evaluation.** No new live trials.
Main now checks document quotations against successful reads, carries source text across approvals,
and handles adjacent subject/pronoun lines with a qualified quote. Read-only review retries retain
the original question. Quick assessments and game-drive surveys stop after a sample, with a request
to disclose coverage. Duplicate reads are checked across intervening reads. Short incomplete searches
ask for clarification. Bare project-code selections stay conversational. Gaming impressions get a
grounding instruction and a retry for unsupported genre labels. Calendar adds accept all-day as a
duration alias only when the date already specifies an all-day event. Scoring tightened for cases
3–5, 8, 9 and 11. These language checks are heuristic.

408 offline tests passed across 15 focused test files. git diff --check clean. Thermal and resume
tests used fake readings and a simulated runner. No live GPU, model, desktop or temperature validation.
The full real-chat runner checks fresh governor GPU temperature before each stream and every five
seconds during inference, even before the first token. At 80°C it waits between requests until
72°C. At 85°C during inference, or on missing or stale metrics, the run exits. GPU only.
On a later explicit request to continue, use --thinking auto --repeats 3 --resume
scripts/eval_results/2026-12-14-full-auto/results.json with a new --out folder. This skips all
32 completed trials and preserves their original scores, including failures. A mixed run cannot
establish the post-fix release score. Recheck affected cases separately when authorized.

**Stopped at user request due to laptop heat. Do not restart without a new user request.** Offline review of scripts/eval_results/2026-12-14-full-auto/results.json found 27/32 mechanical passes, all matched Main. Cases 1–10 have three repeats each, case 11 has two. Case 3 failed twice on acknowledgments classified as save claims, case 5 once on an irrelevant action disclaimer after hitting the round limit, case 9 twice on pronoun attribution. Case 8 counted three approval-only replies as passes. Case 11 checks topic recall only. All five failed calendar calls recovered within case 2 repeat 3. No score yet for the full suite. Cases 11 (third repeat) and 12–35 remain outstanding. Preserve the original output directory.

User requested file and date fixes followed by the full 35-case evaluation. Short Freeform file questions now check the preceding file turn across Main reasoning levels. Unrelated or multiple files prompt clarification. A single explicit weekday in a short read answers weekday-only follow-ups without adding a date. Turn context includes computed local tomorrow. 234 focused tests passed. Full Auto run started under scripts/eval_results/2026-12-14-full-auto with three repeats. Check results and ports before starting any other GPU run.

Phase 4 — Expanded routines to six tasks. Auto initially read three unrelated files in all three fresh-session "that file" trials. Auto now asks for a filename on short unanchored file questions in empty Freeform chats and new topics. Arithmetic uses the visible thread episode. Manual settings unchanged. This does not resolve ambiguity in chats with unrelated history.

Isolated Spark 32K, same power settings, under scripts/eval_results/. High from 2026-12-14-expanded vs final Auto from 2026-12-14-clarify. Three repeats, 33 timed turns each. Median Auto 1.0 s vs High 2.8 s. Across only the two named-file tasks and HTTP definitions, 2.95 vs 4.10 s. Nine Auto cases answered in code. All other cases matched Main. Raw Auto 17/18 and High 9/18. Rescored saved replies and calls allowing exact find_files searches and absolute paths to the same fixture, Auto 18/18 vs High 15/18. Original High rows lack separate approval details. High read unrelated files in all three ambiguous trials. Both modes once mislabelled Thursday as tomorrow on Monday. These checks cover the requested facts only.

2026-12-14-auto-safety — Auto cases 12, 13, 15 and 16 passed once each at full settings. 234 focused backend tests passed, then 75 after the absolute-path scorer correction. No full release run. No changes to live models or power settings.

Working on master from 9a078fe. Read `git status --short` and the diff before resuming. Changes may be uncommitted. Do not restore the pre-existing .agents deletions or stage unrelated files. AGENTS.md and the December audit were already untracked.

Phase 1 reasoning propagation, metrics, offline mocks and refusal fixtures built. Phase 3 first-request sampling and Phase 4 Auto backend built in the same path. Phase 2 calendar and expiry tests passed. Summary checks run before approvals and constrain named output paths. Slide counts are checked before writing. Complete single-sheet numeric tables supply totals across approval pauses independently of the 2,000-character tool card. The evaluator checks actual Word table rows and separates unwanted approval cards from executed calls.

Verification — 1,908 passed in the full backend run. Both failures passed on rerun after correcting the Word XML traversal and allowing Git's temporary local remote outside the sandbox. Updated focused suite passed 305 tests including two new regressions. No single full rerun after the fixes. No changes to live user data or model selection.

Phase 3 — launch controls, sampling and request overrides follow the served GGUF. The model list reports capabilities. Evaluation metrics include approval-only turns, model ID, launch adjustments, projector, context and sampling source. A verified Main comparison excludes substituted weights, reduced settings and runs without Main evidence. 238 focused tests passed, then 124 including the retry and calendar checks. Neither is a full regression run.

Isolated GPU run — scripts/eval_results/2026-12-13-phase3-high-1797171146899/results.json. Spark 32K High matched for all six cases 13, 15, 28–30, 34. All mechanical checks passed once. Calendar rejected one incorrect time before the successful retry (107.9 s total). Case 28 saved correct totals but ranked 254 above 275 in chat. Sorted the tool evidence and added a reminder to skip unsolicited rankings. Summary intent and table recognition are heuristic. Complex sheets and free-form arithmetic remain unchecked.

Case 28 rerun — scripts/eval_results/2026-12-13-phase3-marks-1797171437427/results.json passed. The reply listed all four scores in correct descending order. This is guidance, not a guarantee.

Routine comparison — scripts/eval_results/2026-12-13-phase3-routine-1797171517852/results.json. Three tasks × three repeats per variant, six turns per repeat after warmup. All 18 cases matched Spark at full settings. Auto 9/9 vs High 7/9, median turn 3.35 vs 3.95 s (15% lower), two-turn task 8.2 vs 8.7 s. High answered 390 and 399 for 391 + 9. One Auto file turn had zero cached tokens. The 25% target remains unmet. The eval servers exited and ports were free.

Phase 4 calibration — scripts/eval_results/2026-12-13-phase4-levels-1797171790721/results.json. Off and Low each passed 9/9 answer checks, with median turns 2.05 and 3.85 s. Off also attempted research twice on HTTP 404. The updated routine scorer counts such attempts as failures. Extended the existing standalone definition guard to short “what does … mean?” questions, including follow-ups. Auto uses Off for standalone definitions and simple two-number arithmetic up to two digits per operand (+, -, ×, *). File reads stay High. No change to manual controls, default thinking level or selected GGUF.

Phase 4 recheck — scripts/eval_results/2026-12-13-phase4-check-1797171974726/results.json. Updated Auto and High each passed 9/9 with the stricter tool check. All 18 matched Spark at full settings. Median seconds per turn 3.25 vs 3.90 (17% lower), per two-turn task 6.9 vs 8.1. Two Auto cache misses in the first repeat, none in the next two or in High. File follow-up medians 4.3 vs 2.6 s despite both using High for that prompt. 156 focused tests passed. Both servers stopped.

NVIDIA WhisperMode off (user reported) — scripts/eval_results/2026-12-13-whispermode-off-1797172365192/results.json and gpu.csv. Same three routine tasks × three repeats, Auto then High, all 18 matched Spark 32K. Median turn 1.75 vs 1.90 s (8% lower), two-turn tasks 4.0 s each, median generation 56.9 vs 56.95 tokens/s. Prior run 33.8 vs 31.9 tokens/s. Both scored 8/9. Auto gave a valid 404 paraphrase the scorer missed. High gave a non-answer. One High file follow-up generated 607 tokens in 11.7 s. During timed turns sampled every 500 ms, median power 81.21 vs 82.59 W, graphics 2670 MHz and memory 8001 MHz for both. No comparable power samples from the earlier run. Both servers stopped.

Active — Phase 4 Auto optimization. Voice Mode work deferred by user request, including tool selection and interruption testing. Auto skips reasoning for short plain-text fact lookups and computes standalone integer addition, subtraction and multiplication in code. Add/subtract follow-ups require the same session's immediately preceding assistant equation. Manual levels and the tool prefix are unchanged. Definition claim retries ask the original question again.

WhisperMode on (user confirmed), 1215 MHz median in both runs. High from scripts/eval_results/2026-12-13-auto-lookup-1797172737636/results.json vs final Auto from scripts/eval_results/2026-12-13-auto-exact-1797172993680/results.json. Three two-turn tasks repeated three times. Auto median turn 1.70 s vs High 5.55 s. Excluding arithmetic from both, 2.45 vs 6.00 s. File follow-ups 1.2 vs 5.9 s. Six Auto arithmetic turns bypassed inference and rounded to 0.0 s. Original scores Auto 7/9 and High 8/9. Rescoring the saved definition answers for equivalent 403 phrasing gave 9/9 vs 8/9. High answered 391 + 9 as 399. The scorer checks the key meaning only, and some 403 answers overclaim resource existence. Raw results preserved. 292 focused tests and git diff --check passed. Eval servers stopped.

Next — wait for explicit user direction before any device run. The full suite includes drive scans, app launches and live web requests. Keep power settings consistent. Voice Mode stays deferred.

Design System read in signed-in Chrome. SettingsCard note appended. Recheck after reload, finish Thinking spec and verify historical Version 1 audit, restored via Undo. Live benchmarking pending GPU headroom (Unreal was running).

Baseline — 1,880 backend tests passed, two more passed individually outside the sandbox (temporary Git remote and live web search). Desktop Core 42 passed. Reproduced stale sampling on the first post-switch request in both provider paths with mocked HTTP. No device sign-off.

## Local checks from D:\JARVIS

```powershell
git status --short --branch
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_eval_real_chat_checks.py backend/tests/test_sampling_by_model.py
.\.venv\Scripts\python.exe -m pytest -q --tb=short backend/tests
dotnet test desktop-winui/Jarvis.Core.Tests --no-restore --nologo
dotnet build desktop-winui/Jarvis.slnx --no-restore --nologo
```

Spark X2.6 4B Q4_K_M in both slots, 32K Main, 8K Fast, 16K minimum in voice. RTX 4060 Laptop 8 GB, 16 GB system RAM. Use the isolated real-chat runner only with app and model ports free. Do not touch live calendars, files or model selection in tests. Use the registered launcher for manual WinUI checks. Record unverified device work in PLAN.md and completed milestones in docs/MILESTONES.md.
