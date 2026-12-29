from __future__ import annotations


def _normalize_regions(raw_regions: str | list[str]) -> list[str]:
    if isinstance(raw_regions, str):
        items = [part.strip().upper().replace(" ", "_") for part in raw_regions.split(",") if part.strip()]
    else:
        items = [str(part).strip().upper().replace(" ", "_") for part in raw_regions if str(part).strip()]
    normalized: list[str] = []
    alias_map = {
        "WORLDWIDE": ["US", "EU", "UK", "JP", "KR"],
        "GLOBAL": ["US", "EU", "UK", "JP", "KR"],
        "EUROPE": ["EU"],
        "UNITED_KINGDOM": ["UK"],
        "GB": ["UK"],
        "SOUTH_KOREA": ["KR"],
        "KOREA": ["KR"],
    }
    for item in items:
        for mapped in alias_map.get(item, [item]):
            if mapped not in normalized:
                normalized.append(mapped)
    return normalized or ["US", "EU", "UK", "JP", "KR"]
