from __future__ import annotations

import csv
import re
from functools import cache
from pathlib import Path
from typing import Any

SOURCE = "https://x.com/ziwenxu_/status/2129076297951322265"
CATALOGUE = Path(__file__).resolve().parents[1] / "studio/game_knowledge.tsv"
AMBIGUOUS = frozenset({
    "flow", "juice", "streaming", "starvation", "emergence", "consistency",
    "obstruction", "sheen", "wetness", "transmission", "landmarks", "translation",
    "localization", "gi", "ao", "exposure", "heft", "telemetry", "liveness",
    "silhouette", "playtest", "pacing", "customization", "accessibility",
    "amortization", "reconciliation", "onboarding",
})
GAME_CONTEXT = frozenset({
    "game", "games", "gameplay", "player", "players", "multiplayer", "netcode",
    "gpu", "cpu", "frames", "fps", "shader", "rendering", "godot", "unity",
    "unreal", "platformer", "rpg", "roguelite", "controller", "playtesting",
})


def normalize(text: str) -> str:
    words = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    return re.sub(r"\bwi fi\b", "wifi", words).replace("colour", "color")


@cache
def catalogue() -> tuple[dict[str, Any], ...]:
    entries = []
    with CATALOGUE.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            roles = row["roles"].split()
            entries.append({
                **row,
                "roles": roles,
                "skills": [role.replace("_", "-") for role in roles],
                "genres": row["genres"].split(","),
                "aliases": row["aliases"].split(","),
                "symptoms": row["symptoms"].split(","),
                "source": SOURCE,
            })
    return tuple(entries)


@cache
def _signals() -> tuple[tuple[str, ...], ...]:
    return tuple(
        tuple(dict.fromkeys(normalize(text) for text in [item["term"], *item["aliases"], *item["symptoms"]]))
        for item in catalogue()
    )


def _context(words: set[str]) -> dict[str, str]:
    hints = {}
    if "platformer" in words and words & {"snappy", "forgiving", "responsive"}:
        hints.update({
            "Coyote time": "platformer timing",
            "Jump buffering": "platformer timing",
            "Acceleration curves": "platformer response",
            "Deceleration / friction curves": "platformer response",
        })
    if {"rubber", "banding"} <= words or "rubberbanding" in words:
        if words & {"online", "multiplayer", "ping", "network", "wifi"}:
            hints["Rubber-banding (network)"] = "network corrections"
        elif words & {"racing", "difficulty", "opponents"}:
            hints["Rubber-banding (difficulty)"] = "catch-up difficulty"
    connected = words & {"wifi", "multiplayer", "online", "network"}
    if connected and words & {"jittery", "unreliable", "laggy", "shaky", "unstable", "spotty"}:
        hints["Jitter buffer"] = "unstable connection"
        hints["Entity interpolation"] = "remote motion"
        hints["Client-side prediction"] = "local response"
    if words & {"feet", "foot", "boots"} and words & {"slide", "sliding", "skating", "slip", "floating", "drift"}:
        hints["Inverse kinematics (IK) / foot planting"] = "stance drift"
    if words & {"playable", "controllable"} and words & {"hero", "avatar", "character", "protagonist", "courier", "mascot", "creature", "npc"}:
        hints["Skinning / blend shapes"] = "player character"
    if words & {"jumps", "jump", "jumping"} and words & {"late", "ledge", "edge"}:
        hints["Coyote time"] = "jump near ledge"
    if words & {"jump", "jumps", "jumping"} and words & {"early", "ignored", "unresponsive", "ignores"}:
        hints["Jump buffering"] = "missed jump input"
    if "camera" in words and (words & {"nausea", "nauseous", "dizzy", "sickness"} or {"makes", "sick"} <= words):
        hints["Accessibility (remapping, subtitles, colour-blind modes, motion comfort)"] = "camera discomfort"
        hints["Camera damping / smoothing"] = "camera discomfort"
    if words & {"ui", "menu", "menus", "buttons"} and words & {"sluggish", "unresponsive", "laggy", "delayed"}:
        hints["Perceived latency"] = "slow interface response"
    if words & {"players", "opponents"} and words & {"teleport", "teleporting", "warp", "warping"} and (connected or "connection" in words):
        hints["Entity interpolation"] = "remote movement discontinuity"
        hints["Jitter buffer"] = "connection quality"
    if words & {"corner", "corners"} and words & {"stuck", "snag", "snags", "catch", "catches"} and words & {"jump", "platforms", "platform", "head"}:
        hints["Corner correction"] = "collision on platform corners"
    if len(words & {"run", "jump", "leap", "climb", "sprint", "vault", "crouch"}) >= 3:
        hints["Animation principles (anticipation, follow-through, overshoot)"] = "locomotion transitions"
        if words & {"hero", "character", "avatar", "player", "protagonist"}:
            hints["Skinning / blend shapes"] = "moving character"
    return hints


def recommendations(prompt: str) -> list[dict[str, Any]]:
    query = re.sub(r"\bjump cuts?\b", "edit", normalize(prompt))
    words = set(query.split())
    hints = _context(words)
    ranked = []
    padded = f" {query} "
    game_context = bool(words & GAME_CONTEXT)
    jumping = words & {"jump", "jumps", "jumping", "platformer"}
    for item, signals in zip(catalogue(), _signals(), strict=True):
        matched = max((
            signal for signal in signals
            if signal == query or (
                (signal not in AMBIGUOUS or game_context) and f" {signal} " in padded
            )
        ), key=len, default="")
        hint = hints.get(item["term"])
        if not matched and not hint:
            continue
        if matched in {"before landing", "after running off"} and matched != query and not jumping:
            continue
        genre = any(f" {name} " in padded for name in item["genres"])
        score = (matched == query, bool(matched), genre, len(matched))
        ranked.append((score, {**item, "matched": matched or hint}))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in ranked[:5]]


def markdown(items: list[dict[str, Any]]) -> list[str]:
    if not items:
        return []
    lines = ["", "## Gameplay and production guidance", ""]
    for item in items:
        lines.extend([
            f"- **{item['term']}** ({', '.join(item['skills'])}) — {item['guidance']}.",
            f"  Watch for {item['tradeoff']}. {item['test']}.",
        ])
    return lines
