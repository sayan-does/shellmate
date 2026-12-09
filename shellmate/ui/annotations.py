"""Inline annotation formatting for autocomplete mode."""

from __future__ import annotations

from typing import Any, Dict, Optional

from shellmate.ui import colors

# Emoji mappings for risk levels (short inline / Unix terminals)
RISK_ICONS = {
    "SAFE": "✅",
    "LOW": "ℹ️",
    "MEDIUM": "⚠️",
    "HIGH": "🔥",
    "CRITICAL": "⛔",
}

# ASCII-safe risk icons (Windows PS 5.1 / constrained consoles)
RISK_ICONS_ASCII = {
    "SAFE": "[OK]",
    "LOW": "[i]",
    "MEDIUM": "[!]",
    "HIGH": "[!!]",
    "CRITICAL": "[X]",
}

SEVERITY_ICONS = {
    "blocking": "🔥",
    "warning": "⚠️",
    "info": "ℹ️",
}

SEVERITY_ICONS_ASCII = {
    "blocking": "[X]",
    "warning": "[!]",
    "info": "[i]",
}

# Environment badges (emoji form for short annotations)
ENV_BADGES = {
    "production": "🏭",
    "staging": "🧪",
    "ci": "🤖",
    "development": "💻",
}

# Text badges used in consequence / pipeline annotations (cross-platform)
ENV_TEXT_BADGES = {
    "production": "[PROD]",
    "staging": "[STAGE]",
    "development": "[DEV]",
    "ci": "[CI]",
}

# Time context badges
TIME_BADGES = {
    "business_hours": "⏰",
    "after_hours": "🌙",
}


def format_annotation(
    risk_analysis: Dict[str, Any],
    environment_context: Optional[Dict[str, Any]] = None,
    max_chars: int = 30,
    *,
    ascii_safe: bool = False,
) -> str:
    """
    Format risk analysis into a short inline annotation.

    Returns e.g. "🔥 rewrites history 🏭⏰" (truncated to max_chars).
    """
    severity = risk_analysis.get("severity") or risk_analysis.get("risk", "MEDIUM")
    reason = risk_analysis.get("reason", "")

    icons = RISK_ICONS_ASCII if ascii_safe else RISK_ICONS
    parts = [icons.get(severity, "[!]" if ascii_safe else "⚠️")]

    if reason:
        short_reason = reason[:20] if len(reason) > 20 else reason
        parts.append(short_reason)

    if environment_context:
        env_type = environment_context.get("type")
        if ascii_safe:
            if env_type in ENV_TEXT_BADGES:
                parts.append(ENV_TEXT_BADGES[env_type])
        elif env_type in ENV_BADGES:
            parts.append(ENV_BADGES[env_type])

        time_ctx = environment_context.get("time", {}) or {}
        if time_ctx:
            if time_ctx.get("is_business_hours"):
                parts.append("BH" if ascii_safe else TIME_BADGES["business_hours"])
            elif time_ctx.get("after_hours") or time_ctx.get("is_business_hours") is False:
                parts.append("AH" if ascii_safe else TIME_BADGES["after_hours"])

    annotation = " ".join(parts)
    return annotation[:max_chars]


def format_consequence_annotation(
    consequence: Dict[str, Any],
    env_context: Optional[Dict[str, Any]] = None,
    chain_patterns: Optional[Dict[str, Any]] = None,
    risk: str = "MEDIUM",
    *,
    ascii_safe: bool = False,
    color: bool = False,
) -> str:
    """Format annotation using structured consequence preview + badges."""
    env_context = env_context or {}
    chain_patterns = chain_patterns or {}

    severity = consequence.get("severity", "warning")
    icons = SEVERITY_ICONS_ASCII if ascii_safe else SEVERITY_ICONS
    icon = icons.get(severity)
    if not icon:
        risk_icons = RISK_ICONS_ASCII if ascii_safe else RISK_ICONS
        icon = risk_icons.get(risk, "[!]" if ascii_safe else "ℹ️")

    parts = [icon]

    env_type = env_context.get("type", "")
    if env_type in ENV_TEXT_BADGES:
        parts.append(ENV_TEXT_BADGES[env_type])

    if chain_patterns.get("broken", []):
        parts.append("[BROKEN]")
    elif chain_patterns.get("dangerous_escalations", []):
        parts.append("[ESCALATION]")

    what = consequence.get("what_happens", "") or ""
    if what:
        if len(what) > 50:
            what = what[:47] + "..."
        parts.append(what)

    if not consequence.get("reversible", True):
        parts.append("[IRREVERSIBLE]")

    if len(parts) <= 1:
        return ""
    text = " ".join(parts)
    # Consequence severity ("blocking"/"warning"/"info") or risk level both map
    # through SEVERITY_ROLE -> caution=red / warning=yellow / safe=green.
    return colors.by_severity(text, severity if severity in colors.SEVERITY_ROLE else risk) if color else text


