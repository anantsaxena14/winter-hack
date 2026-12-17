"""Bounded local search on complete initial seating plans."""
from collections import Counter
from time import perf_counter

from solver.objectives.weights import guest_table_affinity_score


def refine(problem, index, units, unit_of, families, pairs, seed, deadline):
    """Move whole mandatory groups and swap them using the CP objective."""
    weights = problem.weights
    split = weights.family_cohesion * 2
    balance = max(1, round(weights.balanced_occupancy / 10)) if weights.balanced_occupancy else 0
    mean = max(1, round(len(seed) / len(index.table_map)))
    family = [set() for _ in units]
    for fid, members in families.items():
        for u in members:
            family[u].add(fid)
    friends = [dict() for _ in units]
    for (a, b), weight in pairs.items():
        friends[a][b] = friends[b][a] = weight
    avoid = [set() for _ in units]
    for a, b in index.graph.must_separate_pairs:
        avoid[unit_of[a]].add(unit_of[b])
        avoid[unit_of[b]].add(unit_of[a])

    where = [seed[group[0]] for group in units]
    occupants = {t: set() for t in index.table_map}
    chairs = [sum(index.guest_map[g].requires_wheelchair for g in group) for group in units]
    affinity = []
    for u, group in enumerate(units):
        occupants[where[u]].add(u)
        affinity.append({
            tid: sum(guest_table_affinity_score(index.guest_map[g], index.table_map[tid], weights)
                     for g in group)
            for tid in index.compatible_tables[group[0]]
        })
    active = set().union(*affinity)

    def score(t, seated):
        table = index.table_map[t]
        count = sum(len(units[u]) for u in seated)
        if count > table.capacity or sum(chairs[u] for u in seated) > table.wheelchair_capacity:
            return float("-inf")
        total = -balance * abs(count - mean)
        seen = set()
        for u in seated:
            seen.update(family[u])
            total += affinity[u][t]
            for other, weight in friends[u].items():
                if u < other and other in seated:
                    total += weight
        return total - split * len(seen)

    scores = {t: score(t, occupants[t]) for t in active}
    # Relax capacity, balance and separation; each family needs at least one table.
    upper = sum(max(row.values()) for row in affinity) + sum(pairs.values()) - split * len(families)
    original = sum(scores.values())

    def fits(block, table, remaining):
        return all(table in affinity[u] and not avoid[u] & remaining for u in block)

    def exchange_families():
        # A cohesive family cannot usually move one member at a time without
        # paying a split penalty. Exchange whole fragments in one step.
        for members in families.values():
            if perf_counter() >= deadline:
                return
            source = where[members[0]]
            block = occupants[source].intersection(members)
            rest = occupants[source] - block
            best = 0
            for t in sorted(active - {source}):
                if any(t not in affinity[u] for u in block):
                    continue
                others = occupants[t]
                fragments = {fid for v in others for fid in family[v]}
                alternatives = [set()] + [others.intersection(families[f]) for f in sorted(fragments)]
                for back in alternatives:
                    remaining = others - back
                    if not fits(back, source, rest) or not fits(block, t, remaining):
                        continue
                    a, b = score(source, rest | back), score(t, remaining | block)
                    gain = a + b - scores[source] - scores[t]
                    if gain > best:
                        best, move = gain, (t, back, a, b)
            if best:
                t, back, scores[source], scores[t] = move
                occupants[source] = rest | back
                occupants[t] = (occupants[t] - back) | block
                for u in block:
                    where[u] = t
                for v in back:
                    where[v] = source

    for _ in range(4):
        before = sum(scores.values())
        exchange_families()
        for u, source in enumerate(where):
            if perf_counter() >= deadline:
                break
            rest = occupants[source] - {u}
            left = score(source, rest)
            best = 0
            # Prioritize reunion with friends and family, then individual preferences.
            targets = {where[v] for v in friends[u]}
            for fid in family[u]:
                targets.update(where[v] for v in families[fid])
            targets.update(t for t, value in affinity[u].items() if value > affinity[u][source])
            targets.update(t for t in active if len(occupants[t]) < len(rest))
            for t in sorted(targets.intersection(affinity[u]) - {source}):
                others = occupants[t]
                conflicts = avoid[u] & others
                if len(conflicts) > 1:
                    continue
                for v in (sorted(conflicts) if conflicts else [None, *sorted(others)]):
                    if v is None:
                        a, b = left, score(t, others | {u})
                    else:
                        if source not in affinity[v] or avoid[v] & rest:
                            continue
                        a = score(source, rest | {v})
                        b = score(t, (others - {v}) | {u})
                    gain = a + b - scores[source] - scores[t]
                    if gain > best:
                        best, move = gain, (t, v, a, b)
            if best:
                target, v, scores[source], scores[target] = move
                occupants[source] = rest
                occupants[target].add(u)
                where[u] = target
                if v is not None:
                    occupants[target].remove(v)
                    rest.add(v)
                    where[v] = source
        if sum(scores.values()) == before:
            break

    # Reopen tables involved in the most unresolved preferences for CP-SAT.
    pressure = Counter()
    for (u, v), weight in pairs.items():
        if where[u] != where[v]:
            pressure[where[u]] += weight
            pressure[where[v]] += weight
    for members in families.values():
        tables = {where[u] for u in members}
        if len(tables) > 1:
            for t in sorted(tables):
                pressure[t] += split
    for u, t in enumerate(where):
        pressure[t] += max(affinity[u].values()) - affinity[u][t]
    neighborhood = {t for t, _ in pressure.most_common(8)}
    result = {g: where[u] for u, group in enumerate(units) for g in group}
    return result, sum(scores.values()), original, upper, neighborhood
