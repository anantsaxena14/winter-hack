"""Graph-based relationship modelling with cycle handling and deduplication."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from solver.models import Guest, GuestRelationship, RelationType, RsvpStatus


def canonical_pair(a: str, b: str) -> tuple[str, str]:
    """Return sorted undirected edge tuple to prevent symmetric double-counting."""
    return (a, b) if a < b else (b, a)


class _DisjointSet:
    def __init__(self, nodes: list[str]) -> None:
        self.parent = {n: n for n in nodes}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


@dataclass
class RelationshipGraph:
    confirmed_ids: set[str]
    together_components: list[list[str]] = field(default_factory=list)
    guest_component_id: dict[str, int] = field(default_factory=dict)
    must_separate_pairs: set[tuple[str, str]] = field(default_factory=set)
    prefer_together_pairs: dict[tuple[str, str], int] = field(default_factory=dict)
    contradictions: list[str] = field(default_factory=list)


def build_relationship_graph(
    guests: list[Guest],
    relationships: list[GuestRelationship],
    default_friend_weight: int = 60,
) -> RelationshipGraph:
    """Build deduplicated undirected relationship structures over confirmed guests."""
    confirmed = [g for g in guests if g.rsvp_status == RsvpStatus.CONFIRMED]
    confirmed_ids = {g.guest_id for g in confirmed}
    dsu = _DisjointSet(sorted(confirmed_ids))

    # 1. Group guests sharing an explicit mandatory_group_id
    by_mandatory_group: dict[str, list[str]] = defaultdict(list)
    for g in confirmed:
        if g.mandatory_group_id:
            by_mandatory_group[g.mandatory_group_id].append(g.guest_id)
    for members in by_mandatory_group.values():
        for i in range(1, len(members)):
            dsu.union(members[0], members[i])

    must_separate: set[tuple[str, str]] = set()
    prefer_together: dict[tuple[str, str], int] = {}

    # 2. Inline guest preferences/avoids (deduplicated)
    for g in confirmed:
        for other_id in g.avoid_guest_ids:
            if other_id in confirmed_ids and other_id != g.guest_id:
                must_separate.add(canonical_pair(g.guest_id, other_id))
        for other_id in g.prefer_with_guest_ids:
            if other_id in confirmed_ids and other_id != g.guest_id:
                pair = canonical_pair(g.guest_id, other_id)
                prefer_together[pair] = max(prefer_together.get(pair, 0), default_friend_weight)

    # 3. Explicit GuestRelationship records
    for rel in relationships:
        if rel.guest_a_id not in confirmed_ids or rel.guest_b_id not in confirmed_ids:
            continue
        pair = canonical_pair(rel.guest_a_id, rel.guest_b_id)
        if rel.relation_type == RelationType.MUST_SIT_TOGETHER:
            dsu.union(rel.guest_a_id, rel.guest_b_id)
        elif rel.relation_type == RelationType.MUST_SEPARATE:
            must_separate.add(pair)
        elif rel.relation_type == RelationType.PREFER_TOGETHER:
            prefer_together[pair] = max(prefer_together.get(pair, 0), rel.weight)

    # 4. Collect connected components (handles cycles seamlessly)
    comp_map: dict[str, list[str]] = defaultdict(list)
    for gid in sorted(confirmed_ids):
        comp_map[dsu.find(gid)].append(gid)

    components = [sorted(members) for members in comp_map.values() if len(members) > 1]
    guest_comp: dict[str, int] = {}
    for idx, members in enumerate(components):
        for gid in members:
            guest_comp[gid] = idx

    # 5. Detect direct or transitive contradictions (together component + separate edge)
    contradictions: list[str] = []
    for a, b in sorted(must_separate):
        ca = guest_comp.get(a)
        cb = guest_comp.get(b)
        if ca is not None and ca == cb:
            contradictions.append(
                f"Contradictory constraints: '{a}' and '{b}' belong to the same mandatory together-group "
                f"but also have a mandatory separation rule."
            )

    # Remove redundant soft preference if pair is already mandatory together or separated
    for pair in list(prefer_together.keys()):
        a, b = pair
        if pair in must_separate:
            del prefer_together[pair]
        elif a in guest_comp and guest_comp.get(a) == guest_comp.get(b):
            del prefer_together[pair]

    return RelationshipGraph(
        confirmed_ids=confirmed_ids,
        together_components=components,
        guest_component_id=guest_comp,
        must_separate_pairs=must_separate,
        prefer_together_pairs=prefer_together,
        contradictions=contradictions,
    )