def format_legacy_pipeline_annotation(
    risk_result: Dict[str, Any],
    env_context: Optional[Dict[str, Any]] = None,
    chain_patterns: Optional[Dict[str, Any]] = None,
    *,
    ascii_safe: bool = False,
    color: bool = False,
) -> str:
    """Format annotation from pipeline result without consequence_preview."""
    env_context = env_context or {}
    chain_patterns = chain_patterns or {}

    risk_analysis = risk_result.get("risk_analysis", {}) or {}
    msg = risk_analysis.get("reason", risk_result.get("message", "")) or ""
    risk = risk_result.get("risk", "MEDIUM")

    icons = RISK_ICONS_ASCII if ascii_safe else RISK_ICONS
    # Map HIGH->🔥 style: prefer risk-level icons; CRITICAL uses ⛔ in short form
    # Pipeline historically used 🔥 for CRITICAL — keep that for non-ascii.
    if not ascii_safe:
        pipeline_icons = {
            "CRITICAL": "🔥",
            "HIGH": "⚠️",
            "MEDIUM": "ℹ️",
            "LOW": "✓",
            "SAFE": "✓",
        }
        icon = pipeline_icons.get(risk, "ℹ️")
    else:
        icon = icons.get(risk, "[i]")

    parts = [icon]

    env_type = env_context.get("type", "")
    if env_type in ENV_TEXT_BADGES:
        parts.append(ENV_TEXT_BADGES[env_type])

    if chain_patterns.get("broken", []):
        parts.append("[BROKEN-WORKFLOW]")
    elif chain_patterns.get("dangerous_escalations", []):
        parts.append("[ESCALATION]")

    if msg:
        if len(msg) > 40:
            msg = msg[:37] + "..."
        parts.append(msg)

    if len(parts) <= 1:
        return ""
    text = " ".join(parts)
    return colors.by_severity(text, risk) if color else text


def format_pipeline_annotation(
    risk_result: Dict[str, Any],
    env_context: Optional[Dict[str, Any]] = None,
    chain_patterns: Optional[Dict[str, Any]] = None,
    *,
    ascii_safe: bool = False,
    color: bool = False,
) -> str:
    """Prefer consequence_preview; fall back to legacy pipeline formatting."""
    consequence = risk_result.get("consequence_preview") or {}
    if consequence.get("what_happens"):
        return format_consequence_annotation(
            consequence,
            env_context,
            chain_patterns,
            risk_result.get("risk", "MEDIUM"),
            ascii_safe=ascii_safe,
            color=color,
        )
    return format_legacy_pipeline_annotation(
        risk_result, env_context, chain_patterns, ascii_safe=ascii_safe, color=color
    )


def format_cached_annotation(
    cached_result: Dict[str, Any], *, ascii_safe: bool = False, color: bool = False
) -> str:
    """Format a simple annotation from a cache hit payload."""
    msg = cached_result.get("explanation", "") or ""
    risk = cached_result.get("risk", "MEDIUM")
    if ascii_safe:
        icon = RISK_ICONS_ASCII.get(risk, "[i]")
    else:
        icons = {
            "CRITICAL": "🔥",
            "HIGH": "⚠️",
            "MEDIUM": "ℹ️",
            "LOW": "✓",
            "SAFE": "✓",
        }
        icon = icons.get(risk, "ℹ️")

    if len(msg) > 50:
        msg = msg[:47] + "..."
    if not msg:
        return ""
    text = f"{icon} {msg}"
    return colors.by_severity(text, risk) if color else text


# --------------------------------------------------------------------------------------
# One preview format for every surface (see docs/TUI_REDESIGN.md section 4b):
#
#   [STOP] <what happens>
#          Why: <why it matters>
#          Try: <a safer command>
#          Press Enter again only if you are sure.      (only when confirm=True)
#
# Safe commands produce NOTHING. Plain ASCII. Wraps to the terminal width. The layout is
# computed HERE, once; adapters only print each line in its colour role:
# caution=red (stop), warning=yellow (careful), dim=Why, suggestion=green (Try).
# --------------------------------------------------------------------------------------

