"""Additional business tools for the Leave and Attendance Assistant."""

from datetime import date

from langchain_core.tools import tool

from app.tools.leave_tools import _load_csv


@tool
def check_holiday(holiday_date: str) -> dict:
    """Check whether a date is a company holiday. Date format: YYYY-MM-DD."""

    try:
        date.fromisoformat(holiday_date)
    except ValueError:
        return {"error": "Invalid date. Use YYYY-MM-DD format."}

    holidays = _load_csv("holidays.csv")

    for holiday in holidays:
        if holiday["holiday_date"] == holiday_date:
            return {
                "is_holiday": True,
                "holiday_name": holiday["holiday_name"],
                "holiday_date": holiday["holiday_date"],
                "description": holiday["description"],
            }

    return {
        "is_holiday": False,
        "holiday_date": holiday_date,
        "message": "No company holiday found for this date.",
    }


@tool
def search_holidays(query: str) -> list[dict]:
    """Search the company holiday calendar by holiday name, date, or description."""

    query = query.strip().lower()

    if not query:
        return []

    holidays = _load_csv("holidays.csv")
    results = []

    search_terms = query.split()

    for holiday in holidays:
        searchable_text = " ".join([
            holiday["holiday_id"],
            holiday["holiday_name"],
            holiday["holiday_date"],
            holiday["description"],
        ]).lower()

        if query in searchable_text or all(
            term in searchable_text for term in search_terms
        ):
            results.append({
                "holiday_id": holiday["holiday_id"],
                "holiday_name": holiday["holiday_name"],
                "holiday_date": holiday["holiday_date"],
                "description": holiday["description"],
            })

    if not results:
        return [{"message": "No matching company holidays found."}]

    return results


@tool
def search_leave_policy(query: str) -> list[dict]:
    """Search leave policies by leave type, policy ID, or description."""

    query = query.strip().lower()

    if not query:
        return []

    policies = _load_csv("leave_policies.csv")
    results = []

    search_terms = [
        term for term in query.split()
        if term not in {"leave", "policy"}
    ]

    for policy in policies:
        searchable_text = " ".join([
            policy["policy_id"],
            policy["leave_type"],
            policy["description"],
        ]).lower()

        if (
            query in searchable_text
            or (
                search_terms
                and all(term in searchable_text for term in search_terms)
            )
        ):
            results.append({
                "policy_id": policy["policy_id"],
                "leave_type": policy["leave_type"],
                "annual_limit": int(policy["annual_limit"]),
                "requires_approval": (
                    policy["requires_approval"].lower() == "true"
                ),
                "description": policy["description"],
                "sandwich_rule": (
                    policy["sandwich_rule"].lower() == "true"
                ),
                "max_consecutive": int(policy["max_consecutive"]),
                "notice_days": int(policy["notice_days"]),
                "carry_forward_max": int(policy["carry_forward_max"]),
            })

    if not results:
        return [{"message": "No matching leave policies found."}]

    return results

@tool
def simulate_payment(
    employee_id: str,
    amount: float,
    description: str,
) -> dict:
    """Simulate a payment without transferring real money."""

    employee_id = employee_id.strip()
    description = description.strip()

    if not employee_id:
        return {"error": "Employee ID is required."}

    if amount <= 0:
        return {"error": "Payment amount must be greater than zero."}

    if not description:
        return {"error": "Payment description is required."}

    return {
        "status": "simulation_only",
        "employee_id": employee_id,
        "amount": round(amount, 2),
        "description": description,
        "message": "Demo payment prepared. No real money was transferred.",
    }
