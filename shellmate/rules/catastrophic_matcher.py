import os
import re
import sys

if __name__ == "__main__":
    # The shell adapters run this file BY PATH. Make `shellmate` resolve to the package this
    # file belongs to, never to a different (older) copy installed in site-packages (B17).
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import yaml
from shellmate.parser.command_parser import parse_command

CATASTROPHIC_FILE = os.path.join(os.path.dirname(__file__), "catastrophic.yaml")

# In-memory cache — YAML reload every keystroke blew past the <5–10ms budget (~11ms P99).
# Do NOT call getmtime on every match: on WSL /mnt/* mounts that alone can be 5–8ms.
_CACHED_RULES = None


def load_catastrophic_rules(force_reload: bool = False):
    """Load instant-match catastrophic rules (no API dependency).

    Rules are cached in-process. Pass force_reload=True after editing YAML.
    """
    global _CACHED_RULES

    if not force_reload and _CACHED_RULES is not None:
        return _CACHED_RULES

    if not os.path.exists(CATASTROPHIC_FILE):
        _CACHED_RULES = []
        return []

    with open(CATASTROPHIC_FILE, "r", encoding="utf-8") as f:
        rules = yaml.safe_load(f) or []
    _CACHED_RULES = [r for r in rules if r.get("instant")]
    return _CACHED_RULES


def _hit(rule):
    return {
        "matched": True,
        "rule_id": rule["id"],
        "category": rule["category"],
        "severity": rule["severity"],
        "message": rule["message"],
        "why": rule.get("why", ""),
        "try": rule.get("try", ""),
        "confirm_required": rule.get("confirm_required", True),
    }


def _flag_word_present(flag, command_string):
    """True when `flag` appears as a whole word (not inside a longer flag like --force-with-lease)."""
    return re.search(r"(?<![^\s])" + re.escape(flag) + r"(?=\s|=|$)", command_string) is not None


