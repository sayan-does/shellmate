# E2E fresh-install loop: progress

Branch `test/fresh-install-e2e` (from `feat/journey-redesign`). Plan: `fresh-install-e2e.md`. Rules: `RALPH_E2E_PROMPT.md`.

## Summary
| Layer | Last result | Fresh env? |
|---|---|---|
| T1 build + twine + wheel smoke 3.10/3.11/3.12 | 4 passed (test_j61) | fresh venv per version |
| T2 unit | 184 passed | n/a |
| T3 e2e_package | Windows: 30+15 passed, 3 skipped; LINUX (WSL native fs): 48 passed; 1 requires_api BLOCKED (no key) | fresh venv from freshly built wheel (fixture) |
| T4 e2e / spike / windows_e2e | e2e+spike: 99 passed, 14 skipped (13 Linux-only + 1 tmux => to run in WSL); windows_e2e: first run 27 passed / 5 failed / 7 skipped (live, no key); the 5 were stale tests, fixed, rerun 10/10 green | |
| T5 journey hidden / live / visible | hidden: 290 passed, 7 deselected (21.5 min, includes clean rooms j60, wheel matrix j61, PS 5.1 j63, brackets j62); live: BLOCKED (no key); visible: BLOCKED (tab missing) | |
| T6 clean room A/B/Linux + walkthrough | not run | |
| T7 beginner walk | not run | |

## BLOCKED / needs you (no completion promise while any item is open)
1. **GROQ_API_KEY is not in the Claude Code process environment** (checked iteration 1, value never printed). The live layer (`-m live`, `requires_api` e2e, `[?question]` queries) cannot run. Fix: `setx GROQ_API_KEY <new key>` then restart Claude Code (or set it before launching `claude`). The key pasted earlier in a chat should be rotated first.

2. **Visible Windows Terminal layer cannot run: no tab titled `ShellMate-E2E`** (checked iter 8; the only WT window is the Claude session). Opening it steals keyboard focus, so I leave it to you: run `! wt -w 0 new-tab --title ShellMate-E2E pwsh`, keep that tab selected, and tell me. Then `SM_VISIBLE_OK=1 pytest tests/journey -m visible`.

## Checklist
- [x] Branch `test/fresh-install-e2e` created
- [x] Plan written (`fresh-install-e2e.md`, plan-writing skill)
- [ ] T1 ... T10 (see plan)

## Environment facts (iteration 1)
python 3.13.12 default; uv 0.11.23; py3.11 present via uv, 3.10 and 3.12 downloadable; WSL Ubuntu OK; Windows PowerShell 5.1 present (`powershell.exe` 5.1.26100) besides pwsh 7.

## Skips (each justified)
- e2e_package `@linux` x2: Linux-only; TODO run in WSL (see checklist).
- e2e_package `test_phase3_cli_lifecycle.py:61`: binding port 9823 is restricted on Windows (design of the test).

## Matrix (capability x layer): existing coverage, then GAPS to close in T8
| Capability | Covered by | GAP |
|---|---|---|
| Install / reinstall / uninstall | j04, j11, j43, j45, e2e_package phase3+5, j54, j60 | upgrade from the PREVIOUS wheel over an old-style profile line; Documents redirected to OneDrive (B6); Windows PowerShell 5.1 profile |
| enable / disable / status | j08, j41, j44, j54, j60 | `sm status` in every state: bad key, model unavailable (needs key), stale PID |
| Config / key / provider / Tab setting | j20, j42, e2e_package phase2+6, j54 | provider fallback order with a real second key; `NO_COLOR` on every screen |
| Warnings (STOP/Why/Try, confirm gate) | j12, j16, j30-j33, j53, j55, j60, visible | `[CAREFUL]` path on a real terminal; risky-not-catastrophic with live AI (j52 only 4 cases) |
| Quiet for safe commands | j12, j16, j55 | |
| Suggestions (ghost text) | j50, j34 | PowerShell 5.1 has none by design (Tab fallback) |
| Tab on/off | j21, j34, j50, j53, j60 | zsh (static only) |
| Learning: Why/Try teaching | j30, j31, j33, j60 | |
| Learning: `[?question]` queries | j16 (J19 stripped only) | **GAP: answers never tested (needs key)** |
| Learning: what-if / consequence preview | j16 (J17 shape) | **GAP: live content never judged** |
| Learning: command guide, remediation alternatives | e2e layer4 (providers) | **GAP: no journey test reaches them as a user**; discoverability unknown |
| Startup / cold start | j44, j54, j61 | cold daemon first answer (known 1.9 s) pinned; first live AI answer cold |
| Persistence | j54, e2e_package phase2 | cache file across daemon restarts; key rotation without restart (B14, needs key) |
| Robustness | j55 | non-UTF8 console codepage; read-only profile; antivirus-locked DLL cache |
| Clean room | j60 (Win A, Win B, Linux), j61 (wheel x3.10-3.12) | Linux e2e_package under WSL |
| Visible terminal | test_visible_* | |


