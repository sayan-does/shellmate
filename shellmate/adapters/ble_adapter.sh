#!/bin/bash
# ShellMate ble.sh adapter — two-phase autocomplete annotations
#
# Phase 1 (instant): catastrophic matcher → placeholder annotation
# Phase 2 (debounced 300ms): /analyze-partial → replace annotation in-place
# Tab×2: accept completion → consequence preview below prompt

# Global state
_SHELLMATE_NEEDS_CONFIRM=""
_SHELLMATE_LAST_DANGEROUS=""
_SHELLMATE_LAST_ANNOTATION=""
_SHELLMATE_DEBOUNCE_PID=""
_SHELLMATE_ROOT=""
_SHELLMATE_TAB_STATE=""             # "" | "suggested" | "consequence_shown"
_SHELLMATE_TAB_CMD=""               # full command string after completion accepted
_SHELLMATE_CONSEQUENCE_REQUIRE_CONFIRM=""   # cmd waiting for second Enter
_SHELLMATE_CONSEQUENCE_CONFIRM_ARMED=""     # set after first Enter blocked

_shellmate_resolve_root() {
  if [[ -n "$_SHELLMATE_ROOT" ]]; then
    echo "$_SHELLMATE_ROOT"
    return
  fi
  local root
  root=$(python3 -c "import shellmate, os; print(os.path.dirname(shellmate.__file__))" 2>/dev/null)
  if [[ -z "$root" ]]; then
    # Fallback: adapter lives in <repo>/adapters/
    root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  fi
  _SHELLMATE_ROOT="$root"
  echo "$root"
}

_SHELLMATE_TTY="${_SHELLMATE_TTY:-/dev/tty}"
_SHELLMATE_STATE_FILE="${_SHELLMATE_STATE_FILE:-${XDG_RUNTIME_DIR:-/tmp}/shellmate-confirm-$$}"
_SHELLMATE_PREVIEW_ROWS=0

# NO_COLOR (https://no-color.org): any non-empty value means plain text.
# _shellmate_paint <sgr> <text> prints one line, coloured unless NO_COLOR is set.
_shellmate_paint() {
  if [[ -n "${NO_COLOR:-}" ]]; then printf '%s\n' "$2"; else printf '\033[%sm%s\033[0m\n' "$1" "$2"; fi
}

# JSON that carries preview_lines -> ANSI lines on stdout (colour by role: red=stop,
# yellow=careful, green=Try, grey=Why). The LAYOUT is computed once, in Python.
_shellmate_print_preview() {
  python3 -c '
import sys, json, os
sgr = {"caution": "91", "warning": "93", "suggestion": "92", "dim": "90"}
if os.environ.get("NO_COLOR"):
    sgr = {}
try:
    lines = json.loads(sys.argv[1]).get("preview_lines") or []
except Exception:
    lines = []
for l in lines:
    code = sgr.get(l.get("role"))
    print(("\033[%sm%s\033[0m" % (code, l.get("text", ""))) if code else l.get("text", ""))
' "$1" 2>/dev/null
}

# Draw the preview UNDER the prompt: make room (IND scrolls if the prompt is on the last row),
# save the cursor once, put each row at column 1 with relative moves, restore once.
_shellmate_draw_preview() {
  local ansi n line i
  ansi=$(_shellmate_print_preview "$1")
  [[ -z "$ansi" ]] && return 0
  n=$(printf '%s\n' "$ansi" | wc -l | tr -d ' ')
  {
    for ((i = 0; i < n; i++)); do printf '\033D'; done
    printf '\033[%dA\033%s' "$n" 7
    while IFS= read -r line; do printf '\033[1B\033[1G\033[2K%s' "$line"; done <<< "$ansi"
    printf '\033%s' 8
  } >"$_SHELLMATE_TTY" 2>/dev/null || true
  _SHELLMATE_PREVIEW_ROWS=$n
  # the async path runs in a subshell: leave the row count where the parent can read it
  printf '%s' "$n" >"${_SHELLMATE_STATE_FILE}.rows" 2>/dev/null || true
}

_shellmate_clear_preview() {
  local rows=$_SHELLMATE_PREVIEW_ROWS i f="${_SHELLMATE_STATE_FILE}.rows"
  if [[ -f "$f" ]]; then
    local fr; fr=$(<"$f")
    [[ "$fr" =~ ^[0-9]+$ ]] && (( fr > rows )) && rows=$fr
    rm -f "$f"
  fi
  (( rows > 0 )) || return 0
  {
    printf '\033%s' 7
    for ((i = 0; i < rows; i++)); do printf '\033[1B\033[1G\033[2K'; done
    printf '\033%s' 8
  } >"$_SHELLMATE_TTY" 2>/dev/null || true
  _SHELLMATE_PREVIEW_ROWS=0
}

