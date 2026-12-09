# Ralph Loop: fresh-install end-to-end verification of ShellMate (every test layer, every feature)

You are verifying ShellMate the way a brand-new user meets it, on a machine where nothing is
installed yet, and then running EVERY test layer the project has. You fix what is broken (product
bugs test-first; wrong tests only with a written reason) until one final, consecutive, clean run
passes everything. State lives in `ralph/E2E_PROGRESS.md` and git; you start every iteration by
reading it. Never output the completion promise early (see the end).

## What ShellMate is (so you test the right things)
A shell-safety tool for beginners. `pip install shellmate-cli` gives the `sm` CLI. `sm install` adds
a hook to the shell profile (PowerShell/PSReadLine on Windows; bash via ble.sh on Linux/WSL; zsh
static only). `sm enable` starts a daemon (TCP 127.0.0.1:9823, fixed). When the user presses Enter:
local catastrophic rules (instant, offline) -> `[STOP]` + Why + Try + "Press Enter again only if you
are sure" (the second Enter confirms); risky commands the local rules miss are checked by the daemon
within an 800 ms budget; safe commands print nothing. Features a new user should experience:
- **Warnings:** `[STOP]`/`[CAREFUL]` blocks, the confirm gate, quiet for safe commands.
- **Learning:** every warning teaches (what happens, why, a safer command); `[?question]` bracket
  queries (answered by the AI; need a key), what-if / consequence preview, the command guide and
  remediation alternatives. FIRST inventory what really exists in `shellmate/agents/query.py`,
  `shellmate/providers/groq_command_guide.py`, `shellmate/orchestration/analysis_graph.py` and the
  README, then test each as the user would reach it. If a learning feature is unreachable or
  undiscoverable for a new user, that is a bug: record it, fix it or list it under Decisions.
- **Suggestions:** ghost text while typing (PowerShell 7.2+ compiled predictor); Tab autocomplete is
  opt-in (`sm config set tab on|off`, default off), one Tab accepts, in PowerShell and in bash/ble.sh.
- **Setup and settings:** `sm install` (two questions, Enter skips both), `sm config` (key, tab, provider),
  `sm enable|disable|status|uninstall`, `NO_COLOR`, `SM_NONINTERACTIVE`, `SM_SKIP_KEY_CHECK`.

## How the developers test (investigated; use these, do not reinvent)
- Config: `pytest.ini` markers `journey`, `live`, `visible`, `package_e2e`, `requires_api`, `slow`,
  `windows`, `linux`, `autocomplete`, `intercept`, `agentic`.
- CI (`.github/workflows/ci.yml`): (1) `python -m build`, `twine check dist/*`, install the wheel,
  smoke `sm --help`, `sm --version`, import checks, and `importlib.resources` checks that
  `adapters/ble_adapter.sh`, `rules/catastrophic.yaml`, `rules/definitions/filesystem.yaml`,
  `agents/chain_patterns.yaml` ship in the wheel (Python 3.10, 3.11, 3.12); (2) offline package e2e:
  `pytest tests/e2e_package -m "not requires_api and not slow"` on ubuntu + windows. Reproduce (1)
  locally on every Python version you can get through `uv python`/`uv venv --python 3.10|3.11|3.12`.
- Test folders: `tests/*.py` unit/guard tests; `tests/e2e` (6 layers: daemon, langgraph, agent context,
  providers, shell integration, workflows); `tests/e2e_package` (installed-wheel phases 1-6);
  `tests/windows_e2e` (ConPTY + Pester, see its README); `tests/phase1_spike`;
  `tests/journey` (J01-J60: hidden ConPTY terminal via `tests/journey/term.py`, opt-in visible Windows
  Terminal tab `-m visible` with `SM_VISIBLE_OK=1`, real WSL bash + ble.sh `test_j53`, the clean room
  `test_j60`, live AI `-m live`); `tests/journey/walkthrough.py` (human-readable walk).
- Docs to read first: `README.md`, `docs/qa-checklist.md` (smoke list, catastrophic and safe command
  lists, regression), `docs/e2e-test-specification.md`, `docs/pip-package-e2e-edge-tests.md`,
  `tests/windows_e2e/README.md`, `ralph/PROGRESS.md` (the previous loop: bugs B1-B26 and their fixes).

## Facts that already cost time (do not relearn them)
- Port 9823 is fixed and exclusive. Run daemon tests one process at a time. Never touch a daemon you
  did not start. Use the `daemon_guard` fixture; after any run `netstat -ano | grep 9823` must show
  nothing LISTENING, and no leaked python/pwsh/wsl processes of yours remain.