_SEGMENT_SPLIT = re.compile(r"\s*(?:;|&&|\|\||\|)\s*")
# sudo/doas options that take a value: `sudo -u alice rm -rf /`
_WRAPPER_OPTIONS_WITH_VALUE = {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U"}


def _strip_wrappers(segment):
    """`sudo -E rm -rf /` is `rm -rf /` with more privilege: judge the command, not the wrapper."""
    tokens = segment.strip().split()
    while tokens and tokens[0].lower() in ("sudo", "doas"):
        tokens.pop(0)
        while tokens and tokens[0].startswith("-"):
            option = tokens.pop(0)
            if option in _WRAPPER_OPTIONS_WITH_VALUE and tokens:
                tokens.pop(0)
    return " ".join(tokens)


def match_catastrophic(command_string):
    """
    Instant match against catastrophic commands.
    Returns: {"matched": bool, "rule": dict, "message": str}

    Two kinds of rule: `regex` rules (PowerShell, cmd.exe, disk tools) are matched against each
    command of the line as written, because the POSIX parser cannot read Windows paths (shlex
    turns C:\\Users into C:Users); the others go through the command parser.
    """
    rules = load_catastrophic_rules()
    command = command_string or ""
    segments = [s for s in _SEGMENT_SPLIT.split(command) if s.strip()] or [command]

    for seg in segments:
        text = _strip_wrappers(seg)
        for rule in rules:
            if rule.get("regex") and re.search(rule["regex"], text, re.IGNORECASE):
                return _hit(rule)

    # the line as typed, then with sudo/doas removed
    candidates = [command]
    for stripped in (_strip_wrappers(command), *(_strip_wrappers(s) for s in segments)):
        if stripped and stripped not in candidates:
            candidates.append(stripped)

    for candidate in candidates:
        parsed = parse_command(candidate)
        for rule in rules:
            if rule.get("regex"):
                continue
            # Handle both single commands and pipelines
            if isinstance(parsed, dict) and parsed.get("pipeline"):
                # For pipelines, check all segments
                for segment_type, segment_data in parsed.get("segments", []):
                    if segment_type == "command" and _match_rule(segment_data, candidate, rule):
                        return _hit(rule)
            elif _match_rule(parsed, candidate, rule):
                return _hit(rule)

    return {"matched": False}

def _match_rule(parsed, command_string, rule):
    """Match single rule using existing engine logic"""
    if isinstance(parsed, dict):
        cmd_program = parsed.get("program")
    else:
        import shlex
        try:
            tokens = shlex.split(str(command_string))
            cmd_program = tokens[0] if tokens else None
        except ValueError:
            return False
    
    # Check program match (handle variants like mkfs.ext4 matching mkfs)
    rule_program = rule.get("program")
    if cmd_program != rule_program:
        # Try prefix match for programs like mkfs.ext4
        if not (cmd_program and cmd_program.startswith(rule_program + ".")):
            return False
    
    # Check subcommand (for git push, git reset, docker rm, etc.)
    expected_subcommand = rule.get("subcommand")
    if expected_subcommand:
        if isinstance(parsed, dict):
            actual_subcommand = parsed.get("subcommand")
            if actual_subcommand != expected_subcommand:
                return False
        else:
            import shlex
            try:
                tokens = shlex.split(command_string)
                if len(tokens) < 2 or tokens[1] != expected_subcommand:
                    return False
            except ValueError:
                return False
    
    # Check flags
    expected_flags = rule.get("flags", [])
    if expected_flags:
        cmd_flags = parsed.get("flags", []) if isinstance(parsed, dict) else []
        flag_values = {f["flag"] for f in cmd_flags} if cmd_flags else set()
        
        # The short flags of the whole command together: `rm -r -f /` means the same as `rm -rf /`.
        all_letters = set()
        for actual_flag in flag_values:
            if actual_flag.startswith("-") and not actual_flag.startswith("--"):
                all_letters |= set(actual_flag.lstrip("-"))

        found_flag = False
        for expected_flag in expected_flags:
            # Direct match, or the flag as a WHOLE word. (A substring test made `--force` match inside
            # `--force-with-lease`, the safe command ShellMate itself recommends.)
            if expected_flag in flag_values or _flag_word_present(expected_flag, command_string):
                found_flag = True
                break
            # Combined short flags (e.g. "-rf" is "-r" and "-f")
            if expected_flag.startswith("-") and not expected_flag.startswith("--"):
                if set(expected_flag.lstrip("-")).issubset(all_letters):
                    found_flag = True
                    break

        if not found_flag:
            return False
    
    # Check arguments
    expected_args = rule.get("arguments", [])
    if expected_args:
        cmd_args = parsed.get("arguments", []) if isinstance(parsed, dict) else []
        arg_str = " ".join(cmd_args) if cmd_args else ""
        
        # Try matching against arguments first, then full command (for pipes)
        found_arg = False
        for pat in expected_args:
            # Try matching individual arguments for patterns like ^/$
            if arg_str and re.search(pat, arg_str):
                found_arg = True
                break
            # Also check each argument individually
            for arg in cmd_args:
                if re.search(pat, arg):
                    found_arg = True
                    break
            if found_arg:
                break
            # Fallback: check full command string for patterns like pipes
            if re.search(pat, command_string):
                found_arg = True
                break
        
        if not found_arg:
            return False
    
    return True


if __name__ == "__main__":
    import json
    import sys

    args = sys.argv[1:]
    width = 80
    if "--width" in args:
        i = args.index("--width")
        try:
            width = int(args[i + 1])
        except (IndexError, ValueError):
            pass
        del args[i:i + 2]
    cmd = args[0] if args else ""
    result = match_catastrophic(cmd)
    if result.get("matched"):
        # The adapter only prints these; the layout is computed once, in Python.
        from shellmate.ui.annotations import format_preview_lines

        result["preview_lines"] = format_preview_lines(
            result.get("severity"), result.get("message", ""), result.get("why", ""),
            result.get("try", ""), width=width, confirm=bool(result.get("confirm_required", True)),
        )
    print(json.dumps(result))