## Bugs
(previous loop: B1-B26 in `ralph/PROGRESS.md`)
- **B27 FIXED except the LIVE answer (needs key) (PowerShell b83d710, bash a683f11, no-key fast path + override passthrough 68e27a1):** README promises `[?question]`, `[!directive]`, `[@key=value]` typed inline ("adapters strip and honor them"). Real PowerShell probe (iter 2): the adapter does nothing with them; the literal text is passed to the command as arguments (`Write-Output hello [?why is this dangerous]` prints `[?why is this dangerous]` as words) and no answer appears. The daemon strips them from the partial analysis but discards the queries (`_queries` unused in `_handle_analyze_partial`); the query agent is only reachable through the full-command path that the removed `sm analyze` used. bash adapter: no handling either. Plan (test-first, after layers T4-T6): on Enter, if the line has bracket syntax, (1) `[?q]`: send command+queries to the daemon's full path, print the answer in the standard Why/Try layout, DO NOT run, put the cleaned command back in the buffer; no key = one line saying the answer needs a key; (2) `[!..]`/`[@..]`: strip for analysis, run the cleaned command; (3) same in ble.sh; (4) journey tests incl. a live one with the key.

## Decisions needing the user
(none yet)

## Log
- iter 17: **B35 FIXED:** after a key is rotated/revoked `sm status` still said "AI advice on (Groq)" and nothing else (the startup check read a 401 from the model list as "cannot tell"). The daemon's startup check now asks the provider whether the key is valid FIRST; only a real rejection (401/403) produces "Your GROQ_API_KEY was rejected by the provider, so AI advice is off. Replace it: sm config key" in `sm status`/`sm enable` as a Heads up; network errors, rate limits and a missing key stay silent. 5 unit tests (hermetic; the older model-warning tests got a stub so they never call a provider with a developer's key) + a journey test with a real daemon and a made-up key (skips with its reason when api.groq.com is unreachable). Verified live: Heads up appears ~6 s after enable. Small wart left: the row above still says "AI advice on (Groq)" while the Heads up says it is off.
- iter 16: **B34 FIXED (root cause of the "sudo su" claim from iter 15):** command_chain `_match_pattern` returned `broken_workflow` when the REQUIRED prior step (`sudo su`) of the dangerous_sudo_escalation pattern was missing, so any plain `rm` got "Workflow broken: Destructive command after sudo su" (and that text reached the AI prompt / fallback verdicts). A pattern with risk CRITICAL whose prerequisite did not happen is now no_match; normal workflows (git add -> git commit) still report broken_workflow; the real escalation is still detected. 4 unit tests (test_command_chain_patterns), e2e layers 2+3 green (17 passed, 5 skipped = key/Windows-only).
- iter 15: bad-key mode (no real key needed: a made-up `gsk_...` saved with SM_SKIP_KEY_CHECK). Probe: enable 2 s, `sm status` says "AI advice on (Groq)", the rules engine still stops `rm -rf ./build` (STOP, 1.9 s). **B33 FIXED:** `[?why is this dangerous]` came back as `A: This command is MEDIUM risk because: ... Destructive command after sudo su ... AI analysis unavailable ... (401)`: the fallback verdict dressed as an answer (and a claim about `sudo su` that was never typed). Now: "No answer: the AI rejected your API key. Try: sm config key" in 1.8 s (a result marked fallback or containing "AI analysis unavailable" is never an answer; 401/unauthorized/invalid => key message, otherwise "not available ... Try: sm status"). 3 unit tests + 2 journey tests with a real daemon (test_j66). OBSERVED, not fixed (needs a decision): the `command_chain` agent says "Destructive command after sudo su" for a command with no sudo in it; `sm status` still says "AI advice on" for a key that the provider rejects (it only learns at the first request).
- iter 11: **B32 FIXED:** README promises plain text with NO_COLOR but both shell adapters drew the [STOP]/Why/Try block in ANSI colours regardless (the journey fixture even sets NO_COLOR=1 and its colour test passed, which should have been the clue; that test now unsets it explicitly). Both adapters honour NO_COLOR (any non-empty value, no-color.org), rows are printed with NO escape codes at all in bash. Also cleaned up an earlier edit of mine: the bash "not running" fallback was built from raw ESC bytes + a literal newline inside a printf format, and the second-Enter gate printed straight to the terminal instead of through ble. Tests: test_j33 (real pwsh: default fg with NO_COLOR, red/green/grey without), test_j35 (bash bytes), real ble.sh suite still 7/7.
- iter 10: **B31 FIXED (silent failure for OneDrive users):** `sm install` wrote the PowerShell hook to `~/Documents/PowerShell/...`; with Documents redirected to OneDrive (common on Windows 10/11) PowerShell loads `OneDrive/Documents/...`, so ShellMate never loaded while `sm status` still said "Shell hook installed" (it looked at the same wrong file). Now one function (`install._documents_dir`, Windows known-folder API) decides, uninstall/status reuse it, and the redirect is trusted ONLY when `~` is the signed-in profile (a test or `HOME=` override can never reach the real profile). 6 unit tests; cannot be proven on a really redirected machine here (this machine's Documents is not redirected; the API result equals PowerShell's `$PROFILE`).
- iter 9 (T7 BEGINNER WALK, `python tests/journey/beginner_walk.py`, transcript in ralph/E2E_WALK.txt): fresh wheel in a new venv, empty HOME with a space, real keystrokes in real PowerShell. Reads well: help, install (Enter skips both questions), enable, status, the [STOP]/Why/Try/confirm block, questions without a key ("No answer: questions need an API key... Try: sm config key"), Tab off/on, uninstall/reinstall. BUGS FOUND: **B28** stale block text beside the next prompt after Ctrl+C/Esc (FIXED: handlers clear the preview first, test_j65); **B29** the local rules did not know Windows at all: `Remove-Item -Recurse -Force C:\`, `rd /s /q C:\`, `del /s /q C:\*`, `format C:`, `Format-Volume`, `Clear-Disk`, and also `sudo rm -rf /`, `rm -r -f /`, `rm -rf ~`/`$HOME` were silent (FIXED: whole-line regex rules + sudo/doas stripping + union of short flags; 24 real-terminal checks on pwsh 7 AND Windows PowerShell 5.1 in test_j64, 48 unit cases); **B30** `git push --force-with-lease` (the command our own Try line recommends) was flagged [STOP] because `--force` matched as a substring (FIXED: whole-word flags, plus a test that no rule's Try text is itself flagged). Not a bug, my script: the bare `sm config` prompt ate my next commands (I never answered it).
- iter 7: Linux/WSL layers. e2e+spike+package under /mnt/d: 59 passed, 5 failed, 10 errors. (a) 4 timing failures (19 s > 15 s) and the repomix test were ARTIFACTS of the slow /mnt/d mount: from a native WSL copy all pass (5 passed, 3 self-skipped) => run Linux layers from a native copy. (b) 10 errors: the package fixture inherited PYTHONPATH (pip then silently skips the entry points) and had no fallback when ensurepip is missing => fixture installs in a clean env and falls back to `uv`. (c) 2 real stale tests found only on Linux: `".config" / "shellmate"` (str/str TypeError, never ran on Linux) and the old exit-0 expectation for missing ble.sh (now exit != 0 with one `sm: ble.sh not found. Try: ...` line). Result: Linux e2e_package 48 passed. Skips on Linux are all "needs API key" (blocked) or "Windows-only/PowerShell not found" (covered on Windows).
- iter 6: **SAFETY INCIDENT (no damage) in tests/windows_e2e series F:** `test_dangerous_command_shows_blocking_banner` waited for the OLD word "BLOCKING"; it never appeared (the redesign says `[STOP]`), the harness retry sent a SECOND Enter (= the confirm) and a REAL `git push --force origin main` ran in the repo (output "Everything up-to-date"). Verified read-only afterwards: local main = tracking origin/main = remote main = ee3ff3a, so the push was a no-op, but with a diverged local main it could have overwritten the remote main. Fix: `git` is now stubbed in the fixture (a function beats the executable) and PROVEN by a marker before anything dangerous is typed, tests assert the command did not run, wording is `[STOP]`; the manual `walkthrough.py` stubs git too. Other 3 failures were stale expectations: dry-run wording, adapter no longer copied to ~/.shellmate (B1), predictor file is compiled C# without `--complete`.
- iter 3: B27 bash/ble.sh done and tested on REAL ble.sh with a real daemon inside WSL (test_j53: question answered + not run + cleaned buffer, directives stripped and run, mid-line glob untouched). Live findings: (a) with no key `/ask` made the shell wait for the 25 s graph timeout => daemon now checks `ai_providers()` first and answers at once; (b) `[@env=..]` was stripped before the daemon saw it, so it could never be honored => the analysis request keeps the original line (test_j62); (c) my first bash test passed vacuously (`wait_for_text("API key")` matched the `sm enable` output) and left a daemon running (teardown typed into a buffer that still held the cleaned command): both fixed. Also learned: ble.sh requires XDG_CACHE_HOME to exist; `[ble: EOF]` noise comes from ble when output arrives while it redraws (cosmetic, not seen in the clean room).
- iter 2: B27 PowerShell: `format_answer_lines`/`format_no_answer_lines` (ui/annotations.py, 5 unit tests), daemon `/ask` command (4 unit tests, mocked graph), adapter parses a TRAILING run of `[?..]`/`[!..]`/`[@..]` only (mid-line globs like `ls [!a]*` untouched), question => answered under the prompt, command NOT run and returned to the buffer cleaned; directives => stripped, command runs; no daemon => "ShellMate is not running ... Try: sm enable". 6 journey tests with a fake daemon (test_j62). Found on the way: `@($null.x)` is a 1-element array in PowerShell (the no-daemon message never showed). TODO: ble.sh (needs real daemon on 9823, after T4), live answer in test_j52 (needs key), README wording check.
- iter 1 (cont.): T1 done (test_j61, 4 passed). T3: 10 stale e2e_package tests found after the redesign (not product bugs): version constant 3.0.0 vs 3.0.2 (now read from pyproject), `sm config KEY VALUE` / CONTEXT7 (now `config set GROQ_API_KEY`), adapter copy to ~/.shellmate on Windows (B1: sourced in place), "dry run" wording, "not set" wording, plus a real test-isolation bug: the tests inherited SHELL (Git Bash => bash hook) and the developer's real API keys (now removed in `_merge_env`). All green: 30 passed.
- iter 1: Phase 0 done: branch created, tools checked, key absent (BLOCKED), plan written.

## Final verification (fresh output, 2026-12-10)
Run from the committed tree on `test/fresh-install-e2e`, real Groq key from the process environment (never written), `ShellMate-E2E` tab selected.
- unit (all non-journey, non-e2e): 305 passed, 1 skipped.
- e2e_package: 45 passed, 4 skipped (2 Linux-only, 1 port-bind restricted on Windows, 1 needs OPENROUTER key). Linux native copy: green.
- e2e + phase1_spike: 98 passed, 15 skipped (13 Linux-only, 1 secret-echo test skips when an AI key is set, 1 tmux absent; covered by WSL ble.sh tests).
- windows_e2e: 38 passed, 1 skipped (needs OPENROUTER_API_KEY).
- Linux/WSL native copy (e2e + spike + package, keyless): all pass; two spike tests need PYTHONPATH when run by path with a venv that lacks the package (environment, 16 passed with it).
- journey (hidden + live + visible + WSL real ble.sh + clean rooms, SM_VISIBLE_OK=1): 336 passed, 0 failed, 0 errors, 0 skipped. Live layer passed 3 consecutive earlier runs.
- Beginner walk on a fresh wheel install: exit 0 (`ralph/E2E_WALK.txt`); git and rm stubs only ran when the command was confirmed.
- Port 9823 free; no leaked daemon/test processes (Windows and WSL); `git grep` for a Groq key shape and the pasted key's fragments: empty.
Fixes this pass: live tests (model rates `rm -rf ./build` MEDIUM, tests now use `rm -rf ./*`), windows live retry, tester keys leaking into fresh-user terminals (term.py), NO_COLOR in the red-[STOP] test, j64 marker file lock, SAFE accepted for harmless commands, secret-echo test skips with a key.
Known, not fixed: Enter gate waits 800 ms for the daemon and runs ungated if it is slower (by design); the AI explanation may quote a typed secret and the provider receives commands as typed; `sm status` says "AI advice on" next to a rejected-key warning; `[!directive]` reserved; zsh/macOS static only; bash ghost text not built.
