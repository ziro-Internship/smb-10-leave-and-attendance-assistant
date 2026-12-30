"""Leave-related tools for the Leave and Attendance Assistant."""

import csv
import os
import uuid
from datetime import date, datetime
from pathlib import Path

from langchain_core.tools import tool
from app.client_config import (
    get_balance_year,
    get_working_weekdays,
    get_policy_settings,
    get_holidays_file,
    get_approval_settings,
    is_working_day,
    get_client_data_dir,
)

DATA_DIR = get_client_data_dir()

def _uses_client_config() -> bool:
    """Check whether the active data directory comes from client.yaml."""
    return DATA_DIR.resolve() == get_client_data_dir().resolve()


BALANCE_YEAR = 2026

DATA_ERROR_TYPES = (OSError, csv.Error, KeyError, TypeError, ValueError)


def _load_csv(filename: str) -> list[dict]:
    """Read a CSV dataset from the project's data directory."""
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Dataset not found: {filename}")

    with file_path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def is_active_employee(employee_id: str) -> bool:
    """Return whether an employee exists and has an active account."""
    normalized_id = str(employee_id or "").strip().upper()

    if not normalized_id:
        return False

    try:
        employee = next(
            (
                row for row in _load_csv("employees.csv")
                if row["employee_id"].strip().upper() == normalized_id
            ),
            None,
        )

        return (
            employee is not None
            and employee["is_active"].strip().lower() == "true"
        )
    except DATA_ERROR_TYPES:
        return False

def get_active_employee_role(employee_id: str) -> str | None:
    """Return the role of an active employee, or None if unavailable."""
    normalized_id = str(employee_id or "").strip().upper()

    if not normalized_id:
        return None

    try:
        employee = next(
            (
                row for row in _load_csv("employees.csv")
                if row["employee_id"].strip().upper() == normalized_id
            ),
            None,
        )

        if (
            employee is None
            or employee["is_active"].strip().lower() != "true"
        ):
            return None

        return employee["role"].strip().upper()

    except DATA_ERROR_TYPES:
        return None

def can_access_employee(
    requester_id: str,
    target_employee_id: str,
) -> bool:
    """Check whether an employee can access another employee's records.

    Employees can access their own records.
    Managers can access their direct reports.
    HR can access all active employees.
    """
    requester_id = str(requester_id or "").strip().upper()
    target_employee_id = str(target_employee_id or "").strip().upper()

    if not requester_id or not target_employee_id:
        return False

    try:
        employees = _load_csv("employees.csv")

        requester = next(
            (
                row for row in employees
                if row["employee_id"].strip().upper() == requester_id
                and row["is_active"].strip().lower() == "true"
            ),
            None,
        )

        target = next(
            (
                row for row in employees
                if row["employee_id"].strip().upper() == target_employee_id
                and row["is_active"].strip().lower() == "true"
            ),
            None,
        )

        if requester is None or target is None:
            return False

        role = requester["role"].strip().upper()

        if role == "HR":
            return True

        if requester_id == target_employee_id:
            return True

        return (
            role == "MANAGER"
            and target["manager_id"].strip().upper() == requester_id
        )

    except DATA_ERROR_TYPES:
        return False
    
def _write_csv(filename: str, rows: list[dict], fieldnames: list[str]):
    """Write a CSV through a temporary file."""
    path = DATA_DIR / filename
    temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")

    try:
        with temp_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _write_approval_updates(balances: list[dict], requests: list[dict]):
    """Replace both CSV files, restoring the original balance file on failure."""
    balance_path = DATA_DIR / "leave_balances.csv"
    request_path = DATA_DIR / "leave_requests.csv"

    balance_backup = balance_path.read_bytes()

    balance_temp = balance_path.with_name(
        f".{balance_path.name}.{uuid.uuid4().hex}.tmp"
    )
    request_temp = request_path.with_name(
        f".{request_path.name}.{uuid.uuid4().hex}.tmp"
    )

    try:
        with balance_temp.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(balances[0].keys()))
            writer.writeheader()
            writer.writerows(balances)

        with request_temp.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(requests[0].keys()))
            writer.writeheader()
            writer.writerows(requests)

        os.replace(balance_temp, balance_path)

        try:
            os.replace(request_temp, request_path)
        except Exception:
            restore = balance_path.with_name(
                f".{balance_path.name}.{uuid.uuid4().hex}.restore"
            )
            restore.write_bytes(balance_backup)
            os.replace(restore, balance_path)
            raise

    finally:
        for temp_path in (balance_temp, request_temp):
            if temp_path.exists():
                temp_path.unlink()


