from __future__ import annotations

import math
from pathlib import Path
from typing import Any


def audit_cube_lut(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"path": str(path), "format": "cube_lut", "valid": False, "errors": [f"LUT file not found: {path}"], "warnings": [], "metrics": {}}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return {"path": str(path), "format": "cube_lut", "valid": False, "errors": [f"Failed to read LUT file: {exc}"], "warnings": [], "metrics": {}}

    title: str | None = None
    lut_size: int | None = None
    domain_min: list[float] = [0.0, 0.0, 0.0]
    domain_max: list[float] = [1.0, 1.0, 1.0]
    triplets: list[tuple[float, float, float]] = []
    bad_value_lines = 0
    out_of_domain_count = 0

    for line_no, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("TITLE"):
            title = line[5:].strip().strip('"')
            continue
        if upper.startswith("LUT_1D_SIZE"):
            errors.append(f"Line {line_no}: LUT_1D_SIZE is unsupported; require 3D LUT (LUT_3D_SIZE 2..65)")
            continue
        if upper.startswith("LUT_3D_SIZE"):
            if lut_size is not None:
                errors.append(f"Line {line_no}: duplicate LUT_3D_SIZE directive")
                continue
            parts = line.split()
            if len(parts) != 2 or parts[0].upper() != "LUT_3D_SIZE":
                errors.append(f"Line {line_no}: malformed LUT_3D_SIZE directive '{line}'")
                continue
            try:
                lut_size = int(parts[1])
            except ValueError:
                errors.append(f"Line {line_no}: non-integer LUT_3D_SIZE '{parts[1]}'")
                continue
            if not (2 <= lut_size <= 65):
                errors.append(f"Line {line_no}: LUT_3D_SIZE={lut_size} outside valid range [2..65]")
            continue
        if upper.startswith(("DOMAIN_MIN", "DOMAIN_MAX")):
            keyword = "DOMAIN_MIN" if upper.startswith("DOMAIN_MIN") else "DOMAIN_MAX"
            parts = line.split()
            if len(parts) != 4:
                errors.append(f"Line {line_no}: {keyword} requires exactly 3 floats (got '{line}')")
                continue
            try:
                vals = [float(p) for p in parts[1:4]]
            except ValueError:
                errors.append(f"Line {line_no}: non-numeric {keyword} values in '{line}'")
                continue
            if not all(math.isfinite(v) for v in vals):
                errors.append(f"Line {line_no}: non-finite {keyword} value in '{line}'")
                continue
            if keyword == "DOMAIN_MIN":
                domain_min = vals
            else:
                domain_max = vals
            continue

        parts = line.split()
        if len(parts) != 3:
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: expected 3 RGB floats, got '{line}'")
            continue
        try:
            r, g, b = float(parts[0]), float(parts[1]), float(parts[2])
        except ValueError:
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: invalid float token in '{line}'")
            continue
        if not (math.isfinite(r) and math.isfinite(g) and math.isfinite(b)):
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: non-finite NaN/Inf RGB triplet '{line}'")
            continue
        triplets.append((r, g, b))

    if bad_value_lines > 5:
        errors.append(f"... plus {bad_value_lines - 5} additional malformed/non-finite LUT data lines")

    for ch_idx, ch_name in enumerate(("R", "G", "B")):
        if domain_min[ch_idx] >= domain_max[ch_idx]:
            errors.append(
                f"Invalid LUT domain on {ch_name}: DOMAIN_MIN ({domain_min[ch_idx]}) >= DOMAIN_MAX ({domain_max[ch_idx]})"
            )

    if not any("Invalid LUT domain" in e for e in errors):
        for r, g, b in triplets:
            if (
                r < domain_min[0] or r > domain_max[0]
                or g < domain_min[1] or g > domain_max[1]
                or b < domain_min[2] or b > domain_max[2]
            ):
                out_of_domain_count += 1
        if out_of_domain_count > 0:
            errors.append(
                f"{out_of_domain_count} LUT RGB triplets fall outside DOMAIN_MIN {domain_min} .. DOMAIN_MAX {domain_max}"
            )

    expected_entries: int | None = None
    if lut_size is None:
        errors.append("Missing required LUT_3D_SIZE directive")
    elif 2 <= lut_size <= 65:
        expected_entries = lut_size ** 3
        if len(triplets) != expected_entries:
            errors.append(
                f"LUT entry count mismatch: expected {expected_entries} ({lut_size}^3) triplets, got {len(triplets)}"
            )

    return {
        "path": str(path),
        "format": "cube_lut",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "title": title,
            "lut_3d_size": lut_size,
            "expected_entries": expected_entries,
            "actual_entries": len(triplets),
            "out_of_domain_entries": out_of_domain_count,
            "domain_min": domain_min,
            "domain_max": domain_max,
        },
    }
