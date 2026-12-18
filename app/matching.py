"""Filament <-> model palette matching."""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .color import ciede2000, hex_to_lab

INF = float("inf")


def hungarian(cost: Sequence[Sequence[float]]) -> List[int]:
    """Minimum-cost assignment for an (rows x cols) matrix, rows <= cols.

    Returns assignment[row] = col. Classic O(n^3) Jonker-Volgenant style.
    """
    rows = len(cost)
    if rows == 0:
        return []
    cols = len(cost[0])
    if rows > cols:
        raise ValueError("rows must be <= cols")
    u = [0.0] * (rows + 1)
    v = [0.0] * (cols + 1)
    p = [0] * (cols + 1)
    way = [0] * (cols + 1)
    for i in range(1, rows + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (cols + 1)
        used = [False] * (cols + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, cols + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(cols + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    result = [-1] * rows
    for j in range(1, cols + 1):
        if p[j] > 0:
            result[p[j] - 1] = j - 1
    return result


def match_palette(
    spools: Sequence[str], palette: Sequence[str]
) -> Optional[Dict[str, object]]:
    """Assign each model color to a distinct spool color; return ΔE stats.

    The model palette is the row side (must be <= spools). Unused spools are
    simply not part of the print, which is expected.
    """
    if not palette or not spools or len(palette) > len(spools):
        return None
    spool_labs = [hex_to_lab(c) for c in spools]
    pal_labs = [hex_to_lab(c) for c in palette]
    cost = [[ciede2000(pal_labs[i], spool_labs[j]) for j in range(len(spools))] for i in range(len(palette))]
    assignment = hungarian(cost)
    deltas = [cost[i][assignment[i]] for i in range(len(palette))]
    mapping = [
        {"model_color": palette[i], "spool_color": spools[assignment[i]], "delta_e": round(deltas[i], 2)}
        for i in range(len(palette))
    ]
    mapping.sort(key=lambda m: -m["delta_e"])
    return {
        "avg_delta_e": round(sum(deltas) / len(deltas), 2),
        "max_delta_e": round(max(deltas), 2),
        "mapping": mapping,
    }