def _parse_date(value: str) -> date:
    """Parse a strict YYYY-MM-DD date."""
    value = str(value).strip()
    parsed = date.fromisoformat(value)

    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD date format.")

    return parsed


def _calculate_leave_days(
    start: date,
    end: date,
    sandwich_rule: bool,
    holidays: set[str],
    working_weekdays: set[int] | None = None,
    use_client_calendar: bool = False,
) -> int:
    """Calculate leave days using the configured working calendar."""
    if sandwich_rule:
        return (end - start).days + 1

    if working_weekdays is None:
        working_weekdays = {0, 1, 2, 3, 4}

    total = 0
    current = start

    while current <= end:
        if use_client_calendar:
            is_working = is_working_day(current)
        else:
            is_working = current.weekday() in working_weekdays

        if is_working and current.isoformat() not in holidays:
            total += 1

        current = date.fromordinal(current.toordinal() + 1)

    return total


def _validate_leave_request(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
) -> dict:
    """Validate a leave request without modifying any CSV."""

    employee_id = str(employee_id or "").strip().upper()
    leave_type = str(leave_type or "").strip().casefold()
    reason = str(reason or "").strip()

    errors = []

    if not employee_id:
        errors.append("Employee ID is required.")

    if not leave_type:
        errors.append("Leave type is required.")

    if not reason:
        errors.append("Leave reason is required.")

    if errors:
        return {"valid": False, "errors": errors}

    try:
        start = _parse_date(start_date)
        end = _parse_date(end_date)
    except (ValueError, AttributeError, TypeError):
        return {
            "valid": False,
            "errors": ["Invalid date. Use YYYY-MM-DD format."],
        }

    if end < start:
        return {
            "valid": False,
            "errors": ["End date cannot be earlier than start date."],
        }

    balance_year = BALANCE_YEAR

    if _uses_client_config():
        balance_year = get_balance_year()

    if start.year != balance_year or end.year != balance_year:
        return {
            "valid": False,
            "errors": [
                f"Leave balances are only available for {balance_year}."
            ],
        }

    employees = _load_csv("employees.csv")

    employee = next(
        (
            row for row in employees
            if row["employee_id"].strip().upper() == employee_id
        ),
        None,
    )

    if employee is None:
        return {
            "valid": False,
            "errors": ["Employee ID does not exist."],
        }

    if employee["is_active"].strip().lower() != "true":
        return {
            "valid": False,
            "errors": ["This employee account is inactive."],
        }

    policies = _load_csv("leave_policies.csv")

    policy = next(
        (
            row for row in policies
            if row["leave_type"].strip().casefold() == leave_type
        ),
        None,
    )

    if policy is None:
        return {
            "valid": False,
            "errors": ["Unknown leave type. Use Casual, Sick, or Earned."],
        }

    if _uses_client_config():
        client_policy = get_policy_settings(policy["leave_type"])

        policy.update({
            "requires_approval": str(
                client_policy["requires_approval"]
            ).lower(),
            "notice_days": str(client_policy["notice_days"]),
            "sandwich_rule": str(
                client_policy["sandwich_rule"]
            ).lower(),
            "max_consecutive": str(
                client_policy["max_consecutive"]
            ),
        })

    if policy["requires_approval"].strip().lower() != "true":
        return {
            "valid": False,
            "errors": ["This leave policy is not configured for approval."],
        }

    is_past_request = start < date.today()

    is_project_data = _uses_client_config()

    if is_project_data:
        approval_settings = get_approval_settings()

        approver_role = (
            approval_settings.get("past_leave_approver", "HR")
            if is_past_request
            else approval_settings.get("default_approver", "manager")
        ).strip().upper()

        approver = None

        if approver_role == "MANAGER":
            manager_id = employee["manager_id"].strip()

            approver = next(
                (
                    row for row in employees
                    if row["employee_id"].strip().upper() == manager_id.upper()
                    and row["role"].strip().upper() == "MANAGER"
                    and row["is_active"].strip().lower() == "true"
                ),
                None,
            )
        else:
            approver = next(
                (
                    row for row in employees
                    if row["role"].strip().upper() == approver_role
                    and row["is_active"].strip().lower() == "true"
                ),
                None,
            )

        if approver is None:
            fallback_role = approval_settings.get(
                "fallback_approver", "HR"
            ).strip().upper()

            approver = next(
                (
                    row for row in employees
                    if row["role"].strip().upper() == fallback_role
                    and row["is_active"].strip().lower() == "true"
                ),
                None,
            )

            if approver is not None:
                approver_role = fallback_role

        if approver is None:
            return {
                "valid": False,
                "errors": [
                    f"No active {approver_role} or fallback approver is available."
                ],
            }

        approver_id = approver["employee_id"]
        approval_route = approver_role

    else:
        if is_past_request:
            approver = next(
                (
                    row for row in employees
                    if row["role"].strip().lower() == "hr"
                    and row["is_active"].strip().lower() == "true"
                ),
                None,
            )

            if approver is None:
                return {
                    "valid": False,
                    "errors": ["No active HR approver is available."],
                }

            approver_id = approver["employee_id"]
            approval_route = "HR"
        else:
            approver_id = employee["manager_id"].strip()

            manager = next(
                (
                    row for row in employees
                    if row["employee_id"].strip().upper() == approver_id.upper()
                    and row["role"].strip().lower() == "manager"
                    and row["is_active"].strip().lower() == "true"
                ),
                None,
            )

            if manager is None:
                return {
                    "valid": False,
                    "errors": ["No active assigned manager is available."],
                }

            approval_route = "MANAGER"

    notice_days = int(policy["notice_days"])

    if not is_past_request:
        days_until_start = (start - date.today()).days

        if days_until_start < notice_days:
            return {
                "valid": False,
                "errors": [
                    f"This policy requires {notice_days} days of advance notice."
                ],
            }

    if _uses_client_config():
        holiday_file = get_holidays_file()

        with holiday_file.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            holiday_rows = list(csv.DictReader(file))
    else:
        holiday_rows = _load_csv("holidays.csv")

    holidays = {
        row["holiday_date"].strip()
        for row in holiday_rows
    }

    sandwich_rule = (
        policy["sandwich_rule"].strip().lower() == "true"
    )

    working_weekdays = None

    if _uses_client_config():
        working_weekdays = get_working_weekdays()

    leave_days = _calculate_leave_days(
        start,
        end,
        sandwich_rule,
        holidays,
        working_weekdays,
        use_client_calendar=working_weekdays is not None,
    )

    if leave_days <= 0:
        return {
            "valid": False,
            "errors": ["The selected dates contain no eligible leave days."],
        }

    max_consecutive = int(policy["max_consecutive"])

    if leave_days > max_consecutive:
        return {
            "valid": False,
            "errors": [
                f"Maximum allowed leave is {max_consecutive} days."
            ],
        }

    balances = _load_csv("leave_balances.csv")

    balance = next(
        (
            row for row in balances
            if row["employee_id"].strip().upper() == employee_id
            and row["policy_id"] == policy["policy_id"]
            and int(row["year"]) == balance_year
        ),
        None,
    )

    if balance is None:
        return {
            "valid": False,
            "errors": ["No leave balance record exists for this employee."],
        }

    remaining_days = int(balance["remaining_days"])

    if remaining_days < 0:
        return {
            "valid": False,
            "errors": [
                "Your leave balance is negative. Please contact HR."
            ],
        }

    if remaining_days == 0:
        return {
            "valid": False,
            "errors": [
                "Your leave balance is zero. Please contact HR about "
                "Leave Without Pay (LOP) or other available options."
            ],
        }

    if leave_days > remaining_days:
        return {
            "valid": False,
            "errors": [
                f"Insufficient leave balance. Available: {remaining_days}, "
                f"requested: {leave_days}. Please contact HR about "
                "Leave Without Pay (LOP) or other available options."
            ],
        }

    existing_requests = _load_csv("leave_requests.csv")

    for request in existing_requests:
        if request["employee_id"].strip().upper() != employee_id:
            continue

        if request["status"].strip().lower() not in {"pending", "approved"}:
            continue

        try:
            existing_start = _parse_date(request["start_date"])
            existing_end = _parse_date(request["end_date"])
        except (ValueError, TypeError, AttributeError):
            continue

        if existing_start > existing_end:
            continue

        if start <= existing_end and end >= existing_start:
            return {
                "valid": False,
                "errors": [
                    f"Dates overlap with existing request "
                    f"{request['request_id']} ({request['status']})."
                ],
            }

    return {
        "valid": True,
        "employee_id": employee_id,
        "employee_name": employee["employee_name"],
        "policy_id": policy["policy_id"],
        "leave_type": policy["leave_type"],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "leave_days": leave_days,
        "remaining_days": remaining_days,
        "reason": reason,
        "manager_id": approver_id,
        "approval_route": approval_route,
        "requires_hr_approval": is_past_request,
        "sandwich_rule": sandwich_rule,
    }


