"""Tool registry for the Leave and Attendance Assistant."""

from app.tools.example_tool import lookup_record, send_message
from app.tools.leave_tools import get_leave_balance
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
]

# Tools that can cause real-world effects need human approval first.
NEEDS_APPROVAL = {"send_message"}
