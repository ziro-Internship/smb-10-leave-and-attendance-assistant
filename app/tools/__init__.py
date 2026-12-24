"""Tool registry for the Leave and Attendance Assistant."""

from app.tools.example_tool import lookup_record, send_message
from app.tools.leave_tools import (
    check_leave_rules,
    get_leave_balance,
    record_leave,
    request_manager_approval,
)
from app.tools.business_tools import (
    check_holiday,
    search_holidays,
    search_leave_policy,
    simulate_payment,
)

TOOLS = [
    lookup_record,
    send_message,
    get_leave_balance,
    check_holiday,
    search_holidays,
    search_leave_policy,
    simulate_payment,
    check_leave_rules,
    request_manager_approval,
    record_leave,
]

# Sensitive actions must be approved by a human before execution.
NEEDS_APPROVAL = {
    "send_message",
    "request_manager_approval",
    "record_leave",
}
