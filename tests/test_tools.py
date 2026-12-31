import csv
import json

import pytest

import app.tools.leave_tools as leave_tools

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from datetime import date

from app.graph import build_graph
from app.tools.example_tool import lookup_record, send_message
from app.tools.leave_tools import get_leave_balance
from app.tools.business_tools import (
    check_holiday,
    search_leave_policy,
    get_attendance_summary,
)

class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 29)

def test_lookup_finds_by_city():
    hits = json.loads(lookup_record.invoke({"query": "Hyderabad"}))
    assert hits, "expected at least one record in Hyderabad"
    assert all(h["city"] == "Hyderabad" for h in hits)
    assert len(hits) <= 5


def test_lookup_empty_query_returns_nothing():
    assert lookup_record.invoke({"query": "  "}) == "[]"


def test_send_message_is_demo_only():
    assert "(demo)" in send_message.invoke({"to": "Ravi", "text": "hello"})


def test_get_leave_balance_valid_employee(tmp_path, monkeypatch):
    (tmp_path / "employees.csv").write_text(
        "employee_id,role,manager_id,is_active\n"
        "EMP006,Employee,EMP003,true\n",
        encoding="utf-8",
    )
        
    (tmp_path / "leave_balances.csv").write_text(
        "employee_id,policy_id,year,total_days,used_days,remaining_days\n"
        "EMP006,POL001,2026,12,3,9\n"
        "EMP006,POL002,2026,10,0,10\n"
        "EMP006,POL003,2026,15,0,15\n",
        encoding="utf-8",
    )

    (tmp_path / "leave_policies.csv").write_text(
        "policy_id,leave_type\n"
        "POL001,Casual\n"
        "POL002,Sick\n"
        "POL003,Earned\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = get_leave_balance.invoke({
        "employee_id": "EMP006",
        "requester_id": "EMP006",
    })

    assert result["employee_id"] == "EMP006"
    assert result["year"] == 2026
    assert len(result["leave_balances"]) == 3

    casual_leave = next(
        item for item in result["leave_balances"]
        if item["leave_type"] == "Casual"
    )
    assert casual_leave["remaining_days"] == 9


def test_get_leave_balance_unknown_employee(tmp_path, monkeypatch):
    (tmp_path / "employees.csv").write_text(
        "employee_id,role,manager_id,is_active\n"
        "EMP006,Employee,EMP003,true\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = get_leave_balance.invoke({
        "employee_id": "EMP999",
        "requester_id": "EMP006",
    })

    assert "error" in result
    assert "not authorized" in result["error"]

def test_load_csv_reads_records(tmp_path, monkeypatch):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "employee_id,year\nEMP001,2026\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = leave_tools._load_csv("sample.csv")

    assert result == [{"employee_id": "EMP001", "year": "2026"}]


def test_load_csv_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    with pytest.raises(FileNotFoundError):
        leave_tools._load_csv("missing.csv")


def test_check_holiday_found():
    result = check_holiday.invoke({"holiday_date": "2026-01-26"})

    assert result["is_holiday"] is True
    assert result["holiday_name"] == "Republic Day"


def test_check_holiday_not_found():
    result = check_holiday.invoke({"holiday_date": "2026-01-02"})

    assert result["is_holiday"] is False


def test_check_holiday_invalid_date():
    result = check_holiday.invoke({"holiday_date": "invalid-date"})

    assert "error" in result


def test_search_leave_policy_found():
    result = search_leave_policy.invoke({"query": "Casual"})

    assert len(result) == 1
    assert result[0]["leave_type"] == "Casual"
    assert result[0]["annual_limit"] == 12
    assert result[0]["requires_approval"] is True


def test_search_leave_policy_no_matches():
    result = search_leave_policy.invoke({
        "query": "NonexistentPolicy123"
    })

    assert result == [
        {"message": "No matching leave policies found."}
    ]


def test_search_leave_policy_empty_query():
    assert search_leave_policy.invoke({"query": "   "}) == []


