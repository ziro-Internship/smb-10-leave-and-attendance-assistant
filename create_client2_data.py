
import csv
from pathlib import Path

DATA_DIR = Path("data/client2")
DATA_DIR.mkdir(parents=True, exist_ok=True)

datasets = {
    "employees.csv": [
        ["employee_id", "employee_name", "email", "role", "manager_id", "department", "joining_date", "is_active"],
        ["MHA001", "Aarav Deshmukh", "aarav@example.com", "employee", "MHA002", "Operations", "2024-06-10", "true"],
        ["MHA002", "Meera Kulkarni", "meera@example.com", "manager", "", "Operations", "2022-03-15", "true"],
        ["MHA003", "Rohan Patil", "rohan@example.com", "HR", "", "Human Resources", "2021-08-01", "true"],
    ],
    "leave_policies.csv": [
        ["policy_id", "leave_type", "annual_limit", "requires_approval", "description", "sandwich_rule", "max_consecutive", "notice_days", "carry_forward_max"],
        ["MHA_POL001", "Casual", "12", "true", "Personal and urgent leave", "true", "3", "2", "0"],
        ["MHA_POL002", "Sick", "10", "true", "Medical leave", "false", "5", "0", "0"],
        ["MHA_POL003", "Earned", "18", "true", "Planned annual leave", "true", "15", "7", "30"],
    ],
    "leave_balances.csv": [
        ["balance_id", "employee_id", "policy_id", "total_days", "used_days", "remaining_days", "year"],
        ["MHA_BAL001", "MHA001", "MHA_POL001", "12", "2", "10", "2026"],
        ["MHA_BAL002", "MHA001", "MHA_POL002", "10", "1", "9", "2026"],
        ["MHA_BAL003", "MHA001", "MHA_POL003", "18", "4", "14", "2026"],
    ],
    "leave_requests.csv": [
        ["request_id", "employee_id", "policy_id", "start_date", "end_date", "leave_days", "reason", "status", "manager_id", "applied_at", "decision_at"],
        ["MHA_LR001", "MHA001", "MHA_POL001", "2026-12-10", "2026-12-10", "1", "Personal work", "Approved", "MHA002", "2026-12-01 10:00:00", "2026-12-01 11:00:00"],
        ["MHA_LR002", "MHA001", "MHA_POL002", "2026-12-28", "2026-12-29", "2", "Medical rest", "Pending", "MHA002", "2026-12-27 09:00:00", ""],
    ],
    "attendance_records.csv": [
        ["attendance_id", "employee_id", "attendance_date", "status", "check_in", "check_out"],
        ["MHA_ATT001", "MHA001", "2026-12-21", "Present", "09:00:00", "18:00:00"],
        ["MHA_ATT002", "MHA001", "2026-12-22", "Present", "09:10:00", "18:00:00"],
        ["MHA_ATT003", "MHA001", "2026-12-23", "Absent", "", ""],
        ["MHA_ATT004", "MHA002", "2026-12-21", "Present", "09:00:00", "18:00:00"],
        ["MHA_ATT005", "MHA003", "2026-12-21", "Present", "09:00:00", "18:00:00"],
    ],
    "holidays.csv": [
        ["holiday_id", "holiday_name", "holiday_date", "description"],
        ["MHA_HOL001", "Republic Day", "2026-01-26", "National holiday"],
        ["MHA_HOL002", "Maharashtra Day", "2026-05-01", "State foundation day"],
        ["MHA_HOL003", "Independence Day", "2026-08-15", "National holiday"],
        ["MHA_HOL004", "Gandhi Jayanti", "2026-10-02", "National holiday"],
    ],
}

for filename, rows in datasets.items():
    with (DATA_DIR / filename).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerows(rows)

print("Created six Maharashtra client datasets:")
for filename in datasets:
    print(f"  {DATA_DIR / filename}")
