# Fresh-install E2E verification

## Goal
Prove ShellMate works for a brand-new user on every layer (build, install, startup, warnings,
learning, suggestions, persistence, uninstall), fixing every failure test-first, ending in ONE clean
consecutive run from a rebuilt wheel in a fresh environment.

## Tasks
- [ ] T1: Build wheel in a temp dir, `twine check`, install into `uv venv --python 3.10|3.11|3.12`, run the CI smoke lines → Verify: all three versions print `sm --version` and find the 4 packaged files
- [ ] T2: Unit layer (`tests/*.py`) → Verify: 0 failed
- [ ] T3: `tests/e2e_package` (offline, then slow/requires_api) → Verify: 0 failed, skips justified
- [ ] T4: `tests/e2e`, `tests/phase1_spike`, `tests/windows_e2e` → Verify: 0 failed, skips justified
- [ ] T5: `tests/journey -m "not visible and not live"` then `-m live` (needs GROQ_API_KEY) then `SM_VISIBLE_OK=1 -m visible` → Verify: 0 failed
- [ ] T6: Clean-room journeys (`test_j60`: Windows A/B, Linux/WSL) + `walkthrough.py` → Verify: pass, port free afterwards
- [ ] T7: Beginner walk on a fresh install (real keystrokes), log what is seen; fix or list every dead end, jargon, or >2 s silent step → Verify: written in `ralph/E2E_PROGRESS.md`
- [ ] T8: Fill matrix gaps: learning features (`[?q]`, what-if, guide, remediation), startup/persistence list → Verify: each has an automated test seen failing once
- [ ] T9: Fix every bug found (red test, fix, green, full unit suite, commit) → Verify: bug log B27+ closed
- [ ] T10: Phase X Verification (LAST): rebuild wheel, new fresh env, rerun T1-T6, run `verification-before-completion` → Verify: 0 failed/0 errors, port free, no leaked processes, no key in `git grep`

## Done When
- [ ] The final run in T10 is clean and quoted in `ralph/E2E_PROGRESS.md` under "Final verification"
- [ ] Live layer ran with a real key (else BLOCKED and no promise)

## Notes
State and the matrix live in `ralph/E2E_PROGRESS.md`. Full rules: `RALPH_E2E_PROMPT.md`.
