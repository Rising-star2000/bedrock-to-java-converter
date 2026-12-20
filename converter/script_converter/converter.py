"""Static analyzer and translator for Bedrock @minecraft/server JS/TS scripts."""

from __future__ import annotations

import re
from typing import List

from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.models import ConversionIssue, JavaModIR, ScriptActionIR, ScriptHandlerIR


_EVENT_RE = re.compile(
    r"world\.(afterEvents|beforeEvents)\.([a-zA-Z0-9_]+)\.subscribe\s*\(",
)
_TIMER_RE = re.compile(
    r"system\.(runInterval|runTimeout)\s*\(",
)
_SEND_MSG_RE = re.compile(r"""\.sendMessage\s*\(\s*["'`]([^"'`]+)["'`]\s*\)""")
_RUN_CMD_RE = re.compile(r"""\.runCommand(?:Async)?\s*\(\s*["'`]([^"'`]+)["'`]\s*\)""")
_ADD_EFFECT_RE = re.compile(r"""\.addEffect\s*\(\s*["']([^"']+)["']\s*,\s*(\d+)""")
_PLAY_SOUND_RE = re.compile(r"""\.playSound\s*\(\s*["']([^"']+)["']""")

SUPPORTED_EVENTS = {
    "itemUse",
    "playerBreakBlock",
    "playerPlaceBlock",
    "entityHitEntity",
    "entityDie",
    "worldInitialize",
    "chatSend",
}


def _extract_balanced_block(text: str, start_paren_idx: int) -> str:
    depth = 0
    end = start_paren_idx
    for i in range(start_paren_idx, min(len(text), start_paren_idx + 2500)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    return text[max(0, start_paren_idx - 40) : end]


def _extract_actions(snippet: str) -> tuple[List[ScriptActionIR], bool]:
    actions: List[ScriptActionIR] = []
    has_untranslated = False

    for m in _SEND_MSG_RE.finditer(snippet):
        actions.append(ScriptActionIR(action_type="send_message", detail=m.group(1)))

    for m in _ADD_EFFECT_RE.finditer(snippet):
        effect_id = m.group(1).lower().replace("minecraft:", "")
        ticks = int(m.group(2))
        actions.append(
            ScriptActionIR(
                action_type="add_effect",
                detail=effect_id,
                params={"effect": effect_id, "duration_ticks": ticks},
            )
        )

    for m in _RUN_CMD_RE.finditer(snippet):
        actions.append(ScriptActionIR(action_type="run_command", detail=m.group(1)))

    for m in _PLAY_SOUND_RE.finditer(snippet):
        actions.append(ScriptActionIR(action_type="play_sound", detail=m.group(1)))

    # Complex JS constructs always require human review
    complex_tokens = ("fetch(", "await ", "setDynamicProperty", "getDynamicProperty", "setBlockType", "spawnEntity", "applyDamage", "FormData")
    if any(tok in snippet for tok in complex_tokens) or not actions:
        has_untranslated = True
        actions.append(
            ScriptActionIR(
                action_type="comment_todo",
                detail="Review original JavaScript logic and implement remaining game behavior.",
            )
        )

    return actions, has_untranslated


def convert_scripts(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Analyze Bedrock JS/TS scripts and generate typed ScriptHandlerIR hooks."""
    handler_idx = 0

    for script_asset in addon.scripts:
        try:
            content = script_asset.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        matched_any = False

        # 1. Event subscriptions
        for m in _EVENT_RE.finditer(content):
            matched_any = True
            timing = "before" if m.group(1) == "beforeEvents" else "after"
            event_name = m.group(2)
            snippet = _extract_balanced_block(content, m.end() - 1)
            actions, needs_review = _extract_actions(snippet)
            supported = event_name in SUPPORTED_EVENTS
            if not supported:
                needs_review = True
            reason = (
                f"Translated {event_name} hook; review complex JS body."
                if supported and needs_review
                else (
                    f"Translated {event_name} hook deterministically."
                    if supported
                    else f"Bedrock event '{event_name}' has no direct automatic mapping."
                )
            )
            handler_idx += 1
            mod_ir.script_handlers.append(
                ScriptHandlerIR(
                    id=f"handler_{handler_idx}_{event_name}",
                    source_file=script_asset.rel_path,
                    event_name=event_name,
                    timing=timing,  # type: ignore[arg-type]
                    actions=actions,
                    original_snippet=snippet.strip()[:800],
                    requires_review=needs_review,
                    reason=reason,
                )
            )

        # 2. Timers (system.runInterval / system.runTimeout)
        for m in _TIMER_RE.finditer(content):
            matched_any = True
            fn_name = m.group(1)
            timing = "interval" if fn_name == "runInterval" else "timeout"
            snippet = _extract_balanced_block(content, m.end() - 1)
            # Extract trailing interval tick number if present
            tick_match = re.search(r",\s*(\d+)\s*\)\s*;?\s*$", snippet)
            interval_ticks = int(tick_match.group(1)) if tick_match else 20
            actions, needs_review = _extract_actions(snippet)
            # Timers always benefit from review for state/performance safety
            needs_review = True
            handler_idx += 1
            mod_ir.script_handlers.append(
                ScriptHandlerIR(
                    id=f"handler_{handler_idx}_{fn_name}",
                    source_file=script_asset.rel_path,
                    event_name=fn_name,
                    timing=timing,  # type: ignore[arg-type]
                    interval_ticks=max(1, interval_ticks),
                    actions=actions,
                    original_snippet=snippet.strip()[:800],
                    requires_review=needs_review,
                    reason=f"Timer {fn_name} mapped to server tick counter ({interval_ticks} ticks); review body logic.",
                )
            )

        if not matched_any:
            handler_idx += 1
            mod_ir.script_handlers.append(
                ScriptHandlerIR(
                    id=f"handler_{handler_idx}_custom",
                    source_file=script_asset.rel_path,
                    event_name="unknown",
                    timing="after",
                    actions=[
                        ScriptActionIR(
                            action_type="comment_todo",
                            detail=f"Manual translation required for '{script_asset.rel_path}'.",
                        )
                    ],
                    original_snippet=content.strip()[:800],
                    requires_review=True,
                    reason="No recognized @minecraft/server event subscriptions found; manual review required.",
                )
            )

        mod_ir.issues.append(
            ConversionIssue(
                category="Scripts",
                feature_id=script_asset.rel_path,
                severity="warning",
                bedrock_component="@minecraft/server",
                message=f"Script '{script_asset.rel_path}' analyzed and reconstructed as Java event handler stubs; review required before production use.",
                suggestion="Inspect the generated ModScriptEvents.java file and verify translated actions match intended JS logic.",
            )
        )