def _safe_validate_leave_request(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
) -> dict:
    """Return helpful validation errors for expected data failures."""
    try:
        return _validate_leave_request(
            employee_id,
            leave_type,
            start_date,
            end_date,
            reason,
        )
    except DATA_ERROR_TYPES:
        return {
            "valid": False,
            "errors": [
                "Leave data is unavailable or invalid. "
                "Please contact HR or try again later."
            ],
        }


@tool
def get_leave_balance(employee_id: str, requester_id: str) -> dict:
    """Get leave balances for an employee.

    Employees can view their own balances. Managers can view direct
    reports. HR can view all active employees.
    """
    try:
        employee_id = str(employee_id or "").strip().upper()
        requester_id = str(requester_id or "").strip().upper()

        if not requester_id:
            return {"error": "Authentication is required to view leave balances."}

        if not employee_id:
            return {"error": "Employee ID is required."}

        if not can_access_employee(requester_id, employee_id):
            return {"error": "You are not authorized to view this employee's leave balance."}

        balances = _load_csv("leave_balances.csv")
        policies = _load_csv("leave_policies.csv")

        policy_map = {
            policy["policy_id"]: policy["leave_type"]
            for policy in policies
        }

        employee_balances = []

        for balance in balances:
            if balance["employee_id"].strip().upper() != employee_id:
                continue

            balance_year = BALANCE_YEAR

            if _uses_client_config():
                balance_year = get_balance_year()

            if int(balance["year"]) != balance_year:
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
            "employee_id": employee_id,
            "year": balance_year,
            "leave_balances": employee_balances,
        }

    except DATA_ERROR_TYPES:
        return {
            "error": (
                "Leave balance data is unavailable or invalid. "
                "Please contact HR or try again later."
            )
        }