def setup_attendance_test_data(monkeypatch, tmp_path):
    """Create isolated employee and attendance CSV files."""
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    write_test_csv(
        tmp_path,
        "employees.csv",
        [
            "employee_id", "employee_name", "role",
            "manager_id", "is_active",
        ],
        [
            {
                "employee_id": "EMPTEST",
                "employee_name": "Test Employee",
                "role": "Employee",
                "manager_id": "MGRTEST",
                "is_active": "true",
            },
            {
                "employee_id": "MGRTEST",
                "employee_name": "Test Manager",
                "role": "Manager",
                "manager_id": "",
                "is_active": "true",
            },
            {
                "employee_id": "EMPINACTIVE",
                "employee_name": "Inactive Employee",
                "role": "Employee",
                "manager_id": "MGRTEST",
                "is_active": "false",
            },
        ],
    )

    write_test_csv(
        tmp_path,
        "attendance_records.csv",
        [
            "attendance_id", "employee_id", "attendance_date",
            "status", "check_in", "check_out",
        ],
        [
            {
                "attendance_id": "A001",
                "employee_id": "EMPTEST",
                "attendance_date": "2026-12-01",
                "status": "Present",
                "check_in": "09:00",
                "check_out": "18:00",
            },
            {
                "attendance_id": "A002",
                "employee_id": "EMPTEST",
                "attendance_date": "2026-12-02",
                "status": "Absent",
                "check_in": "",
                "check_out": "",
            },
            {
                "attendance_id": "A003",
                "employee_id": "EMPTEST",
                "attendance_date": "2026-12-03",
                "status": "Late",
                "check_in": "10:00",
                "check_out": "18:00",
            },
            {
                "attendance_id": "A004",
                "employee_id": "EMPTEST",
                "attendance_date": "2026-12-04",
                "status": "On Leave",
                "check_in": "",
                "check_out": "",
            },
        ],
    )

def test_attendance_summary_counts_all_statuses(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "EMPTEST",
        "requester_id": "EMPTEST",
    })

    assert result["total_records"] == 4
    assert result["present_days"] == 1
    assert result["absent_days"] == 1
    assert result["late_days"] == 1
    assert result["on_leave_days"] == 1
    assert result["other_status_days"] == 0


def test_attendance_summary_filters_date_range(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "EMPTEST",
        "requester_id": "EMPTEST",
        "start_date": "2026-12-02",
        "end_date": "2026-12-03",
    })

    assert result["total_records"] == 2
    assert result["absent_days"] == 1
    assert result["late_days"] == 1


def test_attendance_summary_rejects_unknown_employee(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "UNKNOWN",
        "requester_id": "EMPTEST",
    })

    assert "error" in result


def test_attendance_summary_rejects_inactive_employee(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "EMPINACTIVE",
        "requester_id": "EMPTEST",
    })

    assert "error" in result


def test_attendance_summary_rejects_invalid_date(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "EMPTEST",
        "requester_id": "EMPTEST",
        "start_date": "invalid-date",
    })

    assert "error" in result


def test_attendance_summary_rejects_reversed_date_range(monkeypatch, tmp_path):
    setup_attendance_test_data(monkeypatch, tmp_path)

    result = get_attendance_summary.invoke({
        "employee_id": "EMPTEST",
        "requester_id": "EMPTEST",
        "start_date": "2026-12-04",
        "end_date": "2026-12-01",
    })

    assert "error" in result

def test_search_leave_policy_full_leave_type():
    result = search_leave_policy.invoke({"query": "Casual Leave"})

    assert len(result) == 1
    assert result[0]["leave_type"] == "Casual"


