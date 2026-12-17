"""Reproducible fixed-seed synthetic winter wedding dataset generator."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.validators.input_validator import export_guests_csv
from solver.models import (
    AgeCategory,
    DraughtExposure,
    Guest,
    GuestRelationship,
    RelationType,
    RsvpStatus,
    SolverProblem,
    SolverWeights,
    Table,
)

INDIAN_FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Reyansh", "Krishna", "Ishaan",
    "Ananya", "Diya", "Saanvi", "Aadhya", "Kavya", "Meera", "Priya", "Neha",
    "Rohan", "Siddharth", "Nikhil", "Varun", "Pooja", "Nandini", "Shruti", "Ritika",
    "Rajesh", "Suresh", "Mahesh", "Ramesh", "Sunita", "Savita", "Lata", "Kamla",
]

INDIAN_SURNAMES = [
    "Mehta", "Kapoor", "Sharma", "Verma", "Bansal", "Gupta", "Malhotra", "Agarwal",
    "Joshi", "Nair", "Iyer", "Rao", "Kulkarni", "Bhatia", "Khanna", "Singhal",
]


def build_tables(table_count: int, seats_per_table: int = 10) -> list[Table]:
    tables: list[Table] = []
    for i in range(1, table_count + 1):
        tid = f"T-{i:02d}"
        col = (i - 1) % 7
        row = (i - 1) // 7
        x = 100.0 + col * 140.0
        y = 100.0 + row * 140.0

        ratio = i / max(1, table_count)
        if i == 1 or ratio <= 0.19:
            zone = "Accessible Heated Bay"
            warmth, draught, wc, near_stage, near_ent, vip_only = 5, DraughtExposure.LOW, 2, False, False, False
        elif ratio <= 0.33:
            zone = "Stage / VIP Front"
            warmth, draught, wc, near_stage, near_ent, vip_only = 5, DraughtExposure.LOW, 1 if i % 2 == 0 else 0, True, False, (i <= int(table_count * 0.23) and table_count >= 10)
        elif ratio <= 0.62:
            zone = "Warm Indoor Pavilion"
            warmth, draught, wc, near_stage, near_ent, vip_only = 4, DraughtExposure.LOW, 1 if i % 3 == 0 else 0, False, False, False
        elif ratio <= 0.81:
            zone = "General Indoor Hall"
            warmth, draught, wc, near_stage, near_ent, vip_only = 3, DraughtExposure.LOW, 0, False, False, False
        elif ratio <= 0.90:
            zone = "Courtyard Heater Perimeter"
            warmth, draught, wc, near_stage, near_ent, vip_only = 3, DraughtExposure.MODERATE, 0, False, False, False
        else:
            zone = "Entrance Draft Zone"
            warmth, draught, wc, near_stage, near_ent, vip_only = 2, DraughtExposure.HIGH, 0, False, True, False

        tables.append(
            Table(
                table_id=tid,
                name=f"{zone.split()[0]} Table {i}",
                capacity=seats_per_table,
                wheelchair_capacity=wc,
                zone=zone,
                warmth_rating=warmth,
                draught_exposure=draught,
                near_entrance=near_ent,
                near_stage=near_stage,
                is_accessible=wc > 0,
                is_vip_only=vip_only,
                x=x,
                y=y,
                is_available=True,
            )
        )
    return tables


def generate_wedding_problem(
    event_id: str,
    confirmed_count: int,
    table_count: int,
    seed: int = 42,
    pending_count: int = 0,
    cancelled_count: int = 0,
) -> SolverProblem:
    rng = random.Random(seed)
    tables = build_tables(table_count=table_count, seats_per_table=10)
    vip_cap = sum(t.capacity for t in tables if t.is_vip_only)
    wc_cap = sum(t.wheelchair_capacity for t in tables)

    target_vips = min(max(2, confirmed_count // 12), max(2, vip_cap - 4))
    target_wc = min(max(1, confirmed_count // 40), max(1, wc_cap - 4))

    guests: list[Guest] = []
    relationships: list[GuestRelationship] = []

    family_count = max(4, confirmed_count // 6)
    zones = list({t.zone for t in tables})
    family_base_zones = {
        fam_idx: rng.choice(zones) for fam_idx in range(1, family_count + 1)
    }

    for idx in range(1, confirmed_count + pending_count + cancelled_count + 1):
        gid = f"G-{idx:04d}"
        if idx <= confirmed_count:
            rsvp = RsvpStatus.CONFIRMED
        elif idx <= confirmed_count + pending_count:
            rsvp = RsvpStatus.PENDING
        else:
            rsvp = RsvpStatus.CANCELLED

        fam_idx = ((idx - 1) % family_count) + 1
        surname = INDIAN_SURNAMES[fam_idx % len(INDIAN_SURNAMES)]
        first = INDIAN_FIRST_NAMES[(idx + fam_idx) % len(INDIAN_FIRST_NAMES)]
        family_id = f"FAM-{fam_idx:03d}"

        is_confirmed = rsvp == RsvpStatus.CONFIRMED
        is_vip = is_confirmed and idx <= target_vips
        requires_wc = is_confirmed and (target_vips < idx <= target_vips + target_wc)
        is_elder = (idx % 6 == 0) or requires_wc
        age_cat = AgeCategory.ELDER if is_elder else (AgeCategory.CHILD if idx % 15 == 0 else AgeCategory.ADULT)
        mandatory_warmth = is_confirmed and is_elder and (idx % 12 == 0)

        pref_zone = (
            "Accessible Heated Bay"
            if requires_wc
            else ("Stage / VIP Front" if is_vip else ("Warm Indoor Pavilion" if is_elder else family_base_zones[fam_idx]))
        )

        guests.append(
            Guest(
                guest_id=gid,
                name=f"{first} {surname}",
                family_id=family_id,
                rsvp_status=rsvp,
                age_category=age_cat,
                is_elderly=is_elder,
                requires_wheelchair=requires_wc,
                is_vip=is_vip,
                mandatory_warmth=mandatory_warmth,
                preferred_zone=pref_zone,
            )
        )

    confirmed_guests = [g for g in guests if g.rsvp_status == RsvpStatus.CONFIRMED]

    # Build safe mandatory together-pairs within non-VIP or VIP cohorts of same family
    rel_counter = 1
    fam_buckets: dict[str, list[Guest]] = {}
    for g in confirmed_guests:
        if g.family_id:
            fam_buckets.setdefault(g.family_id, []).append(g)

    for fam_id, members in sorted(fam_buckets.items()):
        non_wc_members = [m for m in members if not m.requires_wheelchair]
        if len(non_wc_members) >= 3 and rel_counter <= max(4, confirmed_count // 35):
            a, b = non_wc_members[0], non_wc_members[1]
            relationships.append(
                GuestRelationship(
                    rel_id=f"REL-{rel_counter:03d}",
                    guest_a_id=a.guest_id,
                    guest_b_id=b.guest_id,
                    relation_type=RelationType.MUST_SIT_TOGETHER,
                    is_mandatory=True,
                )
            )
            rel_counter += 1

    # Add separation rules between guests from distinct families
    sep_count = min(8, max(1, confirmed_count // 50))
    for k in range(sep_count):
        ga = confirmed_guests[(k * 17) % len(confirmed_guests)]
        gb = confirmed_guests[(k * 17 + 23) % len(confirmed_guests)]
        if ga.family_id != gb.family_id and ga.guest_id != gb.guest_id:
            relationships.append(
                GuestRelationship(
                    rel_id=f"REL-{rel_counter:03d}",
                    guest_a_id=ga.guest_id,
                    guest_b_id=gb.guest_id,
                    relation_type=RelationType.MUST_SEPARATE,
                    is_mandatory=True,
                )
            )
            rel_counter += 1

    # Add a few soft friend preferences
    for k in range(min(12, max(1, confirmed_count // 30))):
        ga = confirmed_guests[(k * 11 + 3) % len(confirmed_guests)]
        gb = confirmed_guests[(k * 11 + 9) % len(confirmed_guests)]
        if ga.guest_id != gb.guest_id and ga.family_id != gb.family_id:
            relationships.append(
                GuestRelationship(
                    rel_id=f"REL-{rel_counter:03d}",
                    guest_a_id=ga.guest_id,
                    guest_b_id=gb.guest_id,
                    relation_type=RelationType.PREFER_TOGETHER,
                    is_mandatory=False,
                    weight=65,
                )
            )
            rel_counter += 1

    return SolverProblem(
        event_id=event_id,
        event_version=1,
        guests=guests,
        tables=tables,
        relationships=relationships,
        weights=SolverWeights(),
        time_limit_seconds=15.0,
    )


def main() -> None:
    synth_dir = ROOT / "datasets" / "synthetic"
    samples_dir = ROOT / "datasets" / "samples"
    synth_dir.mkdir(parents=True, exist_ok=True)
    samples_dir.mkdir(parents=True, exist_ok=True)

    # 1. Primary hackathon 400-guest feasible dataset (42 tables x 10 = 420 seats)
    main_400 = generate_wedding_problem(
        event_id="winter-wedding-400",
        confirmed_count=400,
        table_count=42,
        pending_count=12,
        cancelled_count=8,
        seed=2026,
    )
    (synth_dir / "winter_wedding_400.json").write_text(main_400.model_dump_json(indent=2), encoding="utf-8")

    # 2. Scaling fixtures (25 - 800 guests)
    scaling_specs = [
        ("wedding_25", 25, 3),
        ("wedding_50", 50, 6),
        ("wedding_100", 100, 11),
        ("wedding_200", 200, 22),
        ("wedding_800", 800, 84),
    ]
    for name, g_cnt, t_cnt in scaling_specs:
        prob = generate_wedding_problem(name, confirmed_count=g_cnt, table_count=t_cnt, seed=2026 + g_cnt)
        (synth_dir / f"{name}.json").write_text(prob.model_dump_json(indent=2), encoding="utf-8")

    # 3. Intentionally infeasible datasets
    inf_cap = generate_wedding_problem("infeasible-capacity", confirmed_count=400, table_count=39, seed=101)
    (synth_dir / "infeasible_capacity.json").write_text(inf_cap.model_dump_json(indent=2), encoding="utf-8")

    inf_wc = generate_wedding_problem("infeasible-wheelchair", confirmed_count=40, table_count=5, seed=102)
    for g in inf_wc.guests[:12]:
        g.requires_wheelchair = True
    (synth_dir / "infeasible_wheelchair.json").write_text(inf_wc.model_dump_json(indent=2), encoding="utf-8")

    inf_contra = generate_wedding_problem("infeasible-contradiction", confirmed_count=20, table_count=3, seed=103)
    inf_contra.relationships.append(
        GuestRelationship(
            rel_id="REL-CONTRA-1",
            guest_a_id="G-0001",
            guest_b_id="G-0002",
            relation_type=RelationType.MUST_SIT_TOGETHER,
        )
    )
    inf_contra.relationships.append(
        GuestRelationship(
            rel_id="REL-CONTRA-2",
            guest_a_id="G-0001",
            guest_b_id="G-0002",
            relation_type=RelationType.MUST_SEPARATE,
        )
    )
    (synth_dir / "infeasible_contradiction.json").write_text(inf_contra.model_dump_json(indent=2), encoding="utf-8")

    inf_group = generate_wedding_problem("infeasible-group-too-large", confirmed_count=25, table_count=3, seed=104)
    for g in inf_group.guests[:12]:
        g.mandatory_group_id = "OVERSIZED-CLAN"
    (synth_dir / "infeasible_group_too_large.json").write_text(inf_group.model_dump_json(indent=2), encoding="utf-8")

    # 4. Sample CSV import file (first 25 guests from 400-guest scenario)
    sample_csv = export_guests_csv(main_400.guests[:25])
    (samples_dir / "sample_guests.csv").write_text(sample_csv, encoding="utf-8")

    print("Generated synthetic datasets successfully.")


if __name__ == "__main__":
    main()