- `rm -rf /` really deletes in PowerShell. ALWAYS stub `rm` first and PROVE the stub (`install_rm_stub`
  in `tests/journey/flows.py`; in bash a function). Never type destructive commands without that.
- A test must be seen FAILING once before you trust it (negative control). Several earlier tests passed
  vacuously (regex backslashes, screenshot size, echoed text). Prove state with files/markers or the
  edit buffer (F12 dump handler), never with a screenshot alone (pyte does not implement CSI s/u).
- Shell heredocs halve backslashes: write test files with Write/Edit, or use `chr(92)`.
- This machine has a STALE global `shellmate` 3.0.0 / `shellmate-cli` 3.0.1: it shadows the repo. A fresh
  install must therefore use a new venv and a minimal PATH; never trust `import shellmate` from the repo cwd.
- Windows Terminal profile must have `"elevate": false` for the visible layer (already set) and the Claude
  session must be non-elevated or the tab elevated to match.
- Git: `tests/` and `docs/` are gitignored; force-add test sources (`git add -f`). `.gitattributes` pins
  `*.sh`/`*.zsh` to LF; a CRLF adapter breaks bash. Run the unit suite before EVERY commit.
- Keys: live tests need a Groq key (`gsk_` prefix, console.groq.com; NOT the xAI Grok key, which is
  `XAI_API_KEY`). The user already gave a Groq key in an earlier conversation, but this loop does not
  have it: it is never stored in files or memory. It comes ONLY from the `GROQ_API_KEY` environment
  variable of the Claude Code process (check with `[ -n "$GROQ_API_KEY" ]`, never echo it). If it is
  absent, do not ask in chat and do not search the disk for one: record it in BLOCKED with the one
  line the user must run (`setx GROQ_API_KEY <key>` then restart Claude Code, or set it before
  launching `claude`), run everything else, and do not emit the promise. Never print, log,
  write to a file or commit a key; use `test-xxx` placeholders elsewhere; redact in screenshots.
  The Groq default model `qwen/qwen3.8-27b` is CORRECT: do not change it.
- WSL has Ubuntu with bash 5.3 and `uv`; no `make`; `python3 -m venv` is unavailable, use `uv venv`.

## Hard rules
- Work on a new branch `test/fresh-install-e2e` created from the current branch. Never push, merge or open PRs.
- Do not delete a feature to make a test pass. Dead code goes under "Decisions needing the user".
- Fix product bugs test-first (red, fix, green, full unit suite, commit). A wrong or stale test is fixed only
  with a written reason in the progress log; a test is never weakened just to go green.
- Every skip must have a recorded, justified reason (missing hardware, opt-in layer, OS). Unexplained skips
  count as failures. Do not mark things `xfail` to hide them.
- Commit messages end with: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Use the skills: write the plan with `plan-writing` (Skill tool, skill `plan-writing`); use `brainstorming`
  only when a real design question blocks test design; run `verification-before-completion` before every
  claim of "fixed", "passing" or "done", and before the promise. Evidence (command output) before assertions.

## Phase 0: orient (every iteration)
Read `ralph/E2E_PROGRESS.md` (create it on the first iteration: Summary, BLOCKED, Checklist, Matrix, Bugs,
Decisions, Log), `git status`, `git log -5`. Do the next unchecked item. Keep each iteration to one coherent
step and leave the repo committed and the daemon port free.

## Phase 1: plan (first iteration only, then refine)
Use `plan-writing`. Produce the TEST MATRIX in `ralph/E2E_PROGRESS.md`: rows = capabilities, columns = layers
(smoke, integration, startup/cold, persistence, robustness, learning, warnings, suggestions, uninstall/upgrade),
each cell = the exact command and its current status. Map existing tests to cells first; the gaps become new
tests. Include these environments: Windows PowerShell 7 (hidden ConPTY), Windows PowerShell 5.1 fallback
(if `powershell.exe` exists), visible Windows Terminal tab, WSL Ubuntu bash + ble.sh, Python 3.10/3.11/3.12
wheels.

