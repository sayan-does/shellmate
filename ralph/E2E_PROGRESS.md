# E2E fresh-install loop: progress

Branch `test/fresh-install-e2e` (from `feat/journey-redesign`). Plan: `fresh-install-e2e.md`. Rules: `RALPH_E2E_PROMPT.md`.

## Summary
| Layer | Last result | Fresh env? |
|---|---|---|
| T1 build + wheel smoke 3.10/3.11/3.12 | not run | |
| T2 unit | not run | |
| T3 e2e_package | not run | |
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

## Matrix (capability x layer)
To be filled in iteration 2 after mapping existing tests (J01-J60, e2e, e2e_package, windows_e2e).

## Bugs
(continue numbering from B27; previous loop: B1-B26 in `ralph/PROGRESS.md`)

## Decisions needing the user
(none yet)

## Log
- iter 1: Phase 0 done: branch created, tools checked, key absent (BLOCKED), plan written.
