from __future__ import annotations

import re


def _infer_candidate_capabilities(
    text: str,
    asset_type: str,
    raw_caps: list[str] | None = None,
) -> dict[str, Any]:
    low = f"{text} {' '.join(raw_caps or [])}".lower()
    cap_set = {c.lower() for c in (raw_caps or [])}
    rigged = bool(cap_set & {"rigged", "skinned", "skeleton", "armature"}) or bool(
        re.search(r"\b(?:rigged|skinned|skeleton|armature|vrm|avatar)\b", low)
    )
    animated = bool(cap_set & {"animated", "animation", "animations", "mocap"}) or bool(
        re.search(r"\b(?:animated|animation|walk|idle|run|attack|clips?)\b", low)
    )
    is_creature = bool(re.search(r"\b(?:creature|monster|dragon|quadruped|wolf|spider|animal|beast|dino)\b", low))
    is_character = bool(re.search(r"\b(?:character|npc|humanoid|knight|adventurer|hero|soldier|villager|avatar|skeleton_warrior|anime)\b", low))
    humanoid = (rigged or is_character) and not is_creature and (
        "humanoid" in low or is_character or "vrm" in low or "biped" in low
    )
    modular_kit = bool(cap_set & {"modular", "kit", "tileset"}) or bool(
        re.search(r"\b(?:modular|kit|building[_\s-]?kit|dungeon|city[_\s-]?kit|village|castle[_\s-]?kit|wall[_\s-]?set)\b", low)
    )

    if asset_type in ("material", "hdri", "audio", "music", "sprite", "shader", "decal"):
        category = asset_type
    elif is_creature:
        category = "creature"
    elif is_character:
        category = "character"
    elif re.search(r"\b(?:building|house|castle|tower|wall|roof|city|village|tavern|architecture|bridge|dungeon)\b", low):
        category = "building"
    elif re.search(r"\b(?:tree|rock|cliff|terrain|forest|foliage|biome|environment|nature|landscape|road)\b", low):
        category = "environment"
    else:
        category = "prop"

    return {
        "category": category,
        "rigged": rigged,
        "animated": animated,
        "humanoid": humanoid,
        "modular_kit": modular_kit,
    }