## Phase 2: the fresh-install environment (build it once, reuse it, rebuild for the final run)
"Fresh" means a new user's computer. Prefer a disposable OS if available (Windows Sandbox, a VM, a new WSL
distro via `wsl --import`); if none is available, the clean room is: (a) `python -m build` in a temp out-dir
(NOT the stale `dist/`/`build/` dirs in the repo), `twine check`; (b) `uv venv` + `uv pip install` of that
wheel; (c) an empty HOME whose folder name has a space and a non-ASCII letter, empty APPDATA/LOCALAPPDATA;
(d) PATH = the venv + PowerShell + Windows only; no PYTHONPATH, no SM_* variables, no `SHELL`, no keys unless
a live test adds one; (e) Linux: a new HOME in WSL, `uv venv`, ble.sh downloaded from its release page and
installed like a new user would, `[[ ${BLE_VERSION-} ]] && ble-attach` last in `.bashrc`. `tests/journey/
test_j60_clean_room.py` already implements this; extend it, do not duplicate it. Record how "fresh" each run was.

## Phase 3: run every layer, record, then fix
Run in this order, each as its own command, recording pass/fail/skip counts in the progress file:
1. Build + metadata + wheel smoke exactly as CI does, on each available Python version.
2. Unit: `python -m pytest tests -q --ignore=tests/journey --ignore=tests/e2e --ignore=tests/e2e_package
   --ignore=tests/windows_e2e --ignore=tests/phase1_spike`.
3. `tests/e2e_package -m "not requires_api and not slow"`, then the slow/requires_api ones with the key set.
4. `tests/e2e`, `tests/phase1_spike`, `tests/windows_e2e` (Pester parts included if Pester is available).
5. `tests/journey -m "not visible and not live"` (about 20 min), then `-m live` (key from env), then
   `SM_VISIBLE_OK=1 pytest tests/journey -m visible`.
6. The clean-room journeys (`test_j60`, Windows A/B and Linux/WSL) and `python tests/journey/walkthrough.py`.
For every failure: reproduce, find the root cause (not the symptom), write or fix the test so it is red for
the right reason, fix the product, rerun that test, then the unit suite, then commit. Log each bug as `B27...`
with cause and fix.

## Phase 4: the new-user experience pass (the human journey, with real keystrokes)
Walk it end to end in a fresh install and write what a beginner sees, line by line, in the progress file:
install (the two questions), a new window, `sm enable`, a safe command (silent), `rm -rf /` (STOP/Why/Try/
confirm), a risky-not-catastrophic command (`git push --force`, `git reset --hard`, `chmod -R 777 .`,
`rm -rf ./build`), a typo-ish command, ghost text while typing `git pu`, Tab off then on, `[?why is this
dangerous]` style queries with a key, `sm status` in every state (running, stopped, no key, bad key,
model unavailable), `sm config` flows, disable, enable again, restart the shell, reinstall over an existing
install, upgrade from the previous wheel, uninstall, reinstall. Judge it as a beginner: unclear wording,
slow steps (anything over ~2 s without a message), dead ends, jargon. Those are bugs too; fix or list them.

## Phase 5: startup and persistence matrix (must all be covered by automated tests)
Cold CLI start, `sm enable` ready time, first answer after enable (known: ~1.9 s, instant after ~2.6 s),
new-shell load time, first Enter latency with and without the daemon; settings, key and cache surviving
restarts; crashed daemon, stale state, busy port, two daemons, two shells; broken or hand-edited config;
profile edits that preserve the user's own lines; repeated install/uninstall; OneDrive-redirected
Documents; usernames with spaces/non-ASCII; very long and oddly quoted commands; offline and bad-key modes;
narrow and wide terminals; `NO_COLOR`.

## Completion (strict)
Output `<promise>E2E COMPLETE</promise>` ONLY when ALL of these are true and shown with fresh command output in
the progress file under "Final verification":
1. One final consecutive run, started from a rebuilt wheel in a NEW fresh environment, passes every layer in
   Phase 3 with 0 failed and 0 errors; every skip is individually justified; the live layer ran with a real key
   (or the progress file proves the user withheld it, and then you do NOT emit the promise).
2. The visible-tab layer and the WSL bash + ble.sh layer passed in that run.
3. The Phase 4 walk was done on that same fresh install and no open Beginner-blocking issue remains.
4. `verification-before-completion` was executed and its checks are quoted; the port is free; no leaked
   processes; the working tree is committed; no key appears anywhere (`git grep` on the key prefix is empty).
5. The matrix has no empty cell: each is passing, or listed under Decisions with the user's name on it.
If something needs the user (key, Windows Terminal tab, an approval), write it under BLOCKED, continue every
other item, and do not emit the promise. Never emit it to leave the loop.