@tool
def get_leave_history(employee_id: str, requester_id: str) -> dict:
    """Get leave request history for an authorized employee."""
    employee_id = str(employee_id or "").strip().upper()
    requester_id = str(requester_id or "").strip().upper()

    if not requester_id:
        return {"error": "Authentication is required."}

    if not employee_id:
        return {"error": "Employee ID is required."}

    if not can_access_employee(requester_id, employee_id):
        return {"error": "You are not authorized to view this employee's leave history."}

    try:
        requests = _load_csv("leave_requests.csv")
        policies = _load_csv("leave_policies.csv")

        policy_map = {
            row["policy_id"]: row["leave_type"]
            for row in policies
        }

        history = []

        for request in requests:
            if request["employee_id"].strip().upper() != employee_id:
                continue

            history.append({
                "request_id": request["request_id"],
                "leave_type": policy_map.get(request["policy_id"], "Unknown"),
                "start_date": request["start_date"],
                "end_date": request["end_date"],
                "leave_days": int(request["leave_days"]),
                "reason": request["reason"],
                "status": request["status"],
                "applied_at": request["applied_at"],
                "decision_at": request["decision_at"],
            })

        return {
            "employee_id": employee_id,
            "leave_history": history,
        }

    except DATA_ERROR_TYPES:
        return {"error": "Leave history is unavailable. Please contact HR."}

@tool
def check_leave_rules(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
) -> dict:
    """Validate an employee leave request. Python calculates all leave days."""
    return _safe_validate_leave_request(
        employee_id,
        leave_type,
        start_date,
        end_date,
        reason,
    )