def write_test_csv(directory, filename, fieldnames, rows):
    """Create an isolated CSV file for leave tests."""
    path = directory / filename

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def setup_day11_test_data(monkeypatch, tmp_path):
    """Set up isolated employee, policy, balance, and request records."""
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    write_test_csv(
        tmp_path,
        "employees.csv",
        [
            "employee_id", "employee_name", "email", "role",
            "manager_id", "department", "joining_date", "is_active",
        ],
        [
            {
                "employee_id": "EMPTEST",
                "employee_name": "Test Employee",
                "email": "employee@test.com",
                "role": "Employee",
                "manager_id": "MGRTEST",
                "department": "Testing",
                "joining_date": "2024-01-01",
                "is_active": "true",
            },
            {
                "employee_id": "MGRTEST",
                "employee_name": "Test Manager",
                "email": "manager@test.com",
                "role": "Manager",
                "manager_id": "",
                "department": "Testing",
                "joining_date": "2020-01-01",
                "is_active": "true",
            },
            {
                "employee_id": "HRTEST",
                "employee_name": "Test HR",
                "email": "hr@test.com",
                "role": "HR",
                "manager_id": "",
                "department": "HR",
                "joining_date": "2020-01-01",
                "is_active": "true",
            },
        ],
    )

    write_test_csv(
        tmp_path,
        "leave_policies.csv",
        [
            "policy_id", "leave_type", "requires_approval",
            "notice_days", "sandwich_rule", "max_consecutive",
        ],
        [
            {
                "policy_id": "POLTEST",
                "leave_type": "Casual",
                "requires_approval": "true",
                "notice_days": "0",
                "sandwich_rule": "true",
                "max_consecutive": "3",
            },
        ],
    )

    write_test_csv(
        tmp_path,
        "leave_balances.csv",
        [
            "employee_id", "policy_id", "year",
            "total_days", "used_days", "remaining_days",
        ],
        [
            {
                "employee_id": "EMPTEST",
                "policy_id": "POLTEST",
                "year": "2026",
                "total_days": "12",
                "used_days": "2",
                "remaining_days": "10",
            },
        ],
    )

    write_test_csv(
        tmp_path,
        "leave_requests.csv",
        [
            "request_id", "employee_id", "policy_id",
            "start_date", "end_date", "leave_days", "reason",
            "status", "manager_id", "applied_at", "decision_at",
        ],
        [],
    )

    write_test_csv(
        tmp_path,
        "holidays.csv",
        ["holiday_date"],
        [],
    )


def update_test_balance(tmp_path, remaining_days):
    """Change the test employee's remaining balance."""
    balances = leave_tools._load_csv("leave_balances.csv")
    balances[0]["remaining_days"] = str(remaining_days)
    balances[0]["used_days"] = str(12 - remaining_days)

    leave_tools._write_csv(
        "leave_balances.csv",
        balances,
        list(balances[0].keys()),
    )


def test_check_leave_rules_calculates_days_in_python(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    monkeypatch.setattr(leave_tools, "date", FixedDate)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-30",
        "end_date": "2026-12-31",
        "reason": "Personal work",
    })

    assert result["valid"] is True
    assert result["leave_days"] == 2
    assert result["remaining_days"] == 10
    assert result["manager_id"] == "MGRTEST"
    assert result["approval_route"] == "MANAGER"


def test_leave_request_rejects_reversed_dates(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-29",
        "end_date": "2026-12-28",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any(
        "earlier than start date" in error
        for error in result["errors"]
    )


def test_leave_request_rejects_unknown_employee(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "UNKNOWN",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert "Employee ID does not exist." in result["errors"]


def test_past_leave_request_routes_to_hr(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-20",
        "end_date": "2026-12-21",
        "reason": "Past leave correction",
    })

    assert result["valid"] is True
    assert result["approval_route"] == "HR"
    assert result["manager_id"] == "HRTEST"
    assert result["requires_hr_approval"] is True


def test_leave_request_is_pending_before_approval(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    monkeypatch.setattr(leave_tools, "date", FixedDate)

    result = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-30",
        "end_date": "2026-12-31",
        "reason": "Personal work",
    })

    assert result["status"] == "pending_approval"
    assert result["approver_id"] == "MGRTEST"

    requests = leave_tools._load_csv("leave_requests.csv")
    balances = leave_tools._load_csv("leave_balances.csv")

    assert len(requests) == 1
    assert requests[0]["status"] == "Pending"
    assert balances[0]["used_days"] == "2"
    assert balances[0]["remaining_days"] == "10"


