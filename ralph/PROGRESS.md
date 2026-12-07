# Ralph Progress: journey audit, Tab autocomplete, TUI redesign

Branch: `feat/journey-redesign` (created from `chore/cleanup` @ 86405a4). Never push or merge.

## Summary
_(written in Phase 6)_

## Checklist
- [x] P0.1 Create PROGRESS.md
- [x] P0.2 Baseline: test counts + import smoke
- [x] P1 Journey inventory (code first, docs second)
- [x] P2a.1 `tests/journey/term.py` ConPTY+pyte driver with a Playwright-like API
- [x] P2a.2 Driver self-test (type → echo → screen matches): 6 tests, 10/11 full runs green; the 1 red was a colour read racing a redraw, mitigated (wait_for_idle + last-match), re-verify
- [~] P2a.3 Visible tab driver written (tests/journey/visible.py: attach mode, foreground + active-tab guard), opt-in via SM_VISIBLE_OK=1; **blocked by `elevate: true` in your WT settings (UIPI), see Decisions**; continuing on Layer 1 unless you pick (a)
- [ ] P2b One journey test per inventory row; `journey`/`live`/`visible` markers in pytest.ini
- [ ] P3 Fix bugs one at a time (see Bugs found). Gate: all rows works/skip, no new baseline failures, visible pass
- [ ] P4 Opt-in Tab autocomplete (config, status, wizard, PS adapter, bash/ble/zsh, tests)
- [ ] P5.1 docs/TUI_REDESIGN.md (surface audit, option audit, design, mockups, migration)
- [ ] P5.2 Implement redesign surface by surface (real-terminal + visible check each)
- [ ] P5.3 Journey tests assert new output; `sm --help` fits 80x24
- [ ] P6 Final verification, walkthrough output, README, summary

## Baseline
- Import smoke (`shellmate.cli.main`, `shellmate.daemon.server`): OK
- pytest unit (tests/ minus e2e, e2e_package, windows_e2e, phase1_spike): **155 passed**, 5s
- pytest tests/e2e + tests/phase1_spike (pytest-timeout=60 installed): **52 passed, 47 failed, 14 skipped**, 15 min. Do not run these folders without `--timeout=60`; they hang otherwise.
  - Failures: ~all from B7 (stale helper import). Others: test_golden_commands (3), test_layer5_shell_integration (2), likely the same cause or B1. Re-baseline after B7 is fixed.
  - Skipped: 13 Linux-only, 1 tmux missing.

## Journey inventory
Built from code (iter 1). Status values: untested, suspect (code reading points to a bug, not yet proven), works, broken.