@tool
def request_manager_approval(
    employee_id: str,
    leave_type: str,
    start_date: str,
    end_date: str,
    reason: str,
) -> dict:
    """Validate and save a leave request as Pending for manager or HR approval."""

    validation = _safe_validate_leave_request(
        employee_id,
        leave_type,
        start_date,
        end_date,
        reason,
    )

    if not validation["valid"]:
        return validation

    try:
        requests = _load_csv("leave_requests.csv")

        request_id = f"LR{uuid.uuid4().hex[:10].upper()}"

        while any(row["request_id"] == request_id for row in requests):
            request_id = f"LR{uuid.uuid4().hex[:10].upper()}"

        requests.append({
            "request_id": request_id,
            "employee_id": validation["employee_id"],
            "policy_id": validation["policy_id"],
            "start_date": validation["start_date"],
            "end_date": validation["end_date"],
            "leave_days": str(validation["leave_days"]),
            "reason": validation["reason"],
            "status": "Pending",
            "manager_id": validation["manager_id"],
            "applied_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "decision_at": "",
        })

        _write_csv(
            "leave_requests.csv",
            requests,
            list(requests[0].keys()),
        )

        return {
            "status": "pending_approval",
            "request_id": request_id,
            "employee_id": validation["employee_id"],
            "leave_type": validation["leave_type"],
            "leave_days": validation["leave_days"],
            "approver_id": validation["manager_id"],
            "approval_route": validation["approval_route"],
            "message": "Leave request saved. Manager or HR approval is required.",
        }

    except DATA_ERROR_TYPES:
        return {
            "error": (
                "The leave request could not be saved because leave data "
                "is unavailable or invalid. Please try again or contact HR."
            )
        }


@tool
def record_leave(request_id: str) -> dict:
    """Finalize a pending leave request after human approval in LangGraph."""

    try:
        request_id = str(request_id or "").strip()

        if not request_id:
            return {"error": "Request ID is required."}

        requests = _load_csv("leave_requests.csv")
        balances = _load_csv("leave_balances.csv")

        request = next(
            (row for row in requests if row["request_id"] == request_id),
            None,
        )

        if request is None:
            return {"error": "Leave request was not found."}

        if request["status"] != "Pending":
            return {
                "error": (
                    f"Request cannot be approved because its status is "
                    f"{request['status']}."
                )
            }

        employee_id = request["employee_id"].strip().upper()
        policy_id = request["policy_id"]
        leave_days = int(request["leave_days"])

        employee = next(
            (
                row for row in _load_csv("employees.csv")
                if row["employee_id"].strip().upper() == employee_id
            ),
            None,
        )

        if employee is None or employee["is_active"].strip().lower() != "true":
            return {"error": "Employee is missing or inactive."}

        balance_year = BALANCE_YEAR

        if _uses_client_config():
            balance_year = get_balance_year()

        balance = next(
            (
                row for row in balances
                if row["employee_id"].strip().upper() == employee_id
                and row["policy_id"] == policy_id
                and int(row["year"]) == balance_year
            ),
            None,
        )

        if balance is None:
            return {"error": "Leave balance record was not found."}

        remaining = int(balance["remaining_days"])

        if leave_days <= 0 or remaining < 0 or leave_days > remaining:
            return {
                "error": (
                    "Leave balance changed. Approval cannot be recorded. "
                    "Please contact HR."
                )
            }

        balance["used_days"] = str(int(balance["used_days"]) + leave_days)
        balance["remaining_days"] = str(remaining - leave_days)

        request["status"] = "Approved"
        request["decision_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        _write_approval_updates(balances, requests)

        return {
            "status": "success",
            "request_id": request_id,
            "employee_id": employee_id,
            "leave_days": leave_days,
            "remaining_days": int(balance["remaining_days"]),
            "approved_by": request["manager_id"],
            "message": "Leave request approved and balance updated.",
        }

    except DATA_ERROR_TYPES:
        return {
            "error": (
                "Leave approval could not be recorded because required data "
                "is unavailable or invalid. Please contact HR."
            )
        }


def reject_leave_request(request_id: str) -> dict:
    """Mark a pending leave request as rejected without changing its balance."""

    try:
        request_id = str(request_id or "").strip()

        if not request_id:
            return {"error": "Request ID is required."}

        requests = _load_csv("leave_requests.csv")

        request = next(
            (row for row in requests if row["request_id"] == request_id),
            None,
        )

        if request is None:
            return {"error": "Leave request was not found."}

        if request["status"] != "Pending":
            return {"error": "Only pending requests can be rejected."}

        request["status"] = "Rejected"
        request["decision_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        _write_csv(
            "leave_requests.csv",
            requests,
            list(requests[0].keys()),
        )

        return {
            "status": "rejected",
            "request_id": request_id,
            "message": "Leave request rejected. No leave balance was deducted.",
        }

    except DATA_ERROR_TYPES:
        return {
            "error": (
                "The leave request could not be rejected because required "
                "data is unavailable or invalid. Please contact HR."
            )
        }
        