_STOP = {"CRITICAL", "HIGH", "BLOCKING"}
_QUIET = {"SAFE", "LOW", "INFO"}
_NARROW = 60  # below this many columns the Why line is dropped
CONFIRM_TEXT = "Press Enter again only if you are sure."


def format_preview_lines(
    severity: Optional[str],
    what: str,
    why: str = "",
    try_: str = "",
    *,
    width: int = 80,
    confirm: bool = False,
) -> list:
    """Return [{"text": str, "role": str}, ...]; [] when there is nothing to say."""
    import textwrap

    sev = str(severity or "").strip().upper()
    what = (what or "").strip()
    if sev in _QUIET or not what:
        return []

    stop = sev in _STOP
    label = "[STOP]" if stop else "[CAREFUL]"
    role = "caution" if stop else "warning"
    pad = " " * (len(label) + 1)
    width = max(int(width or 80), 30)
    wrap_kw = dict(width=width, break_long_words=False, break_on_hyphens=False)

    out = [
        {"text": line, "role": role}
        for line in textwrap.wrap(what, initial_indent=f"{label} ", subsequent_indent=pad, **wrap_kw)
    ]

    def section(tag: str, text: str, r: str):
        text = (text or "").strip()
        if not text:
            return
        for line in textwrap.wrap(
            text, initial_indent=f"{pad}{tag}: ", subsequent_indent=pad + " " * (len(tag) + 2), **wrap_kw
        ):
            out.append({"text": line, "role": r})

    if width >= _NARROW:
        section("Why", why, "dim")
    section("Try", try_, "suggestion")
    if confirm:
        for line in textwrap.wrap(CONFIRM_TEXT, initial_indent=pad, subsequent_indent=pad, **wrap_kw):
            out.append({"text": line, "role": "caution"})
    return out


def format_preview(
    severity: Optional[str],
    what: str,
    why: str = "",
    try_: str = "",
    *,
    width: int = 80,
    color: bool = False,
    confirm: bool = False,
) -> str:
    """The preview as one string (colour optional). "" when there is nothing to say."""
    lines = format_preview_lines(severity, what, why, try_, width=width, confirm=confirm)
    return chr(10).join(colors.colorize(l["text"], l["role"]) if color else l["text"] for l in lines)


def _ascii(text: str) -> str:
    """Printable ASCII only (a Windows console on an OEM code page prints other characters as `?`)."""
    import re

    text = (text or "").replace("–", "-").replace("—", "-").replace("‘", "'").replace("’", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = re.sub(r"[^\x20-\x7e\n]", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def format_answer_lines(question: str, answer: str, *, width: int = 80) -> list:
    """Layout for the answer to a `[?question]`: `Q:` (grey) then the wrapped `A:` text.

    Returns [{"text", "role"}, ...]; [] when there is no answer. Not a warning: no [STOP]
    label and no confirm line."""
    import textwrap

    answer = _ascii(answer)
    if not answer:
        return []
    question = _ascii(question) or "your question"
    width = max(int(width or 80), 30)
    kw = dict(width=width, break_long_words=False, break_on_hyphens=False)
    out = [
        {"text": line, "role": "dim"}
        for line in textwrap.wrap(question, initial_indent="Q: ", subsequent_indent="   ", **kw)
    ]
    for para in answer.split("\n"):
        para = para.strip()
        if not para:
            continue
        first = not any(l["role"] == "answer" for l in out)
        out += [
            {"text": line, "role": "answer"}
            for line in textwrap.wrap(para, initial_indent="A: " if first else "   ", subsequent_indent="   ", **kw)
        ]
    return out


def format_no_answer_lines(reason: str, hint: str = "", *, width: int = 80) -> list:
    """When a question cannot be answered: what is missing and the one command that fixes it."""
    import textwrap

    width = max(int(width or 80), 30)
    kw = dict(width=width, break_long_words=False, break_on_hyphens=False)
    out = [{"text": line, "role": "warning"} for line in textwrap.wrap(_ascii(reason), subsequent_indent="  ", **kw)]
    if hint:
        out += [{"text": line, "role": "dim"} for line in textwrap.wrap(f"Try: {_ascii(hint)}", **kw)]
    return out
