"""Soft constraint definitions and normalized integer objective weights."""

from __future__ import annotations

from solver.models import DraughtExposure, Guest, SolverWeights, Table


def normalized_family_pair_weight(family_size: int, base_weight: int) -> int:
    """Scale pairwise family bonus inversely with (family_size - 1) to prevent large clans dominating."""
    if family_size <= 1 or base_weight <= 0:
        return 0
    # A family of 2 gets full base_weight; a family of 10 gets ~base_weight/9 per pair
    # so total cohesion bonus per guest stays roughly O(base_weight) regardless of clan size.
    scaled = round((base_weight * 2) / family_size)
    return max(1, scaled)


def guest_table_affinity_score(
    guest: Guest,
    table: Table,
    weights: SolverWeights,
) -> int:
    """Compute integer soft-preference score for assigning a guest to a table."""
    score = 0

    # Elderly warmth preference (soft unless guest.mandatory_warmth=True)
    if guest.is_elderly and weights.elder_warmth > 0:
        warmth_factor = (table.warmth_rating - 1) / 4.0  # 0.0 at warmth=1, 1.0 at warmth=5
        score += round(weights.elder_warmth * warmth_factor)
        if table.draught_exposure == DraughtExposure.HIGH or table.near_entrance:
            score -= round(weights.elder_warmth * 0.4)

    # VIP preference for stage proximity / VIP tables
    if guest.is_vip and weights.vip_preference > 0:
        if table.near_stage:
            score += round(weights.vip_preference * 0.6)
        if table.is_vip_only:
            score += round(weights.vip_preference * 0.4)

    # Preferred zone
    if guest.preferred_zone and guest.preferred_zone == table.zone and weights.preferred_zone > 0:
        score += weights.preferred_zone

    # Preferred specific table
    if guest.preferred_table_id and guest.preferred_table_id == table.table_id and weights.preferred_table > 0:
        score += weights.preferred_table

    return score