def test_approved_leave_updates_balance(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    pending = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    result = leave_tools.record_leave.invoke({
        "request_id": pending["request_id"],
    })

    assert result["status"] == "success"
    assert result["leave_days"] == 2
    assert result["remaining_days"] == 8

    requests = leave_tools._load_csv("leave_requests.csv")
    balances = leave_tools._load_csv("leave_balances.csv")

    assert requests[0]["status"] == "Approved"
    assert balances[0]["used_days"] == "4"
    assert balances[0]["remaining_days"] == "8"


def test_record_leave_restores_balance_if_request_write_fails(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    pending = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    balance_path = tmp_path / "leave_balances.csv"
    request_path = tmp_path / "leave_requests.csv"

    original_balance = balance_path.read_bytes()
    original_request = request_path.read_bytes()

    real_replace = leave_tools.os.replace
    replace_calls = 0

    def fail_second_replace(source, destination):
        nonlocal replace_calls
        replace_calls += 1

        if replace_calls == 2:
            raise OSError("Simulated request file write failure")

        return real_replace(source, destination)

    monkeypatch.setattr(leave_tools.os, "replace", fail_second_replace)

    result = leave_tools.record_leave.invoke({
        "request_id": pending["request_id"],
    })

    assert "error" in result
    assert "could not be recorded" in result["error"]

    assert balance_path.read_bytes() == original_balance
    assert request_path.read_bytes() == original_request


def test_rejected_leave_does_not_update_balance(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    pending = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    result = leave_tools.reject_leave_request(
        pending["request_id"]
    )

    assert result["status"] == "rejected"

    requests = leave_tools._load_csv("leave_requests.csv")
    balances = leave_tools._load_csv("leave_balances.csv")

    assert requests[0]["status"] == "Rejected"
    assert balances[0]["used_days"] == "2"
    assert balances[0]["remaining_days"] == "10"


def test_approved_request_cannot_be_recorded_twice(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    pending = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    request_id = pending["request_id"]

    first_result = leave_tools.record_leave.invoke({
        "request_id": request_id,
    })

    second_result = leave_tools.record_leave.invoke({
        "request_id": request_id,
    })

    assert first_result["status"] == "success"
    assert "error" in second_result

    balances = leave_tools._load_csv("leave_balances.csv")

    assert balances[0]["used_days"] == "4"
    assert balances[0]["remaining_days"] == "8"


# Day 13: balance edge cases

def test_zero_leave_balance_returns_helpful_error(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    update_test_balance(tmp_path, 0)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any("zero" in error.lower() for error in result["errors"])
    assert any("LOP" in error for error in result["errors"])


def test_insufficient_leave_balance_returns_helpful_error(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    update_test_balance(tmp_path, 1)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any("Insufficient leave balance" in error for error in result["errors"])
    assert any("LOP" in error for error in result["errors"])


def test_negative_leave_balance_is_rejected(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    update_test_balance(tmp_path, -1)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any("negative" in error.lower() for error in result["errors"])


def test_invalid_date_format_is_rejected(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "28-12-2026",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any("Invalid date" in error for error in result["errors"])


def test_weekend_only_leave_is_rejected(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    policies = leave_tools._load_csv("leave_policies.csv")
    policies[0]["sandwich_rule"] = "false"

    leave_tools._write_csv(
        "leave_policies.csv",
        policies,
        list(policies[0].keys()),
    )

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-19",
        "end_date": "2026-12-20",
        "reason": "Weekend request",
    })

    assert result["valid"] is False
    assert any(
        "no eligible leave days" in error
        for error in result["errors"]
    )


def test_holiday_only_leave_is_rejected(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    policies = leave_tools._load_csv("leave_policies.csv")
    policies[0]["sandwich_rule"] = "false"

    leave_tools._write_csv(
        "leave_policies.csv",
        policies,
        list(policies[0].keys()),
    )

    write_test_csv(
        tmp_path,
        "holidays.csv",
        ["holiday_date"],
        [{"holiday_date": "2026-12-28"}],
    )

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-28",
        "reason": "Holiday request",
    })

    assert result["valid"] is False
    assert any(
        "no eligible leave days" in error
        for error in result["errors"]
    )


def test_overlapping_pending_leave_request_is_rejected(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    write_test_csv(
        tmp_path,
        "leave_requests.csv",
        [
            "request_id", "employee_id", "policy_id",
            "start_date", "end_date", "leave_days", "reason",
            "status", "manager_id", "applied_at", "decision_at",
        ],
        [{
            "request_id": "LR-EXISTING",
            "employee_id": "EMPTEST",
            "policy_id": "POLTEST",
            "start_date": "2026-12-28",
            "end_date": "2026-12-29",
            "leave_days": "2",
            "reason": "Existing request",
            "status": "Pending",
            "manager_id": "MGRTEST",
            "applied_at": "",
            "decision_at": "",
        }],
    )

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-29",
        "end_date": "2026-12-30",
        "reason": "Another request",
    })

    assert result["valid"] is False
    assert any(
        "overlap" in error.lower()
        for error in result["errors"]
    )


# Day 13: missing and malformed data handling

def test_is_active_employee_missing_file_returns_false(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    assert leave_tools.is_active_employee("EMP006") is False


def test_check_leave_rules_missing_employee_file_returns_error(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = leave_tools.check_leave_rules.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any(
        "data is unavailable" in error
        for error in result["errors"]
    )


def test_get_leave_balance_missing_file_returns_error(tmp_path, monkeypatch):
    (tmp_path / "employees.csv").write_text(
        "employee_id,role,manager_id,is_active\n"
        "EMP006,Employee,EMP003,true\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = get_leave_balance.invoke({
        "employee_id": "EMP006",
        "requester_id": "EMP006",
    })

    assert "error" in result
    assert "unavailable" in result["error"]

def test_request_manager_approval_missing_request_file_returns_error(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)
    (tmp_path / "leave_requests.csv").unlink()

    result = leave_tools.request_manager_approval.invoke({
        "employee_id": "EMPTEST",
        "leave_type": "Casual",
        "start_date": "2026-12-28",
        "end_date": "2026-12-29",
        "reason": "Personal work",
    })

    assert result["valid"] is False
    assert any(
        "data is unavailable" in error.lower()
        for error in result["errors"]
    )


def test_record_leave_missing_file_returns_error(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = leave_tools.record_leave.invoke({
        "request_id": "LR-MISSING",
    })

    assert "error" in result
    assert "unavailable" in result["error"]


def test_reject_leave_request_missing_file_returns_error(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(leave_tools, "DATA_DIR", tmp_path)

    result = leave_tools.reject_leave_request("LR-MISSING")

    assert "error" in result
    assert "unavailable" in result["error"]


class LeaveRequestLLM:
    """Fake LLM that requests leave approval, then returns a final response."""

    def __init__(self, requested_employee_id="EMPTEST"):
        self.requested_employee_id = requested_employee_id

    def bind_tools(self, tools):
        self.tool_names = [tool.name for tool in tools]
        return self

    def invoke(self, messages):
        if any(isinstance(message, ToolMessage) for message in messages):
            return AIMessage(
                content=(
                    '{"status":"success",'
                    '"message":"Leave request workflow completed",'
                    '"data":{}}'
                )
            )

        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "request_manager_approval",
                    "args": {
                        "employee_id": self.requested_employee_id,
                        "leave_type": "Casual",
                        "start_date": "2026-12-28",
                        "end_date": "2026-12-29",
                        "reason": "Personal work",
                    },
                    "id": "leave_call_1",
                }
            ],
        )


def test_graph_pauses_and_records_leave_after_approval(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    llm = LeaveRequestLLM()
    graph = build_graph(llm)

    config = {"configurable": {"thread_id": "leave-approval-test"}}

    out = graph.invoke(
        {
            "messages": [HumanMessage(content="Apply for casual leave")],
            "authenticated_employee_id": "EMPTEST",
        },
        config,
    )

    assert out["pending_action"]["type"] == "leave_approval"
    assert out["pending_action"]["employee_id"] == "EMPTEST"
    assert out["pending_action"]["leave_days"] == 2
    assert out["__interrupt__"]

    requests = leave_tools._load_csv("leave_requests.csv")
    assert len(requests) == 1
    assert requests[0]["status"] == "Pending"

    balances_before = leave_tools._load_csv("leave_balances.csv")
    assert balances_before[0]["used_days"] == "2"
    assert balances_before[0]["remaining_days"] == "10"

    out = graph.invoke(Command(resume="approve"), config)

    requests = leave_tools._load_csv("leave_requests.csv")
    balances_after = leave_tools._load_csv("leave_balances.csv")

    assert requests[0]["status"] == "Approved"
    assert balances_after[0]["used_days"] == "4"
    assert balances_after[0]["remaining_days"] == "8"
    assert out.get("pending_action") is None


def test_authenticated_employee_id_overrides_spoofed_leave_request(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    llm = LeaveRequestLLM(requested_employee_id="EMPOTHER")
    graph = build_graph(llm)

    config = {
        "configurable": {
            "thread_id": "authenticated-identity-test"
        }
    }

    out = graph.invoke(
        {
            "messages": [
                HumanMessage(content="Apply for casual leave")
            ],
            "authenticated_employee_id": "EMPTEST",
        },
        config,
    )

    assert out["pending_action"]["employee_id"] == "EMPTEST"

    requests = leave_tools._load_csv("leave_requests.csv")

    assert len(requests) == 1
    assert requests[0]["employee_id"] == "EMPTEST"
    assert requests[0]["status"] == "Pending"


def test_graph_rejection_does_not_change_leave_balance(
    monkeypatch, tmp_path
):
    setup_day11_test_data(monkeypatch, tmp_path)

    graph = build_graph(LeaveRequestLLM())
    config = {
        "configurable": {
            "thread_id": "leave-rejection-test"
        }
    }

    out = graph.invoke(
        {
            "messages": [
                HumanMessage(content="Apply for casual leave")
            ],
            "authenticated_employee_id": "EMPTEST",
        },
        config,
    )

    assert out["pending_action"]["type"] == "leave_approval"
    assert out["__interrupt__"]

    out = graph.invoke(Command(resume="reject"), config)

    requests = leave_tools._load_csv("leave_requests.csv")
    balances = leave_tools._load_csv("leave_balances.csv")

    assert requests[0]["status"] == "Rejected"
    assert balances[0]["used_days"] == "2"
    assert balances[0]["remaining_days"] == "10"
    assert out.get("pending_action") is None

def test_record_leave_is_not_exposed_to_the_llm():
    llm = LeaveRequestLLM()
    build_graph(llm)

    assert "record_leave" not in llm.tool_names
    assert "request_manager_approval" in llm.tool_names


class NoToolCallLLM:
    """Fake LLM that responds without requesting any tools."""

    def __init__(self, response):
        self.response = response
        self.calls = 0

    def bind_tools(self, tools):
        self.tool_names = [tool.name for tool in tools]
        return self

    def invoke(self, messages):
        self.calls += 1

        if self.calls == 1:
            return AIMessage(content=self.response)

        return AIMessage(
            content=(
                '{"status":"info",'
                f'"message":{json.dumps(self.response)},'
                '"data":{}}'
            )
        )


@pytest.mark.parametrize(
    "user_message",
    [
        "Cancel my leave request.",
        "Never mind.",
        "వద్దు, leave cancel చేయండి.",
        "Leave nahi chahiye, cancel karo.",
    ],
)
def test_graph_cancellation_does_not_create_leave_request(
    monkeypatch, tmp_path, user_message
):
    setup_day11_test_data(monkeypatch, tmp_path)

    llm = NoToolCallLLM("Okay, I will not submit a leave request.")
    graph = build_graph(llm)

    out = graph.invoke(
        {"messages": [HumanMessage(content=user_message)]},
        {"configurable": {"thread_id": "cancel-test-" + str(len(user_message))}},
    )

    assert out.get("pending_action") is None
    assert llm.calls == 2
    assert leave_tools._load_csv("leave_requests.csv") == []


@pytest.mark.parametrize(
    "user_message",
    [
        "I need leave.",
        "Please apply for leave.",
        "నాకు సెలవు కావాలి.",
        "Mujhe leave chahiye.",
    ],
)
def test_graph_vague_leave_request_does_not_submit(
    monkeypatch, tmp_path, user_message
):
    setup_day11_test_data(monkeypatch, tmp_path)

    llm = NoToolCallLLM("Please provide your leave type, dates, and reason.")
    graph = build_graph(llm)

    out = graph.invoke(
        {"messages": [HumanMessage(content=user_message)]},
        {"configurable": {"thread_id": "clarification-test-" + str(len(user_message))}},
    )

    assert out.get("pending_action") is None
    assert llm.calls == 2
    assert leave_tools._load_csv("leave_requests.csv") == []
