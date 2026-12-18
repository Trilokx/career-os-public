"""Add a search-profile version in Career OS that switches on mission matching (work from a target region you configure).

Dry run by default: prints what would change. With --apply it inserts a new version into cos.criteria
(additive; earlier versions stay). Running it again when nothing changed does nothing.

    .venv/bin/python scripts/criteria_mission.py            # show the change
    .venv/bin/python scripts/criteria_mission.py --apply    # write it

The pay floor and the target region are yours to fill in: `--floor-eur-year 38000` and `--target-region region.json`
(a `target_region` block, see docs/configuration.md). Without them the neutral defaults stay.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psycopg.types.json import Jsonb  # noqa: E402

from careeros import db  # noqa: E402
from careeros.criteria import latest  # noqa: E402
from src.config.models import JobSearchConfig  # noqa: E402

MISSION = {
    "enabled": True,
    # Weight per role family (src/pipeline/mission.py); below 0.3 a family does not pass.
    "role_families": {
        "implementation_onboarding": 1.0, "immigration_mobility": 1.0, "functional_application": 0.9,
        "government_services": 0.9, "business_process": 0.8, "recruitment": 0.8,
        "customer_success": 0.6, "operations": 0.6, "sales_quota": 0.2,
    },
    "min_score": 60,
}


def mission_version(config: dict, floor_eur_year: float | None = None, region: dict | None = None) -> dict:
    new = copy.deepcopy(config)
    new["mission_matching"] = {**(new.get("mission_matching") or {}), **MISSION}
    if floor_eur_year is not None:
        new["mission_matching"]["floor_eur_year"] = floor_eur_year
    new.setdefault("career_level", {})["experience_reject_years"] = 5
    new.setdefault("application", {})["max_longshots_per_run"] = None
    if region:
        new["target_region"] = {**(new.get("target_region") or {}), **region, "enabled": True}
        areas = new.get("work_areas") or ["nl", "remote_nl", "remote_eu", "remote_anywhere"]
        new["work_areas"] = list(dict.fromkeys([*areas, "region_onsite", "region_remote"]))
    new["source_of_truth"] = "career-os"
    for key in ("integration_rules",):
        new.get(key, {}).pop("mac_must_read_notion_config_before_scan", None)
    new.get("storage", {}).pop("notion_jobs_database", None)
    JobSearchConfig.model_validate(new)
    return new


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--floor-eur-year", type=float, default=None)
    parser.add_argument("--target-region", type=Path, default=None, help="JSON file with a target_region block")
    args = parser.parse_args()
    region = json.loads(args.target_region.read_text(encoding="utf-8")) if args.target_region else None
    with db.connect(db.app_dsn()) as conn:
        row = latest(conn)
        if not row:
            print("Geen criteria in Career OS.")
            return 1
        new = mission_version(row["config"], args.floor_eur_year, region)
        if new == row["config"]:
            print(f"Versie {row['version']} heeft de missie-instellingen al; niets te doen.")
            return 0
        changed = sorted(k for k in set(new) | set(row["config"]) if new.get(k) != row["config"].get(k))
        print(f"Huidige versie {row['version']}; wijzigt: {', '.join(changed)}")
        print(json.dumps({k: new.get(k) for k in changed}, indent=2, ensure_ascii=False, default=str))
        if not args.apply:
            print("Droog gedraaid. Gebruik --apply om een nieuwe versie te schrijven.")
            return 0
        version = conn.execute("insert into cos.criteria (actor, note, config) values ('system', %s, %s) returning version",
                               ("Missie: werkbaar vanuit de doelregio (mission matching aan)", Jsonb(new))).fetchone()["version"]
        conn.commit()
        print(f"Nieuwe versie {version} geschreven.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
