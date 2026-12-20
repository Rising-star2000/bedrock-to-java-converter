"""Bedrock entity and animation controller converter to Java AnimationIR + GeckoLib JSON."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from converter.bedrock_parser.pack_loader import BedrockAddon
from converter.models import (
    AnimationBoneChannelIR,
    AnimationControllerIR,
    AnimationIR,
    ConversionIssue,
    JavaModIR,
)


_MOLANG_REPLACEMENTS = [
    (r"math\.sin\s*\(([^)]+)\)", r"Math.sin(Math.toRadians(\1))"),
    (r"math\.cos\s*\(([^)]+)\)", r"Math.cos(Math.toRadians(\1))"),
    (r"math\.abs\s*\(([^)]+)\)", r"Math.abs(\1)"),
    (r"query\.anim_time", "animTime"),
    (r"q\.anim_time", "animTime"),
    (r"query\.modified_distance_moved", "limbSwing"),
    (r"q\.modified_distance_moved", "limbSwing"),
    (r"query\.modified_move_speed", "limbSwingAmount"),
    (r"q\.modified_move_speed", "limbSwingAmount"),
    (r"query\.is_moving", "(limbSwingAmount > 0.01F ? 1.0F : 0.0F)"),
    (r"q\.is_moving", "(limbSwingAmount > 0.01F ? 1.0F : 0.0F)"),
    (r"query\.life_time", "ageInTicks * 0.05F"),
    (r"q\.life_time", "ageInTicks * 0.05F"),
]

_SAFE_JAVA_EXPR = re.compile(r"^[0-9a-zA-Z_+\-*/().\s?:<>!=,F]+$")


def translate_molang_expr(expr: str) -> Tuple[Optional[str], bool]:
    """Deterministically translate a subset of Molang math expressions to Java."""
    raw = str(expr).strip()
    if not raw:
        return None, False

    # Pure numeric literal
    try:
        val = float(raw)
        return f"{val:.4f}F", True
    except ValueError:
        pass

    # Complex Molang features that require manual review
    if any(tok in raw for tok in ("variable.", "v.", "temp.", "t.", "query.variant", "query.target_", "query.property")):
        return None, False

    translated = raw
    for pattern, repl in _MOLANG_REPLACEMENTS:
        translated = re.sub(pattern, repl, translated, flags=re.IGNORECASE)

    if re.search(r"\b(?:query|q|math|c)\.", translated):
        return None, False

    if not _SAFE_JAVA_EXPR.match(translated):
        return None, False

    return f"(float) ({translated})", True


def _parse_channel_value(
    bone_name: str,
    channel: str,
    value: Any,
) -> AnimationBoneChannelIR:
    # Static array [x, y, z] (numbers or Molang strings)
    if isinstance(value, list) and len(value) >= 3:
        java_parts: List[str] = []
        all_ok = True
        for comp in value[:3]:
            if isinstance(comp, (int, float)):
                java_parts.append(f"{float(comp):.4f}F")
            else:
                j_expr, ok = translate_molang_expr(str(comp))
                if ok and j_expr:
                    java_parts.append(j_expr)
                else:
                    java_parts.append("0.0F")
                    all_ok = False
        return AnimationBoneChannelIR(
            bone_name=bone_name,
            channel=channel,  # type: ignore[arg-type]
            keyframes=[(0.0, list(value[:3]))],
            molang_expr=str(value[:3]) if not all_ok else None,
            java_expr=(java_parts[0], java_parts[1], java_parts[2]),
            is_fully_translated=all_ok,
        )

    # Single scalar/string Molang expression
    if isinstance(value, (int, float)):
        v = f"{float(value):.4f}F"
        return AnimationBoneChannelIR(
            bone_name=bone_name,
            channel=channel,  # type: ignore[arg-type]
            keyframes=[(0.0, [value, value, value])],
            java_expr=(v, v, v),
            is_fully_translated=True,
        )

    if isinstance(value, str):
        j_expr, ok = translate_molang_expr(value)
        if ok and j_expr:
            return AnimationBoneChannelIR(
                bone_name=bone_name,
                channel=channel,  # type: ignore[arg-type]
                molang_expr=value,
                java_expr=(j_expr, j_expr, j_expr),
                is_fully_translated=True,
            )
        return AnimationBoneChannelIR(
            bone_name=bone_name,
            channel=channel,  # type: ignore[arg-type]
            molang_expr=value,
            is_fully_translated=False,
        )

    # Keyframe map {"0.0": [x,y,z], "0.5": [x,y,z]}
    if isinstance(value, dict):
        keyframes: List[tuple[float, list[Any]]] = []
        all_ok = True
        for ts_str, kf_val in value.items():
            try:
                ts = float(ts_str)
            except ValueError:
                all_ok = False
                continue
            if isinstance(kf_val, list) and len(kf_val) >= 3:
                keyframes.append((ts, list(kf_val[:3])))
            elif isinstance(kf_val, dict) and isinstance(kf_val.get("post"), list):
                keyframes.append((ts, list(kf_val["post"][:3])))
            else:
                all_ok = False
        keyframes.sort(key=lambda pair: pair[0])
        # Build simple linear/sinusoidal summary preview from first/last keyframe
        java_expr = None
        if keyframes and all(isinstance(c, (int, float)) for c in keyframes[0][1]):
            c0 = keyframes[0][1]
            java_expr = (f"{float(c0[0]):.4f}F", f"{float(c0[1]):.4f}F", f"{float(c0[2]):.4f}F")
        return AnimationBoneChannelIR(
            bone_name=bone_name,
            channel=channel,  # type: ignore[arg-type]
            keyframes=keyframes,
            java_expr=java_expr,
            is_fully_translated=all_ok and len(keyframes) > 0,
        )

    return AnimationBoneChannelIR(
        bone_name=bone_name,
        channel=channel,  # type: ignore[arg-type]
        is_fully_translated=False,
        molang_expr=str(value),
    )


def convert_animations(addon: BedrockAddon, mod_ir: JavaModIR) -> None:
    """Parse Bedrock animations and animation controllers into AnimationIR + GeckoLib JSON."""
    for anim_asset in addon.animations:
        data = anim_asset.data if isinstance(anim_asset.data, dict) else {}
        anims = data.get("animations") or {}
        if not isinstance(anims, dict):
            continue

        for anim_id, anim_body in anims.items():
            if not isinstance(anim_body, dict):
                continue
            short_name = anim_id.split(".")[-1]
            raw_loop = anim_body.get("loop", False)
            loop = raw_loop is True
            hold = str(raw_loop).lower() == "hold_on_last_frame"
            length = float(anim_body.get("animation_length") or 1.0)
            channels: List[AnimationBoneChannelIR] = []
            notes: List[str] = []
            requires_review = False

            bones = anim_body.get("bones") or {}
            if isinstance(bones, dict):
                for bone_name, bone_data in bones.items():
                    if not isinstance(bone_data, dict):
                        continue
                    for ch_name in ("rotation", "position", "scale"):
                        if ch_name not in bone_data:
                            continue
                        ch_ir = _parse_channel_value(bone_name, ch_name, bone_data[ch_name])
                        channels.append(ch_ir)
                        if not ch_ir.is_fully_translated:
                            requires_review = True
                            notes.append(
                                f"Bone '{bone_name}' channel '{ch_name}' contains complex Molang/keyframes ({ch_ir.molang_expr or 'multi-curve'})."
                            )

            if hold:
                notes.append("hold_on_last_frame requires AnimationState clamp logic.")
                requires_review = True

            anim_ir = AnimationIR(
                identifier=anim_id,
                short_name=short_name,
                loop=loop,
                hold_on_last_frame=hold,
                length=length,
                bone_channels=channels,
                requires_review=requires_review,
                notes=notes,
                raw=anim_body,
            )
            mod_ir.animations.append(anim_ir)

            # Build GeckoLib-compatible animation export entry
            gk_key = f"{anim_asset.path.stem}.animation.json"
            if gk_key not in mod_ir.geckolib_files:
                mod_ir.geckolib_files[gk_key] = {"format_version": "1.8.0", "animations": {}}
            mod_ir.geckolib_files[gk_key]["animations"][anim_id] = anim_body

            if requires_review:
                mod_ir.issues.append(
                    ConversionIssue(
                        category="Animations",
                        feature_id=anim_id,
                        severity="warning",
                        bedrock_component="animation",
                        message=f"Animation '{anim_id}' partially converted to Java setupAnim(); GeckoLib JSON exported for full fidelity.",
                        suggestion="; ".join(notes[:3]) or "Verify bone transforms or enable GeckoLib runtime dependency.",
                    )
                )

    for ac_asset in addon.animation_controllers:
        data = ac_asset.data if isinstance(ac_asset.data, dict) else {}
        ctrls = data.get("animation_controllers") or {}
        if not isinstance(ctrls, dict):
            continue
        for ac_id, ac_body in ctrls.items():
            if not isinstance(ac_body, dict):
                continue
            states = ac_body.get("states") or {}
            initial_state = str(ac_body.get("initial_state") or "default")
            notes = [
                f"Controller has {len(states)} state(s) starting at '{initial_state}'.",
                "Conditional Molang transitions require manual state-machine wiring in Java or GeckoLib.",
            ]
            mod_ir.animation_controllers.append(
                AnimationControllerIR(
                    identifier=ac_id,
                    initial_state=initial_state,
                    states=states if isinstance(states, dict) else {},
                    requires_review=True,
                    notes=notes,
                )
            )
            mod_ir.issues.append(
                ConversionIssue(
                    category="Animations",
                    feature_id=ac_id,
                    severity="warning",
                    bedrock_component="animation_controller",
                    message=f"Animation controller '{ac_id}' requires manual review for transition predicates.",
                    suggestion="Use the exported GeckoLib animation JSON or map state conditions inside Entity.tick() / setupAnim().",
                )
            )
