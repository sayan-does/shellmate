# E2E fresh-install loop: progress

Branch `test/fresh-install-e2e` (from `feat/journey-redesign`). Plan: `fresh-install-e2e.md`. Rules: `RALPH_E2E_PROMPT.md`.

## Summary
| Layer | Last result | Fresh env? |
|---|---|---|
| T1 build + twine + wheel smoke 3.10/3.11/3.12 | 4 passed (test_j61) | fresh venv per version |
| T2 unit | 184 passed | n/a |
| T3 e2e_package | offline 30 passed + 3 skipped; slow 15 passed; 1 requires_api BLOCKED (no key) | fresh venv from freshly built wheel (fixture) |
| T4 e2e / spike / windows_e2e | not run | |
| T5 journey hidden / live / visible | not run | |
| T6 clean room A/B/Linux + walkthrough | not run | |
| T7 beginner walk | not run | |

## BLOCKED / needs you (no completion promise while any item is open)
1. **GROQ_API_KEY is not in the Claude Code process environment** (checked iteration 1, value never printed). The live layer (`-m live`, `requires_api` e2e, `[?question]` queries) cannot run. Fix: `setx GROQ_API_KEY <new key>` then restart Claude Code (or set it before launching `claude`). The key pasted earlier in a chat should be rotated first.

## Checklist
- [x] Branch `test/fresh-install-e2e` created
- [x] Plan written (`fresh-install-e2e.md`, plan-writing skill)
- [ ] T1 ... T10 (see plan)

## Environment facts (iteration 1)
python 3.13.12 default; uv 0.11.23; py3.11 present via uv, 3.10 and 3.12 downloadable; WSL Ubuntu OK; Windows PowerShell 5.1 present (`powershell.exe` 5.1.26100) besides pwsh 7.

## Skips (each justified)
- e2e_package `@linux` x2: Linux-only; TODO run in WSL (see checklist).
- e2e_package `test_phase3_cli_lifecycle.py:61`: binding port 9823 is restricted on Windows (design of the test).

## Matrix (capability x layer)
To be filled in iteration 2 after mapping existing tests (J01-J60, e2e, e2e_package, windows_e2e).

## Bugs
(continue numbering from B27; previous loop: B1-B26 in `ralph/PROGRESS.md`)

## Decisions needing the user
(none yet)

## Log
- iter 1 (cont.): T1 done (test_j61, 4 passed). T3: 10 stale e2e_package tests found after the redesign (not product bugs): version constant 3.0.0 vs 3.0.2 (now read from pyproject), `sm config KEY VALUE` / CONTEXT7 (now `config set GROQ_API_KEY`), adapter copy to ~/.shellmate on Windows (B1: sourced in place), "dry run" wording, "not set" wording, plus a real test-isolation bug: the tests inherited SHELL (Git Bash => bash hook) and the developer's real API keys (now removed in `_merge_env`). All green: 30 passed.
- iter 1: Phase 0 done: branch created, tools checked, key absent (BLOCKED), plan written.
