import pytest
from app.tools import leave_tools
import json

from app.tools.example_tool import lookup_record, send_message
from app.tools.leave_tools import get_leave_balance
from app.tools.business_tools import (
    check_holiday,
    search_leave_policy,
    simulate_payment,
)

def test_lookup_finds_by_city():
    hits = json.loads(lookup_record.invoke({"query": "Hyderabad"}))
    assert hits, "expected at least one record in Hyderabad"
    assert all(h["city"] == "Hyderabad" for h in hits)
    assert len(hits) <= 5


def test_lookup_empty_query_returns_nothing():
    assert lookup_record.invoke({"query": "  "}) == "[]"


def test_send_message_is_demo_only():
    assert "(demo)" in send_message.invoke({"to": "Ravi", "text": "hello"})


def test_get_leave_balance_valid_employee():
    result = get_leave_balance.invoke({"employee_id": "EMP006"})

    assert result["employee_id"] == "EMP006"
    assert result["year"] == 2026
    assert len(result["leave_balances"]) == 3

    casual_leave = next(
        item for item in result["leave_balances"]
        if item["leave_type"] == "Casual"
    )
    assert casual_leave["remaining_days"] == 9


def test_get_leave_balance_unknown_employee():
    result = get_leave_balance.invoke({"employee_id": "EMP999"})

    assert result["employee_id"] == "EMP999"
    assert result["year"] == 2026
    assert result["leave_balances"] == []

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


def test_simulate_payment_success():
    result = simulate_payment.invoke({
        "employee_id": "EMP001",
        "amount": 1500,
        "description": "Demo salary adjustment",
    })

    assert result["status"] == "simulation_only"
    assert result["amount"] == 1500
    assert "No real money was transferred" in result["message"]


def test_simulate_payment_invalid_amount():
    result = simulate_payment.invoke({
        "employee_id": "EMP001",
        "amount": -100,
        "description": "Demo payment",
    })

    assert "error" in result

def test_search_leave_policy_full_leave_type():
    result = search_leave_policy.invoke({"query": "Casual Leave"})

    assert len(result) == 1
    assert result[0]["leave_type"] == "Casual"
