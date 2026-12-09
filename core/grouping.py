"""Turn the patient-matching plan plus the user's answers into final report groups (no GUI imports)."""
from __future__ import annotations

from typing import Callable

from .patient import GroupingPlan

MERGE, SPLIT = "merge", "split"


def resolve_groups(n: int, plan: GroupingPlan, ask: Callable[[dict], str]) -> list[list[int]]:
    """Reports in the same plan group are already known to be the same person (name >= 90 with consistent age/sex).
    Every other pair is put to the user through *ask*, which returns MERGE or SPLIT. Nothing else ever merges."""
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for g in plan.groups:
        for m in g.members[1:]:
            parent[find(m)] = find(g.members[0])
    for q in plan.questions:
        if find(q["a"]) == find(q["b"]):
            continue                                    # already together through earlier, explicit decisions
        if ask(q) == MERGE:
            parent[find(q["b"])] = find(q["a"])
    out: dict[int, list[int]] = {}
    for i in range(n):
        out.setdefault(find(i), []).append(i)
    return sorted((sorted(v) for v in out.values()), key=lambda g: g[0])
