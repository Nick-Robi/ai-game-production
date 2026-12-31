from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
import math


def quantize_coords(vertices: Sequence[Sequence[float]], step: float = 1e-5) -> list[tuple[float, float, float]]:
    if not math.isfinite(step) or step <= 0.0:
        raise ValueError(f"Quantization step must be finite and > 0, got {step!r}")
    spacing = Decimal(str(float(step)))
    out: list[tuple[float, float, float]] = []
    for v in vertices:
        if len(v) != 3:
            raise ValueError(f"Expected 3D vertex coordinate, got length {len(v)}")
        qvals: list[float] = []
        for axis in v:
            fval = float(axis)
            if not math.isfinite(fval):
                raise ValueError(f"Non-finite vertex coordinate: {axis!r}")
            index = (Decimal(str(fval)) / spacing).to_integral_value()
            qvals.append(float(index * spacing) if index else 0.0)
        out.append((qvals[0], qvals[1], qvals[2]))
    return out


def _canonical_component(component, incident, ranks):
    groups = defaultdict(list)
    for v in component:
        groups[ranks[v]].append(v)
    cells = [groups[key] for key in sorted(groups)]

    def neighborhoods(colors, v):
        return tuple(sorted(
            (mat, tuple(colors.get(u, -1 - ranks[u]) for u in ring))
            for mat, ring in incident[v]
        ))

    def refine(partition):
        while True:
            colors = {v: i for i, group in enumerate(partition) for v in group}
            refined = []
            for group in partition:
                if len(group) == 1:
                    refined.append(group)
                    continue
                buckets = defaultdict(list)
                for v in group:
                    buckets[neighborhoods(colors, v)].append(v)
                refined.extend(buckets[key] for key in sorted(buckets))
            if len(refined) == len(partition):
                return refined
            partition = refined

    def interchangeable(v, w):
        swap = {v: w, w: v}
        return sorted(incident[w]) == sorted(
            (mat, tuple(swap.get(u, u) for u in ring)) for mat, ring in incident[v]
        ) and sorted(incident[v]) == sorted(
            (mat, tuple(swap.get(u, u) for u in ring)) for mat, ring in incident[w]
        )

    def label(partition):
        partition = refine(partition)
        for i, group in enumerate(partition):
            if len(group) == 1:
                continue
            choices = []
            for v in group:
                if not any(interchangeable(v, other) for other in choices):
                    choices.append(v)
            if len(choices) == 1:
                partition[i:i+1] = [[v] for v in group]
                return label(partition)
            candidates = (
                label(partition[:i] + [[v], [u for u in group if u != v]] + partition[i+1:])
                for v in choices
            )
            return min(candidates, key=lambda result: result[0])
        order = [group[0] for group in partition]
        positions = {v: i for i, v in enumerate(order)}
        signature = tuple((ranks[v], neighborhoods(positions, v)) for v in order)
        return signature, order

    return label(cells)


def order_coincident_vertices(keyed, faces, material_ids):
    ranks = {}
    tied = set()
    previous = None
    for rank, item in enumerate(keyed):
        if previous is not None and previous[:-1] == item[:-1]:
            tied.update((previous[-1], item[-1]))
            rank = ranks[previous[-1]]
        ranks[item[-1]] = rank
        previous = item
    if not tied:
        return keyed

    incident = defaultdict(list)
    for i, face in enumerate(faces):
        indices = tuple(map(int, face))
        material = int(material_ids[i]) if material_ids is not None else 0
        for j, v in enumerate(indices):
            if v in tied:
                incident[v].append((material, indices[j+1:] + indices[:j]))

    components = []
    while tied:
        pending = [tied.pop()]
        component = []
        while pending:
            v = pending.pop()
            component.append(v)
            for _, ring in incident[v]:
                for u in ring:
                    if u in tied:
                        tied.remove(u)
                        pending.append(u)
        components.append(_canonical_component(component, incident, ranks))
    components.sort(key=lambda result: result[0])
    positions = {v: (i, j) for i, (_, order) in enumerate(components) for j, v in enumerate(order)}
    return sorted(keyed, key=lambda item: (ranks[item[-1]], positions.get(item[-1])))
