import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.seed_demo_database import CLIENT_SPECS, COMPANY_SPECS, SHIPMENT_SCENARIOS


def test_account_dataset_covers_each_plan_and_role_with_stable_names():
    with (ROOT / "backend" / "tests" / "fixtures" / "synthetic_roles.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    assert len({row["email"] for row in rows}) == len(rows)
    for spec in COMPANY_SPECS:
        plan = spec["plan"]
        label = plan.title()
        company_rows = [row for row in rows if row["company"] == spec["name"]]
        assert any(row["role"] == "organization_owner" and row["name"] == f"{label} Company Owner" for row in company_rows)
        admins = [row for row in company_rows if row["role"] == "organization_admin"]
        drivers = [row for row in company_rows if row["role"] == "driver"]
        assert {row["name"] for row in admins} == {
            f"{label} Admin {index}" for index in range(1, len(spec["admin_driver_counts"]) + 1)
        }
        assert {row["name"] for row in drivers} == {
            f"{label} Driver {index}" for index in range(1, sum(spec["admin_driver_counts"]) + 1)
        }

    assert {row["name"] for row in rows if row["role"] == "client"} == {
        f"{spec['plan'].title()} Client" for spec in CLIENT_SPECS
    }


def test_seed_scenarios_cover_live_completed_pending_and_cancelled_workflows():
    assert {status for _, status, _, _ in SHIPMENT_SCENARIOS} == {
        "in_transit", "delivered", "accepted", "cancelled",
    }
    assert all(spec["category"] and spec["pickup"] and spec["drop"] for spec in CLIENT_SPECS)
    assert {spec["plan"] for spec in CLIENT_SPECS} == {
        spec["plan"] for spec in COMPANY_SPECS
    }
