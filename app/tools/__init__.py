"""Your agent's tools (Days 6-7). Add each new tool to TOOLS."""

from app.tools.example_tool import lookup_record, send_message
from app.tools.leave_tools import get_leave_balance

TOOLS = [
    lookup_record,
    send_message,
    get_leave_balance,
]

# Tools that change something in the real world need a human "yes" first.
NEEDS_APPROVAL = {"send_message"}