_shellmate_render_annotation() {
  # Render annotation below command line without moving cursor permanently.
  # Uses ble.sh canvas when available; falls back to ANSI save/restore.
  local text="$1"
  _SHELLMATE_LAST_ANNOTATION="$text"
  if type ble/canvas/put.draw &>/dev/null; then
    if [[ -n "${NO_COLOR:-}" ]]; then ble/canvas/put.draw "${text}"; else ble/canvas/put.draw "\e[91m${text}\e[m"; fi
  else
    # ANSI: save cursor, move down, clear line, write, restore
    printf '\e[s\e[1B\e[2K%s\e[u' "$text" >/dev/tty 2>/dev/null || true
  fi
}

_shellmate_clear_annotation() {
  _SHELLMATE_LAST_ANNOTATION=""
  if type ble/canvas/put.draw &>/dev/null; then
    ble/canvas/put.draw ""
  else
    printf '\e[s\e[1B\e[2K\e[u' >/dev/tty 2>/dev/null || true
  fi
}

_shellmate_show_consequence_async() {
  local cmd="$1"
  # quiet placeholder now; replaced (or cleared) when the answer arrives
  _shellmate_clear_preview
  _shellmate_draw_preview '{"preview_lines":[{"text":"  Checking...","role":"dim"}]}'
  _shellmate_cancel_debounce

  # An interactive bash announces a background job ("[1] 4250") in the middle of the user's line;
  # start ours with job-control messages off, then put the shell back as it was.
  local _sm_opts=$-
  set +m
  {
  (
    local sm_path raw first_role
    sm_path=$(_shellmate_resolve_root)
    # run BY PATH from this adapter's own package; the daemon lays the preview out for our width
    raw=$(timeout 2 python3 "$sm_path/ipc/ps_client.py" "$cmd" --width "${COLUMNS:-80}" 2>/dev/null)
    _shellmate_clear_preview
    [[ -z "$raw" ]] && exit 0
    _shellmate_draw_preview "$raw"
    first_role=$(python3 -c 'import sys,json; l=json.loads(sys.argv[1]).get("preview_lines") or []; print(l[0].get("role","") if l else "")' "$raw" 2>/dev/null)
    # This runs in a background subshell, so a variable set here would never reach the shell
    # that handles Enter (B20). Hand the "needs a second Enter" state over through a file.
    if [[ "$first_role" == "caution" ]]; then
      printf '%s' "$cmd" >"$_SHELLMATE_STATE_FILE"
    else
      rm -f "$_SHELLMATE_STATE_FILE"
    fi
  ) &
  } 2>/dev/null   # bash prints the "[1] pid" job notice to ITS stderr: drop it
  _SHELLMATE_DEBOUNCE_PID=$!
  [[ "$_sm_opts" == *m* ]] && set -m
}

sm_instant_check() {
  # Returns 0 on a catastrophic match. Prints the matcher's JSON (incl. preview_lines).
  # The script is run BY PATH from the same package as this adapter, never a stale copy.
  local cmd="$1" sm_path result
  sm_path=$(_shellmate_resolve_root)
  [[ -z "$sm_path" ]] && return 1
  result=$(python3 "$sm_path/rules/catastrophic_matcher.py" "$cmd" --width "${COLUMNS:-80}" 2>/dev/null)
  echo "$result"
  [[ "$result" == *'"matched": true'* || "$result" == *'"matched":true'* ]]
}

_shellmate_cancel_debounce() {
  if [[ -n "$_SHELLMATE_DEBOUNCE_PID" ]]; then
    kill "$_SHELLMATE_DEBOUNCE_PID" 2>/dev/null || true
    _SHELLMATE_DEBOUNCE_PID=""
  fi
  python3 -c "
import sys
try:
    sys.path.insert(0, r'''$(_shellmate_resolve_root)''')
    from ipc.client import _debounced_client
    _debounced_client.cancel()
except Exception:
    pass
" 2>/dev/null || true
}

