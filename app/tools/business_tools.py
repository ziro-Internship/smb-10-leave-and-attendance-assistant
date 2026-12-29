
"""Business tools for the Leave and Attendance Assistant."""

from datetime import date

from langchain_core.tools import tool

from app.tools.leave_tools import _load_csv, can_access_employee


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
    """Search company holidays by name, date, or description."""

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
def get_attendance_summary(
    employee_id: str,
    requester_id: str,
    start_date: str = "",
    end_date: str = "",
) -> dict:
    """Count present, absent, late, and on-leave attendance records.

    Dates are optional and must use YYYY-MM-DD format.
    Late days are counted only when the source record explicitly has
    status 'Late'. The tool does not invent a late-arrival cutoff.
    """

    employee_id = str(employee_id or "").strip().upper()
    start_date = str(start_date or "").strip()
    end_date = str(end_date or "").strip()

    if not employee_id:
        return {"error": "Employee ID is required."}
    
    requester_id = str(requester_id or "").strip().upper()

    if not requester_id:
        return {"error": "Authentication is required."}

    if not can_access_employee(requester_id, employee_id):
        return {"error": "You are not authorized to view this employee's attendance."}
    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        return {
            "error": "Invalid date. Use YYYY-MM-DD format."
        }

    if start_date and start.isoformat() != start_date:
        return {"error": "Start date must use YYYY-MM-DD format."}

    if end_date and end.isoformat() != end_date:
        return {"error": "End date must use YYYY-MM-DD format."}

    if start and end and end < start:
        return {
            "error": "End date cannot be earlier than start date."
        }

    try:
        employees = _load_csv("employees.csv")
        employee = next(
            (
                row for row in employees
                if row["employee_id"].strip().upper() == employee_id
            ),
            None,
        )

        if employee is None:
            return {"error": "Employee ID does not exist."}

        if employee["is_active"].strip().lower() != "true":
            return {"error": "This employee account is inactive."}

        records = _load_csv("attendance_records.csv")

    except (OSError, KeyError, TypeError, ValueError):
        return {
            "error": (
                "Attendance data is unavailable or invalid. "
                "Please contact HR."
            )
        }

    counts = {
        "present": 0,
        "absent": 0,
        "late": 0,
        "on_leave": 0,
        "other": 0,
    }

    matched_records = 0

    for record in records:
        if record["employee_id"].strip().upper() != employee_id:
            continue

        try:
            attendance_date = date.fromisoformat(
                record["attendance_date"].strip()
            )
        except (ValueError, AttributeError):
            continue

        if start and attendance_date < start:
            continue

        if end and attendance_date > end:
            continue

        matched_records += 1
        status = record["status"].strip().casefold()

        if status == "present":
            counts["present"] += 1
        elif status == "absent":
            counts["absent"] += 1
        elif status == "late":
            counts["late"] += 1
        elif status in {"on leave", "on_leave"}:
            counts["on_leave"] += 1
        else:
            counts["other"] += 1

    if matched_records == 0:
        return {
            "employee_id": employee_id,
            "total_records": 0,
            "message": "No attendance records found for this employee and period.",
        }

    return {
        "employee_id": employee_id,
        "employee_name": employee["employee_name"],
        "period_start": start_date or "All available records",
        "period_end": end_date or "All available records",
        "total_records": matched_records,
        "present_days": counts["present"],
        "absent_days": counts["absent"],
        "late_days": counts["late"],
        "on_leave_days": counts["on_leave"],
        "other_status_days": counts["other"],
        "late_count_note": (
            "Late days count only records explicitly marked Late. "
            "No arrival-time cutoff is assumed."
        ),
    }