| # | step | trigger | expected visible result | code | status |
|---|---|---|---|---|---|
| J01 | Help | `sm`, `sm -h`, `sm --help` | command list | cli/parser.py, ui/scenes/help.py | works |
| J02 | Version | `sm -v` | `ShellMate vX` | cli/main.py, cli/version.py | works |
| J03 | Unknown command | `sm foo` | error panel + hint, exit 2 | cli/parser.py | works |
| J04 | Install hooks | `sm install` (`--dry-run`) | steps ✓, profile line written, adapter copied | cli/commands/install.py | works |
| J05 | First-run key entry | after `sm install` prompt / `sm config` interactive | masked key prompt, validated, saved to .env | install._prompt_credential_setup, config._interactive_config | untested |
| J06 | Set key non-interactive | `sm config set GROQ_API_KEY x` | saved, confirmation | config._config_set | works |
| J07 | Show config | `sm config --show` | masked keys, providers, settings | config._show_config | works |
| J08 | Enable | `sm enable` | live startup stages → ready, provider warnings | commands/enable.py, daemon/lifecycle.py, startup_ui.py, ui/scenes/enable.py | works |
| J09 | Status | `sm status` | daemon/agents/providers/credentials | commands/status.py, ui/scenes/status.py | works |
| J10 | Disable | `sm disable` | daemon stopped message | commands/disable.py | works |
| J11 | Uninstall | `sm uninstall` (`--dry-run`) | hook removed from profile | commands/uninstall.py | works |
| J12 | Adapter loads in shell | open pwsh with profile line | no errors; Enter/Tab handlers; predictor registered on PS≥7.2 | adapters/powershell_adapter.ps1 | works |
| J13 | Ghost-text suggestions | type `git pu` in pwsh | green inline ghost `git push` | powershell_predictor.ps1 → ipc/ps_client.py --complete | broken (B3) |
| J14 | Tab suggestion (fallback path) | Tab when predictor unavailable | 1st Tab ghost, 2nd Tab accept + consequence | powershell_adapter.ps1:310-386 | broken (B3) |
| J15 | Catastrophic block | type `rm -rf /` + Enter | red `[!] BLOCKING`; Enter suppressed; 2nd Enter runs | adapter Enter handler → rules/catastrophic_matcher.py | works |
| J16 | Post-run annotation | Enter on a risky command | annotation line after a 300ms debounce | adapter Start-ShellMateDebounce → /analyze-partial | works |
| J17 | Consequence preview | Tab-accept a risky suggestion | 3 lines: what happens / reversible + scope / safe alt | adapter Show-ShellMateConsequence, orchestration consequence_builder | works |
| J18 | Confirm gate | Enter on HIGH/CRITICAL after preview | "Press Enter again", 2nd Enter runs | adapter Enter handler | blocked (needs Tab-accept path, see J14/B3) |
| J19 | Bracket syntax | `cmd [?question]`, `[!directive]`, `[@env=prod]` | query answer / directive honoured; brackets stripped | server._handle_analyze_partial, agents/query.py | partial: brackets stripped = works; query ANSWER needs an API key, not yet verified |
| J20 | Daemon endpoints | IPC `/status`, `/instant-check`, `/analyze-partial`, `health`, `shutdown` | JSON responses | daemon/server.py | works |
| J21 | Offline/no-key behaviour | no API key | deterministic rules/catastrophic still work; clear warning | providers/router.py, lifecycle warnings | works |
| J22 | bash (ble.sh) adapter | Linux bash + ble.sh | same behaviour as pwsh | adapters/ble_adapter.sh | Linux-only, static tests only |
| J23 | Legacy bash/zsh adapters | sourcing bash_adapter.sh / zsh_adapter.zsh | deprecation message | adapters/bash_adapter.sh, zsh_adapter.zsh | broken (B4) |

Docs vs code:
- `init` wizard (cli/commands/init.py, 412 lines) and `migrate` (cli/commands/migrate.py) have code but **no user entry point**. The parser dropped them per docs/ux-redesign.md T1, yet `enable` and the adapters still tell users to run them.
- There are two overlapping setup paths: `sm install` (reachable; copies the adapter) and `init` (unreachable; sources the adapter from the package). The redesign should pick one.