_shellmate_start_debounce() {
  # Pivot Phase 3 Task 3.3: use ipc.client.analyze_partial_debounced (300ms Timer)
  local cmd="$1"
  _shellmate_cancel_debounce

  (
    local sm_path
    sm_path=$(_shellmate_resolve_root)
    local annotation
    annotation=$(timeout 1.2 python3 -c "
import sys
import threading
sys.path.insert(0, r'''$sm_path''')
from ipc.client import analyze_partial_debounced

holder = {}
done = threading.Event()

def _cb(result):
    holder['r'] = result
    done.set()

analyze_partial_debounced(sys.argv[1], _cb)
if not done.wait(timeout=1.0):
    print('')
    raise SystemExit(0)

result = holder.get('r') or {}
lines = result.get('preview_lines') or []
print(lines[0].get('text', '')[:100] if lines else '')
" "$cmd" 2>/dev/null)
    if [[ -n "$annotation" ]]; then
      # Replace placeholder in-place (do not append)
      _shellmate_render_annotation "$annotation"
    fi
  ) &
  _SHELLMATE_DEBOUNCE_PID=$!
}

# --- ble.sh widget: keystroke / pre-exec path ---

function ble/widget/shellmate-on-keystroke {
  local cmd="${READLINE_LINE}"

  # Skip empty / very short input
  if [[ ${#cmd} -lt 2 ]]; then
    _shellmate_clear_annotation
    return 0
  fi

  # Phase 1: Instant catastrophic check (target <5ms with cached rules)
  local instant_json
  if instant_json=$(sm_instant_check "$cmd"); then
    _SHELLMATE_NEEDS_CONFIRM="$cmd"
    _shellmate_cancel_debounce
    _shellmate_render_annotation "[STOP] Looks dangerous. Checking..."
    # Kick pipeline anyway so placeholder is replaced with full consequence
    _shellmate_start_debounce "$cmd"
  else
    _SHELLMATE_NEEDS_CONFIRM=""
    # Phase 2: debounce full pipeline for non-catastrophic
    _shellmate_start_debounce "$cmd"
  fi
}

function ble/widget/shellmate-check-catastrophic {
  # PRECMD_EXEC / PREEXEC path — keep confirm double-tap semantics
  local line="${READLINE_LINE}"
  local instant_json
  if instant_json=$(sm_instant_check "$line"); then
    _SHELLMATE_NEEDS_CONFIRM="$line"
    _shellmate_render_annotation "[STOP] Looks dangerous. Press Enter to see why."
  else
    _SHELLMATE_NEEDS_CONFIRM=""
  fi
}

# ble.sh keeps the line being edited in _ble_edit_str (READLINE_LINE is plain readline's).
function _shellmate_current_line {
  printf '%s' "${_ble_edit_str-${READLINE_LINE-}}"
}

# Print text above the prompt the way ble.sh expects (it redraws the prompt afterwards).
function _shellmate_ble_print {
  if type ble/widget/print &>/dev/null; then
    ble/widget/print "$1"
  else
    printf '%s
' "$1"
  fi
}

function ble/widget/shellmate-before-exec {
  local line; line=$(_shellmate_current_line)

  # Gate 1: a catastrophic command is explained once; the second Enter is the explicit confirm
  local instant_json
  if instant_json=$(sm_instant_check "$line"); then
    if [[ "$_SHELLMATE_LAST_DANGEROUS" != "$line" ]]; then
      _SHELLMATE_LAST_DANGEROUS="$line"
      _shellmate_ble_print "$(_shellmate_print_preview "$instant_json")"
      return 1
    fi
  fi

  # Gate 2: a HIGH/CRITICAL consequence preview needs a second Enter. The state comes from a
  # file because the preview is produced in a background subshell (B20).
  local required=""
  [[ -f "$_SHELLMATE_STATE_FILE" ]] && required=$(<"$_SHELLMATE_STATE_FILE")
  [[ -z "$required" ]] && required="$_SHELLMATE_CONSEQUENCE_REQUIRE_CONFIRM"
  if [[ -n "$required" && "$required" == "$line" ]]; then
    if [[ "$_SHELLMATE_CONSEQUENCE_CONFIRM_ARMED" != "$line" ]]; then
      _SHELLMATE_CONSEQUENCE_CONFIRM_ARMED="$line"
      _shellmate_ble_print "$(_shellmate_paint 91 "Press Enter again only if you are sure.")"
      return 1
    fi
    _SHELLMATE_CONSEQUENCE_REQUIRE_CONFIRM=""
    _SHELLMATE_CONSEQUENCE_CONFIRM_ARMED=""
    rm -f "$_SHELLMATE_STATE_FILE"
  else
    _SHELLMATE_CONSEQUENCE_CONFIRM_ARMED=""
  fi

  _SHELLMATE_LAST_DANGEROUS=""
  _SHELLMATE_TAB_STATE=""
  _SHELLMATE_TAB_CMD=""
  return 0
}

# Enter. A PREEXEC hook cannot stop a command in ble.sh, so Enter itself is bound to this widget:
# it runs the gates above and only then lets ble.sh accept the line.
# B27: `[?question]`, `[!directive]`, `[@key=value]` typed AFTER a command. Only a run of them at the
# very end of the line counts (a glob in the middle, `ls [!a]*`, is never touched). Sets
# _SM_CLEANED (the command without them) and _SM_QUERIES; returns 0 when there was any.
function _shellmate_bracket_split {
  local re='^(.*[^[:space:]])[[:space:]]+\[([?!@])([^]]*)\][[:space:]]*$'
  local kind body found=1
  _SM_CLEANED=$1
  _SM_QUERIES=()
  while [[ "$_SM_CLEANED" =~ $re ]]; do
    _SM_CLEANED=${BASH_REMATCH[1]}
    kind=${BASH_REMATCH[2]}
    body=${BASH_REMATCH[3]}
    if [[ "$kind" == "?" && -n "${body//[[:space:]]/}" ]]; then
      _SM_QUERIES=("$body" "${_SM_QUERIES[@]}")
    fi
    found=0
  done
  return $found
}

# Answer the questions through the daemon (laid out in Python, like every preview) and print the answer.
function _shellmate_ask {
  local cmd="$1"; shift
  local sm_path; sm_path=$(_shellmate_resolve_root)
  local args=() q raw text
  for q in "$@"; do args+=(--ask "$q"); done
  raw=$(python3 "$sm_path/ipc/ps_client.py" "$cmd" --width "${COLUMNS:-80}" "${args[@]}" 2>/dev/null)
  text=$(_shellmate_print_preview "$raw")
  if [[ -z "$text" ]]; then
    text=$(_shellmate_paint 93 "ShellMate is not running, so it cannot answer."; _shellmate_paint 90 "Try: sm enable")
  fi
  _shellmate_ble_print "$text"
}

function ble/widget/shellmate-accept-line {
  local line; line=$(_shellmate_current_line)
  if _shellmate_bracket_split "$line"; then
    # the command goes back into the buffer without the brackets
    ble/widget/.replace-range 0 "${#line}" "$_SM_CLEANED"
    if (( ${#_SM_QUERIES[@]} > 0 )); then
      _shellmate_ask "$_SM_CLEANED" "${_SM_QUERIES[@]}"   # a question is answered, NOT run
      return 0
    fi
  fi
  if ble/widget/shellmate-before-exec; then
    ble/widget/accept-line
  fi
}

function ble/widget/shellmate-cancel-debounce {
  _shellmate_cancel_debounce
}

# Tab is opt-in: `ui.tab_autocomplete` in config.yaml (default OFF; `sm config set tab on|off`).
# Re-read on every Tab press so a change needs no new shell.
function _shellmate_tab_enabled {
  local f="${XDG_CONFIG_HOME:-$HOME/.config}/shellmate/config.yaml"
  [[ -f "$f" ]] && grep -Eq '^[[:space:]]*tab_autocomplete:[[:space:]]*true[[:space:]]*$' "$f"
}

function ble/widget/shellmate-complete {
  # Off: ShellMate does not touch Tab; run ble.sh's own completion.
  if ! _shellmate_tab_enabled; then
    ble/widget/complete
    return
  fi

  # ble.sh keeps the line in _ble_edit_str (READLINE_LINE is empty here).
  local line; line=$(_shellmate_current_line)
  if [[ ${#line} -lt 2 ]]; then ble/widget/complete; return; fi

  local sm_path
  sm_path=$(_shellmate_resolve_root)
  if [[ -z "$sm_path" ]]; then ble/widget/complete; return; fi

  # Same suggestion tables as the PowerShell ghost text (ipc/ps_client.py --complete): every
  # suggestion is a FULL line that extends what was typed, so accepting = inserting the rest.
  local first
  first=$(python3 "$sm_path/ipc/ps_client.py" --complete "$line" 2>/dev/null | python3 -c '
import sys, json
try:
    c = json.load(sys.stdin).get("completions") or []
except Exception:
    c = []
print(c[0] if c else "")
')

  if [[ -n "$first" && "$first" != "$line" && "$first" == "$line"* ]]; then
    local suffix="${first#"$line"}"
    if type ble/widget/insert-string &>/dev/null; then
      ble/widget/insert-string "$suffix"
    else
      READLINE_LINE="$first"; READLINE_POINT=${#READLINE_LINE}
    fi
    _SHELLMATE_TAB_STATE="consequence_shown"
    _SHELLMATE_TAB_CMD="$first"
    # what this command will do, drawn under the prompt (the daemon's answer, if it has one)
    _shellmate_show_consequence_async "$first"
    return
  fi

  # Nothing of ours to offer: Tab does what it always does.
  _SHELLMATE_TAB_STATE=""
  _SHELLMATE_TAB_CMD=""
  ble/widget/complete
}

# Bind hooks only when ble.sh is present. ble-bind takes the widget NAME without the
# `ble/widget/` prefix. The per-keystroke widget (ble/widget/shellmate-on-keystroke) is not
# bound: it ran a Python process on every key press.
if type blehook &>/dev/null; then
  ble-bind -f C-i 'shellmate-complete' 2>/dev/null || true       # Tab = C-i
  ble-bind -f RET 'shellmate-accept-line' 2>/dev/null || true    # Enter
  ble-bind -f C-m 'shellmate-accept-line' 2>/dev/null || true
  blehook PREEXEC+=ble/widget/shellmate-cancel-debounce
fi
