# ShellMate

**A friendly safety net for your terminal.**

[![PyPI](https://img.shields.io/pypi/v/shellmate-cli)](https://pypi.org/project/shellmate-cli/)
[![Python](https://img.shields.io/pypi/pyversions/shellmate-cli)](https://pypi.org/project/shellmate-cli/)
[![License: MIT](https://img.shields.io/pypi/l/shellmate-cli)](LICENSE)

The terminal is powerful — and a little scary when you're starting out. One wrong
command can delete files, wipe a branch, or break something you didn't mean to touch.

ShellMate is like having an experienced friend looking over your shoulder. When you
press Enter on a command that could really hurt, it stops, tells you **in plain
English** what the command would do, **why** that matters, and what to **try instead**.
It never runs anything for you — **you're always the one in control.**

```text
$ rm -rf /
[STOP] Deletes everything on this drive, with no way to undo it.
       Why: -rf skips every confirmation, and / is the top of the filesystem.
       Try: rm -ri ./folder   (asks before each delete)
       Press Enter again only if you are sure.

$ git push --force
[STOP] Overwrites the remote branch's history with yours.
       Why: Commits other people pushed to that branch can be lost for good.
       Try: git push --force-with-lease   (refuses if someone else pushed first)
       Press Enter again only if you are sure.
```

---

## Why you'll like it

- **Stops the scary stuff.** Genuinely dangerous commands (like `rm -rf /` or a force
  push) are caught instantly, on your own computer, and ask you to confirm first.
- **Teaches as it protects.** Every warning says what happens, *why*, and a safer
  way — so you learn the reason, not just the rule.
- **Answers your questions.** Not sure what a command does? Type `[?what does this do]` after it
  and press Enter: ShellMate answers in plain English and does *not* run it (needs an API key).
- **Stays quiet otherwise.** Safe commands run normally — no pop-ups, no nagging.
- **Suggestions while you type** (PowerShell 7.2+): common `git`, `docker`, `kubectl`
  and `npm` commands appear as grey ghost text; press the Right Arrow to accept.
  **Tab autocomplete is optional and off by default**: turn it on and Tab accepts the
  suggestion too (see below).
- **You stay in control.** ShellMate only *shows* you things. It never executes
  commands on its own.

---

## Get started in 3 steps

### 1. Install it

```bash
pip install shellmate-cli
```

### 2. Connect it to your shell

```bash
sm install
```

It adds one line to your shell profile and asks two quick questions (an API key, and
whether Tab should accept suggestions). Both are optional — press Enter to skip.

### 3. Turn it on

```bash
sm enable
```

Then **use your terminal normally.** ShellMate speaks up only when something is risky.

> **What you need:** Python 3.10+, and either **Windows PowerShell** or, on
> **Linux/WSL**, [ble.sh](https://github.com/akinomyoga/ble.sh). A new terminal window
> picks up the shell hook.

### Optional: an API key for AI explanations

The instant danger checks need no key at all. For AI explanations of trickier
commands, add a free key from **[console.groq.com](https://console.groq.com)**:

```bash
sm config key
```

It lets you pick a provider and paste the key. The key is stored privately on your
computer and never lands in your command history.

---

## What it feels like to use

| You press Enter on | You see | What it means |
|--------------------|---------|---------------|
| `ls` | *(nothing)* | Totally safe — ShellMate stays quiet. |
| `rm -rf /` | `[STOP] Deletes everything...` | Dangerous. It won't run until you press Enter a second time. |
| `git push --force` | `[STOP] Overwrites the remote branch's history...` | Same: you get the why, a safer command, and a second chance. |

**Dangerous commands don't run on the first Enter.** You get a clear explanation, and
only a *second* Enter actually runs them — a gentle "are you sure?" that has saved
many people from a bad day.

**Tab autocomplete is optional and off by default.** Turn it on and one press of Tab
accepts the ghost-text suggestion, with a short "here's what this will do" preview before
you commit to it. Turn it off and Tab stays your shell's own completion (the Right Arrow
still accepts the ghost text, as it always does in PowerShell):

```bash
sm config set tab on
sm config set tab off
```

It takes effect immediately, with no need to restart your shell.

---

## Everyday commands

These are the only commands you need:

| Command | What it does |
|---------|--------------|
| `sm install` | Connect ShellMate to your shell (one time). |
| `sm enable` | Turn ShellMate on. |
| `sm disable` | Turn it off. |
| `sm status` | Is it running? Is AI on? Is the shell hook installed? |
| `sm config` | Show your API key (masked) and the Tab setting. |
| `sm uninstall` | Remove ShellMate from your shell (keeps your settings). |
| `sm --help` | The short version of this table. |

---

## A note on your privacy

Being honest about how it works:

- The **instant danger checks** (like catching `rm -rf /`) run **entirely on your
  computer** — no internet needed.
- When ShellMate asks an AI for help explaining a trickier command, the **command text
  you typed** is sent to the AI provider you chose (e.g. Groq) so it can analyze it.
- Your API key is stored locally in a private config file, never in your shell history.
- As with any tool that talks to a cloud service, **avoid typing passwords or secret
  keys directly on the command line.**

---

## Troubleshooting

- **"I don't see any warnings."** Run `sm status`: it tells you whether ShellMate is
  running and whether the shell hook is installed. If the hook is missing, run
  `sm install` and open a new terminal. Remember that safe commands are meant to be silent.
- **"It says my AI model isn't available."** Some free accounts can't use every model.
  `sm enable` and `sm status` show a *Heads up* line with the models your key can use;
  pick one with `sm config set providers.risk_analysis.model <name>`.
- **"Is it slowing me down?"** Safe commands get an instant local check and nothing
  else. Only genuinely unclear commands ever wait on the AI.
- **"I want plain text."** Set the `NO_COLOR` environment variable.

---

<details>
<summary><b>Under the hood</b> (for the curious / power users)</summary>

### How it works

```
You press Enter in the shell
    → ble.sh (Linux/WSL) or PSReadLine (Windows) adapter
    → local catastrophic-rule check (no network)           ← the instant block
    (with Tab on) Tab → background daemon (TCP 127.0.0.1:9823)
    → analysis pipeline → what / why / try preview
```

Three pieces, fastest first:

1. **Instant catastrophic check** — local YAML rules (`shellmate/rules/catastrophic.yaml`),
   no API. Each rule carries the plain-English message, the *why*, and the *try* shown above.
2. **Ghost-text suggestions** (PowerShell 7.2+) — a small *compiled* predictor that only reads
   built-in tables of common subcommands and flags, so it answers in microseconds and never runs
   PowerShell on PSReadLine's background thread (a script-based predictor there broke the Enter
   key). The compiled assembly is cached after the first load.
3. **Full analysis** (Tab preview, when Tab autocomplete is on) — rules → exact-match
   cache → AI + context agents when risk is unclear. Without an API key it says nothing
   rather than guessing.

### Install from source

```bash
git clone https://github.com/sayan-does/shellmate.git
cd shellmate
pip install -e ".[dev]"
python -m build
```

### The preview format

One layout everywhere (PowerShell and bash), computed once in `shellmate/ui/annotations.py`:

| Label | Colour | Meaning |
|-------|--------|---------|
| `[STOP]` | red | Will hurt / blocked until you confirm. |
| `[CAREFUL]` | yellow | Worth a second look. |
| `Why:` | grey | The reason it matters. |
| `Try:` | green | A safer command. |

Safe commands show nothing. When it changes the advice, the environment is said in
words ("This looks like production.") instead of a badge.

### Bracket syntax (typed at the END of a command; the shell strips it before anything runs)

| Syntax | Purpose | Example |
|--------|---------|---------|
| `[?…]` | Ask a question about the command. It is answered under the prompt and the command is **not** run; it stays in your line without the brackets, so you decide. Answers need an API key. | `docker rm $(docker ps -aq) [?why dangerous]` |
| `[!…]` | Reserved: removed before the command runs, no effect yet | `rm -rf /tmp [!force]` |
| `[@key=value]` | Override what the analysis assumes (e.g. the environment); removed before the command runs | `git reset --hard [@env=production]` |

### Full CLI

| Command | Description |
|---------|-------------|
| `sm install` | Add the shell hook (PowerShell profile, or bash/zsh via ble.sh); asks about a key and Tab |
| `sm uninstall` | Remove the shell hook (keeps your settings and keys) |
| `sm config` | Show the API key (masked) and the Tab setting |
| `sm config key` | Guided API-key entry |
| `sm config set <setting> <value>` | `tab on\|off`, `GROQ_API_KEY <key>`, or an advanced dotted key |
| `sm enable` / `sm disable` | Start / stop the daemon |
| `sm status` | Running? AI on? Tab? Shell hook? Only real trouble gets an extra line |
| `sm --help` / `sm --version` | Help / version |

```bash
sm install --dry-run                                 # preview changes without touching files
sm config set GROQ_API_KEY <key>                     # save a key without prompts (scripts, CI)
sm config provider risk_analysis xai grok-3-mini     # advanced: set a provider role
sm config set cache.max_entries 200                  # advanced: YAML override (dotted key)
```

Exit codes: `0` success · `2` usage error · `3` temporary error · `4` internal error.
Errors are one line on stderr: `sm: <what went wrong>. Try: <what to do>`.

### Analysis pipeline

Defined in `shellmate/orchestration/analysis_graph.py` (LangGraph `StateGraph`):

```mermaid
flowchart TD
    START([start]) --> sanitize --> parse --> command_chain --> rules --> cache
    cache -->|early exit| format
    cache -->|needs AI| supervisor
    supervisor -->|gather context| context_worker
    supervisor -->|env only| env_context
    context_worker --> risk_analyzer
    env_context --> risk_analyzer
    risk_analyzer --> consequence_builder --> remediation --> command_guide --> format
    format --> query
    query --> END([end])
```

**Early exits** (skip AI): sanitizer correction, high-confidence rule match, cache hit.

### Daemon agents (started by `sm enable`)

| Agent | Purpose |
|-------|---------|
| Watcher | OS, shell, git, tech-stack snapshot |
| Librarian | Project file index + search |
| Environment | Environment / staging signals |
| CommandChain | Chain-pattern analysis |
| Query | Answers `[?…]` queries |

### Providers

| Stage | Default | Fallback |
|-------|---------|----------|
| Supervisor / risk / guide | Groq | Grok (xAI) / heuristic |
| Remediation | OpenRouter | Grok (xAI) / Groq guide / generic text |

Configure **at least one** of Groq, OpenRouter, or Grok (xAI) for AI explanations.
Instant catastrophic gating always uses local rules, with or without a key.

### Where things live

| Purpose | Linux / macOS | Windows |
|---------|---------------|---------|
| Config + `.env` | `~/.config/shellmate` | `%APPDATA%\ShellMate` |
| State / sessions / logs | `~/.local/state/shellmate` | `%LOCALAPPDATA%\ShellMate` |
| Cache | `~/.cache/shellmate` | `%LOCALAPPDATA%\ShellMate\cache` |
| Shell hook | `~/.bashrc` / `~/.zshrc` (adapter copied to `~/.shellmate/adapters/`) | your PowerShell profile (the adapter is loaded from the installed package) |

### Environment variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `GROQ_API_KEY` | one of the three | Risk analysis, supervisor, command guide |
| `OPENROUTER_API_KEY` | one of the three | Remediation alternatives |
| `XAI_API_KEY` | one of the three | Risk + remediation via Grok |
| `GROQ_SUPERVISOR_MODEL` | no | Override supervisor model (default `qwen/qwen3.8-27b`) |
| `XAI_MODEL` | no | Override Grok model (default `grok-3-mini`) |
| `NO_COLOR` | no | Plain text output |
| `SM_NONINTERACTIVE` | no | Never prompt (scripts, CI) |
| `SM_SKIP_KEY_CHECK` | no | Don't check a key online when saving it (offline, CI) |

Optional YAML overrides live in `<config_dir>/config.yaml`.

### Dependencies (authoritative: `pyproject.toml`)

`click`, `rich`, `pyyaml` (CLI/UI) · `langgraph`, `langchain-core` (orchestration) ·
`groq`, `openai` (providers) · `psutil`, `watchdog` (runtime).

CI builds and smoke-tests the wheel on Python 3.10–3.12. Publishing runs on `v*` tags
via Trusted Publishing (`.github/workflows/publish.yml`).

</details>

---

Made to make the terminal a little less scary. **MIT licensed** — contributions welcome at
[github.com/sayan-does/shellmate](https://github.com/sayan-does/shellmate).