## Bugs found
- **B1 FIXED (iter 12):** `sm install` for PowerShell now sources the adapter IN PLACE from the installed package (guarded by Test-Path) instead of copying one file to ~/.shellmate; old-style profile lines from earlier installs are migrated (not duplicated), user's own profile content is kept; `--dry-run` text updated. 5 install journey tests incl. a real fresh-shell end-to-end that blocks `rm -rf /` (rm stubbed); mutation-checked (old install.py fails 4/5). Was: `sm install` copies only `powershell_adapter.ps1` to `~/.shellmate/adapters/`. The adapter resolves `ipc\ps_client.py`, `rules\catastrophic_matcher.py` and `powershell_predictor.ps1` relative to its own folder, and none of them are there. Expected result: after `sm install`, catastrophic blocks, suggestions and annotations all silently no-op. Prove it with a real terminal test.
- **B2 + B4 FIXED (iter 13):** all 8 stale hints now say `sm install` (enable.py x2, init.py x3, migrate.py, bash_adapter.sh, zsh_adapter.zsh); the Unix ble.sh hint says to install ble.sh first because `sm install` does not. Guard test green (it failed on exactly these 8 lines before). Was: `sm enable` prints "Run: sm init ..." (enable.py:15-21), but `init` is not a valid subcommand, so the user hits "Unknown command".
- **B3 (PROVEN; test_j13 fails):** `ps_client.py --complete` returns the right answer but takes ~700 ms (a fresh Python per call); PSReadLine only waits tens of ms, so `git pu` shows no ghost text. Fix idea: answer from a persistent source (native PowerShell table for the static git/docker/npm/kubectl completions, plus a cached daemon lookup), never spawn Python in the predictor.
- **B3 root cause UPDATE (proven with `$Error`):** the predictor threw `ArgumentNullException (suggestionEntries)` on EVERY keystroke: `SuggestionPackage::new(@())` receives null (also fails with an empty typed List; there is no parameterless ctor). FIXED in powershell_predictor.ps1: every "no suggestion" path now returns `$null`, and non-empty results use a typed List. Ghost text still does not appear (J13/J14 red): the Python spawn is ~700 ms, far over PSReadLine's budget. Remaining fix: no Python in the predictor.
- **B13 ROOT CAUSE FOUND + FIXED (same as B3).** Bisect (3 Enters each): predictor DISABLED -> 0 handler errors; predictor ENABLED -> errors and no command ever submitted. A minimal case (dot-sourced function called from an Enter handler) works fine on PS 7.7, so it is the adapter's *script-class predictor*: PSReadLine calls it on background threads on every keystroke and it corrupts the runspace the Enter handler uses (`An exception occurred in custom key handler ... 'Invoke-ShellMateInstantCheck' is not recognized`, `Global scope cannot be removed`). FIX: predictor no longer loaded (env SM_UNSAFE_SCRIPT_PREDICTOR=1 re-enables it for debugging). Tab path (J14) now works; test_b13 passes; J12 safe-command check strengthened (computed output, because the old check matched the echoed text). J13 (ghost text while typing) = strict xfail until a compiled Add-Type C# predictor reading an in-memory cache is built (Phase 5).
- **B8 FIXED (iter 15):** adapter now reduces annotation/consequence text to printable ASCII (ConvertTo-ShellMateDisplayText) before writing; the OEM-codepage console printed the emoji as `??`. test_b8 failed first (`BLOCKING - ??  DANGER`), now reads `BLOCKING - DANGER: Deletes entire filesystem`. The rule YAML still contains the emoji (fine for UTF-8 ble.sh terminals); the redesign should drop it from the source text. Was: the block message renders `[!] BLOCKING - ??  DANGER: ...` on Windows. The emoji in rules/catastrophic.yaml (`⚠️`) comes out as `??` through the adapter. Use ASCII-safe text in the redesign.
- **B9 (new):** `sm install` run non-interactively still prompts for API keys and ends in `Aborted` (SM_NONINTERACTIVE is ignored by install._prompt_credential_setup). the predictor starts `python ps_client.py --complete` on every keystroke from 3 characters on. Python startup takes about 100-300 ms, and PSReadLine drops predictor results that arrive after about 20 ms. Expected result: ghost text never appears. Prove it with a real terminal test.
- (B4, fixed above)  `bash_adapter.sh` and `zsh_adapter.zsh` tell users to run `sm migrate-to-autocomplete`, which doesn't exist.
- **B5 (suspect, perf):** the Enter handler starts Python for the instant check on every command, adding about 200 ms of lag to each Enter.
- **B6 (suspect):** the install target for the PowerShell profile is hard-coded to `~/Documents/...`. That's wrong when Documents is redirected to OneDrive; it should use pwsh's `$PROFILE`.

- **B7 (confirmed):** `tests/e2e/helpers/daemon_utils.py:182` (and `tests/e2e_package/helpers/package_utils.py:93`) import the deleted `shellmate.cli.commands.analyze` (removed in cleanup commit 6b16d54). That causes most of the 47 e2e failures. Fix: have the helper call `shellmate.ipc.client` / `ps_client` directly.

- **B10 FIXED (iter 14):** root cause: `_adjust_risk_for_environment` subtracts 1 in a development env, which turned the no-key fallback's *unknown* MEDIUM into LOW. Now, when the verdict is the fallback, context may raise the risk but never lower it (format_node). **B14 found + FIXED:** the daemon cached the 'AI unavailable' placeholder (second ask returned cached=True), so adding a key later would keep serving it; server no longer caches provider=='fallback' results. Both tests failed first, pass now. Still open from this area: the placeholder TEXT shown per command (B11) and `reversible: true` for an unanalysed command (adapters read it as 'safe to undo'). Was: with no API key, `docker system prune -af` returns severity LOW + reversible=true + "AI analysis unavailable". A destructive command is shown as low-risk. Fallback must say "not analysed", never LOW.
- **B11 (confirmed, UX):** with no key EVERY command (even `ls -la`, even half-typed `git pu`) gets a `[!] [DEV] AI analysis unavailable (GROQ_API_KEY): No risk...` warning. Noise; the new-user default state looks broken. Redesign: say it once (in `sm status` / at enable), stay quiet per command.
- **B12 (confirmed, UX):** `rm -rf ./build` shows `[BROKEN]` and scope "broken workflow detected": reads like a ShellMate bug, not advice. Reword.

