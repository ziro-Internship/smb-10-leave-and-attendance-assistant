
"""Leave-related tools for the Leave and Attendance Assistant."""

import csv
from pathlib import Path

from langchain_core.tools import tool


DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _load_csv(filename: str) -> list[dict]:
    """Read a CSV dataset from the project's data directory."""
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Dataset not found: {filename}")

    with file_path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


@tool
def get_leave_balance(employee_id: str) -> dict:
    """Get an employee's leave balances for 2026 using their employee ID."""

    balances = _load_csv("leave_balances.csv")
    policies = _load_csv("leave_policies.csv")

    # Match policy IDs with their leave types.
    policy_map = {
        policy["policy_id"]: policy["leave_type"]
        for policy in policies
    }

    employee_balances = []

    for balance in balances:
        if balance["employee_id"].strip().lower() != employee_id.strip().lower():
            continue

        if int(balance["year"]) != 2026:
            continue

        leave_type = policy_map.get(balance["policy_id"])

        if leave_type is None:
            continue

        employee_balances.append({
            "leave_type": leave_type,
            "total_days": int(balance["total_days"]),
            "used_days": int(balance["used_days"]),
            "remaining_days": int(balance["remaining_days"]),
        })

    return {
        "employee_id": employee_id.strip(),
        "year": 2026,
        "leave_balances": employee_balances,
    }
