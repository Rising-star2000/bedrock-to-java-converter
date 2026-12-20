"""Extensible AI-assisted translation module with deterministic fallback & validation gate."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Tuple

from converter.models import ConversionIssue, JavaModIR


# Offline heuristic pattern library for common unsupported Bedrock components/APIs.
_OFFLINE_PATTERNS: Dict[str, Tuple[str, str]] = {
    "minecraft:rideable": (
        "Extend AbstractHorse or implement PlayerRideableJumping with custom positionRider() offsets.",
        "public boolean isPushable() { return true; }\n@Override\npublic InteractionResult mobInteract(Player p, InteractionHand h) {\n    if (!this.level().isClientSide) { p.startRiding(this); }\n    return InteractionResult.sidedSuccess(this.level().isClientSide);\n}",
    ),
    "minecraft:tameable": (
        "Extend TamableAnimal and override isFood(ItemStack) and mobInteract() for taming logic.",
        "// Extend TamableAnimal instead of PathfinderMob\n// Call this.tame(player) when fed the taming item.",
    ),
    "minecraft:boss": (
        "Attach a ServerBossEvent field and update progress in customServerAiStep().",
        "private final ServerBossEvent bossEvent = new ServerBossEvent(\n    this.getDisplayName(), BossEvent.BossBarColor.RED, BossEvent.BossBarOverlay.PROGRESS);",
    ),
    "minecraft:shooter": (
        "Implement RangedAttackMob and register RangedAttackGoal(this, 1.0D, 40, 15.0F).",
        "// Implement net.minecraft.world.entity.monster.RangedAttackMob\n// Override performRangedAttack(LivingEntity target, float pullProgress).",
    ),
    "minecraft:behavior.ranged_attack": (
        "Add RangedAttackGoal inside registerGoals() after implementing RangedAttackMob.",
        "// this.goalSelector.addGoal(2, new RangedAttackGoal(this, 1.0D, 20, 15.0F));",
    ),
    "minecraft:custom_components": (
        "Translate custom Bedrock script components into Java Block/Item subclass overrides.",
        "// Override useWithoutItem(...) on Block or use(...) on Item.",
    ),
    "bedrock_json_ui": (
        "Rebuild custom screens using Minecraft Screen / AbstractContainerScreen and GuiGraphics.",
        "// Extend net.minecraft.client.gui.screens.Screen and override render(GuiGraphics g, int mx, int my, float pt).",
    ),
    "@minecraft/server": (
        "Verify generated event callbacks inside ModScriptEvents.java match your JS event filters.",
        "// Wire additional server events using Fabric API ServerTickEvents / NeoForge & Forge event buses.",
    ),
    "animation_controller": (
        "Wire animation state transitions using AnimationState fields or GeckoLib AnimationController.",
        "// Use GeckoLib's AnimatableInstanceCache + registerControllers(...) with the exported .geo.json & .animation.json.",
    ),
}


def validate_java_snippet(snippet: str) -> bool:
    """Basic structural gate ensuring suggested Java snippets have balanced braces/parens."""
    if not snippet or not snippet.strip():
        return False
    braces = 0
    parens = 0
    in_str = False
    esc = False
    for ch in snippet:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
        elif ch == "(":
            parens += 1
        elif ch == ")":
            parens -= 1
        if braces < 0 or parens < 0:
            return False
    return braces == 0 and parens == 0 and not in_str


class AIAssistantTranslator:
    """Enriches unsupported/partial conversion issues with validated Java suggestions.

    Uses offline heuristic templates by default. When enabled=True AND an API key
    is configured (`OPENAI_API_KEY` or `GEMINI_API_KEY`), optionally queries the LLM
    REST API using only Python's standard library (zero extra SDK dependencies).
    """

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
        self.gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    def _call_optional_llm(self, issue: ConversionIssue, loader: str, mc_version: str) -> str:
        prompt = (
            f"Suggest a concise, compilable Java snippet for Minecraft {mc_version} ({loader}, Official Mojang Mappings) "
            f"to replace Bedrock feature '{issue.bedrock_component or issue.category}': {issue.message}. "
            "Return only Java code, no markdown fences."
        )
        if self.openai_key:
            url = "https://api.openai.com/v1/chat/completions"
            payload: Dict[str, Any] = {
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 300,
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.openai_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    text = body["choices"][0]["message"]["content"].strip()
                    return re.sub(r"^```(?:java)?\s*|\s*```$", "", text).strip()
            except (urllib.error.URLError, KeyError, IndexError, TimeoutError, ValueError):
                return ""
        if self.gemini_key:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={self.gemini_key}"
            )
            payload = {"contents": [{"parts": [{"text": prompt}]}]}
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
                    return re.sub(r"^```(?:java)?\s*|\s*```$", "", text).strip()
            except (urllib.error.URLError, KeyError, IndexError, TimeoutError, ValueError):
                return ""
        return ""

    def enrich_issues(self, mod_ir: JavaModIR) -> int:
        """Attach validated suggestions/snippets to unresolved ConversionIssues."""
        if not self.enabled:
            return 0
        enriched = 0
        for issue in mod_ir.issues:
            if issue.severity == "info":
                continue
            key = issue.bedrock_component
            if key in _OFFLINE_PATTERNS:
                suggestion, snippet = _OFFLINE_PATTERNS[key]
                if not issue.suggestion:
                    issue.suggestion = suggestion
                if validate_java_snippet(snippet):
                    issue.ai_snippet = snippet
                    enriched += 1
                continue

            if self.openai_key or self.gemini_key:
                llm_code = self._call_optional_llm(issue, mod_ir.loader, mod_ir.mc_version)
                if llm_code and validate_java_snippet(llm_code):
                    issue.ai_snippet = llm_code
                    enriched += 1
        return enriched