## Decisions needing the user
- `cli/commands/init.py` (412 lines) and `migrate.py` (147 lines) are dead code: no subcommand reaches them (parser dropped `init`/`migrate`), only unit tests import them. I only fixed their wording. Recommend deleting both in the redesign (Phase 5) together with tests/test_init_wizard.py and tests/test_migrate.py, with `sm install` as the single setup path. Say if you object.
- Known gap: on Windows `sm enable` never checks that the PowerShell profile hook is installed (it only checks the adapter file exists in the package), so a user who skipped `sm install` gets "Ready" and no suggestions/blocks. Planned for the redesign (enable/status should say "shell hook: not installed, run sm install").
- **P2a.3 visible Windows Terminal tab: NOT FEASIBLE as configured (root cause found).** Your Windows Terminal settings.json has `"elevate": true` in `profiles.defaults`, so EVERY new tab/window opens as Administrator. (1) each `wt` launch from this non-elevated session raised a UAC prompt (4 pending `consent.exe`: PIDs 17892, 22916, 27328, 30908; **please Deny/dismiss them**); (2) the tab you opened is `Administrator: ShellMate-E2E`, and Windows (UIPI) silently drops keystrokes from a non-elevated process into an elevated window: proven by test_visible_smoke (marker file never created; before I added the marker the test passed vacuously on screenshot size alone, caught by looking at the PNG). Nothing was typed into any other window (I verified focus + active-tab title before sending). I did not touch your settings. Options: (a) add a profile with `"elevate": false` and give me its name/guid, then `wt -w 0 new-tab --profile <name> --title ShellMate-E2E`; (b) accept Layer 1 as the real-terminal proof (recommended: it already presses real keys in a real pwsh and screenshots the rendered screen); (c) computer-use skill (untested, same UIPI limit likely applies). Default: (b).
- `.gitignore` ends with `/tests/` (original). Tracked test files exist only because they were force-added. I committed `tests/journey/*.py` the same way (`git add -f`, sources only, never `artifacts/`). I accidentally broke the `/tests/` line once (fixed, restored byte-for-byte from 86405a4). Confirm you want the journey tests tracked.
- The ralph stop hook needs `jq` (now installed via winget). Restart Claude Code and re-run /ralph-loop so the hook can re-feed the prompt.

## Log
- iter 15: B8 fixed (powershell_adapter.ps1). adapter+install journeys 11 passed, 1 xfail (J13).
- iter 14: B10 + B14 fixed (analysis_graph.format_node, daemon/server.py). journey 8/8 (analysis + lifecycle), unit 155.
- iter 13: B2/B4 fixed. unit 155 + init/migrate tests green.
- iter 12: B1 fixed (see Bugs). Unit suite 155 still green. Next: B2/B4 stale hints, B10, B8, B9, B11/B12, then Phase 4 (Tab toggle).
- iter 11: ROOT-CAUSED B13/B3 by bisecting (see Bugs). Hidden terminal: J12 + J11 + J14 + B13 = 8 passed, J13 xfail. CAUTION found about my own harness: pyte does not implement CSI s/u (save/restore cursor) which the adapter uses to draw annotations, so hidden-terminal screens show duplicated lines and `>` continuation prompts; judge Enter behaviour by output/marker files, not by the picture. VISIBLE tab: the user's long-lived ShellMate-E2E shell was left with a wedged Enter handler by my earlier runs (adapter + predictor loaded in that process; Enter never submits). **ACTION NEEDED: close the ShellMate-E2E tab and open a fresh one** (`wt -w 0 new-tab --title ShellMate-E2E pwsh`), then re-run `SM_VISIBLE_OK=1 pytest -m visible`. The visible fixture now starts a fresh nested pwsh per test and exits it, so the tab stays clean.
- iter 10: user restarted Claude elevated (High integrity), so Layer 2 works: test_visible_smoke passes with proof-of-delivery (marker file) and the PNG shows the typed command. test_visible_journey.py (rm stubbed: the user's tab is ELEVATED, so nothing destructive is ever typed) -> positive control FAILED = B13 found. A bounded-time rule now applies to diagnostics: a hung diagnostic (waiting for output after a failed Enter) was killed with TaskStop; no leaked processes. NOTE screenshots are of the screen composite (translucent window): they can show other windows behind the tab; artifacts/ is gitignored, keep them local.
- iter 9: user opened `wt -w 0 new-tab --title ShellMate-E2E pwsh`; it came up as `Administrator: ShellMate-E2E` (WT profiles.defaults.elevate=true). Added VisibleTerminal.attach() + guards. Smoke test now proves delivery via a marker file and FAILS (UIPI drops the keys). Leave the tab open or close it, either is fine; I won't type into it.
- iter 8: tried the visible layer (see Decisions: blocked by UAC prompts). Disabled by default. pywinauto 0.6.9 + pillow installed (pip).
- iter 7: test_j16_analysis.py (real daemon, no key, same socket calls as the adapter): J16 instant annotation, J17 consequence_preview shape, J19 brackets stripped = green; B10 red. Found B10-B12. Phase 2b status: J01-J12, J15-J17, J20-J21 covered; J14/J18/J13 red or blocked by B3; J05 (interactive key entry), J19 query answer, J22/J23 (bash adapters, static only) still to do; visible-tab layer (P2a.3) not started.
- iter 6: test_j11_uninstall_and_tab.py. J11 uninstall (+ --dry-run) = works. J14 = BROKEN: on PS 7 the predictor registers (so the Tab fallback is never installed), but the predictor is too slow (B3) so there is no ghost text AND Tab does nothing useful. Same root cause as B3; the fix must give PS7 users a working suggestion path. Added Terminal.run(cmd) (waits for a sentinel, not for quiet time; the quiet-time wait I used first returned before slow commands printed anything). Observation: uninstall removes the profile line but leaves ~/.shellmate/adapters/*.ps1 behind.
- iter 5: tests/journey/test_j08_daemon_lifecycle.py (3 tests, real daemon in a real pwsh): enable -> Ready, status (5 agents, keys not_configured), raw IPC health + /instant-check hit/miss, disable, status Stopped, enable twice, disable when idle: all green; mutation-checked. conftest.daemon_guard: skips if port 9823 is already held (never touches a real daemon), always runs `sm disable`, kills leftovers matched by the fake USERPROFILE, fails if anything leaks. Found + killed one orphan daemon that MY earlier test had leaked (the removed `sm enable` hint test); `sm enable` always leaves a detached daemon, so every daemon test needs the guard.
  Redesign notes from the real screens: `sm status` = 5 stacked boxes (>40 rows, won't fit 24); `sm enable` shows a big ASCII logo box plus 3 sections; `sm disable` prints 3 lines saying the same thing.
- iter 4: test_j04_install.py (real pwsh: install writes a PowerShell profile line = works; B1 proven), test_j12_adapter_keys.py (adapter loads clean, catastrophic block works + red, safe commands pass; B3 proven). SAFETY: the fixture stubs `rm` because `rm -rf /` in pwsh deletes the drive root; checked D:\ intact after one unguarded run. Fixed my .gitignore/artifacts commit mistake. Next: J08-J11 (enable/status/disable/uninstall with a real daemon), J14 Tab path, J16-J19.
- iter 3b: B2 + B4 now PROVEN by a failing test (`test_no_message_points_at_a_command_that_does_not_exist`: 8 stale hints in enable.py, init.py, migrate.py, bash_adapter.sh, zsh_adapter.zsh). The first version passed vacuously because a regex `\b` had become a literal backspace char. LESSON: when generating files from bash heredocs, double backslashes get halved. Use the Write/Edit tools for regexes, and for every new "guard" test confirm once that it can fail (mutation check) before trusting a green.
- iter 3: tests/journey/conftest.py (isolated fake home + `sm` runner) and test_j01_cli_basics.py (8 tests): J01,J02,J03,J06,J07 = works. Redesign notes: `sm config --show` prints a banner box before the key list (noise); help currently fits 24 lines already (verify at 80 cols in real terminal).
- iter 2: built tests/journey/term.py (Terminal.launch/type/press/wait_for_text/wait_for_idle/expect_text/style_of/screenshot/close with taskkill /T) + test_term_selftest.py; registered journey/live/visible markers; artifacts/ gitignored. Gotcha: pywinpty needs argv as a list (quoted exe string fails).
- iter 1: baselines recorded; inventory J01-J23 and bugs B1-B7 written. Next: P2a.1 build tests/journey/term.py (reuse tests/windows_e2e/helpers/conpty_harness.py).
- 2026-12-07 iter 1: created branch and PROGRESS.md; import smoke OK; started baseline run.
