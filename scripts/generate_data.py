"""Generate synthetic SMB-10 leave and attendance data.

Uses Faker for structured records and Groq for fictional leave reasons.
Falls back to predefined fictional reasons if the LLM response is invalid.
All generated records are synthetic and saved as CSV files.
"""

import argparse
import csv
import json
import os
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from dotenv import load_dotenv
from faker import Faker
from langchain_groq import ChatGroq

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

DEPARTMENTS = [
    "Engineering",
    "Human Resources",
    "Finance",
    "Marketing",
    "Operations",
    "Customer Support",
]

POLICIES = [
    ("POL001", "Casual", 12, "Personal work and short breaks."),
    ("POL002", "Sick", 10, "Leave for illness or medical recovery."),
    ("POL003", "Earned", 15, "Planned leave earned through service."),
]

FALLBACK_REASONS = [
    "Need to attend a family function.",
    "Requesting leave for personal work.",
    "Need to visit a government office.",
    "Requesting time off for a family commitment.",
    "Need a day to handle household responsibilities.",
    "Requesting leave for a personal appointment.",
    "Need to attend a relative's wedding.",
    "Requesting leave due to seasonal illness.",
    "Need time to recover from a fever.",
    "Requesting leave for a medical appointment.",
    "Need to accompany a family member to an appointment.",
    "Requesting leave for a family emergency.",
    "Need to travel for an important personal matter.",
    "Requesting a day off for rest and recovery.",
    "Need to attend a school meeting for a family member.",
    "Requesting leave for religious or cultural observances.",
    "Need to complete important documentation work.",
    "Requesting leave to attend a family gathering.",
    "Need time off for a personal commitment.",
    "Requesting leave due to a minor health issue.",
    "Need to travel to my hometown for family work.",
    "Requesting leave for a scheduled check-up.",
    "Need to take care of household matters.",
    "Requesting time off for an urgent personal task.",
    "Need leave to attend an important family event.",
]


def generate_llm_reasons():
    """Ask Groq for fictional reasons, using fallback if its response fails."""

    load_dotenv(ROOT / ".env")

    model_setting = os.getenv("LLM_MODEL", "")
    api_key = os.getenv("GROQ_API_KEY")

    if not model_setting.startswith("groq:") or not api_key:
        print("Groq configuration unavailable. Using fictional fallback reasons.")
        return FALLBACK_REASONS.copy()

    try:
        model_name = model_setting.split(":", 1)[1]

        llm = ChatGroq(
            model=model_name,
            temperature=0.7,
            max_tokens=1200,
        )

        prompt = """
Generate exactly 25 short, fictional leave-request reasons
for a synthetic Indian SMB employee dataset.

Use varied, ordinary scenarios such as family commitments,
personal appointments, illness, rest, and travel.

Return ONLY a JSON array of 25 strings.
Do not include real people's names, phone numbers, addresses,
medical diagnoses, or sensitive personal details.
"""

        response = llm.invoke(prompt)
        content = response.content

        if isinstance(content, list):
            content = "".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )

        content = str(content).strip()

        start = content.find("[")
        end = content.rfind("]")

        if start == -1 or end == -1:
            raise ValueError("Groq did not return a JSON array.")

        reasons = json.loads(content[start:end + 1])

        if (
            not isinstance(reasons, list)
            or len(reasons) < 25
            or not all(isinstance(reason, str) and reason.strip()
                       for reason in reasons[:25])
        ):
            raise ValueError("Groq did not return 25 valid reasons.")

        print("Successfully generated leave reasons using Groq.")
        return [reason.strip()[:200] for reason in reasons[:25]]

    except Exception as error:
        print(f"Groq response unavailable or invalid: {error}")
        print("Using 25 predefined fictional fallback reasons.")
        return FALLBACK_REASONS.copy()


def working_days(start, end, holidays):
    """Count weekdays excluding company holidays."""

    current = start
    count = 0

    while current <= end:
        if current.weekday() < 5 and current not in holidays:
            count += 1
        current += timedelta(days=1)

    return max(count, 1)


def generate_data(rows=25, seed=42):
    fake = Faker("en_IN")
    Faker.seed(seed)
    random.seed(seed)

    reasons = generate_llm_reasons()

    # 1. Employees
    employees = []
    managers = []

    for i in range(1, 5):
        managers.append({
            "employee_id": f"EMP{i:03d}",
            "employee_name": fake.name(),
            "email": f"manager{i}@example.com",
            "role": "manager",
            "manager_id": None,
            "department": random.choice(DEPARTMENTS),
            "joining_date": fake.date_between(
                start_date="-5y", end_date="-1y"
            ).isoformat(),
            "is_active": True,
        })

    employees.extend(managers)

    hr = {
        "employee_id": "EMP005",
        "employee_name": fake.name(),
        "email": "hr@example.com",
        "role": "HR",
        "manager_id": None,
        "department": "Human Resources",
        "joining_date": "2023-01-10",
        "is_active": True,
    }
    employees.append(hr)

    for i in range(1, rows + 1):
        manager = random.choice(managers)

        employees.append({
            "employee_id": f"EMP{i + 5:03d}",
            "employee_name": fake.name(),
            "email": f"employee{i}@example.com",
            "role": "employee",
            "manager_id": manager["employee_id"],
            "department": random.choice(DEPARTMENTS),
            "joining_date": fake.date_between(
                start_date="-4y", end_date="-30d"
            ).isoformat(),
            "is_active": True,
        })

    employee_users = [
        employee for employee in employees
        if employee["role"] == "employee"
    ]

    # 2. Leave policies
    leave_policies = [
        {
            "policy_id": policy[0],
            "leave_type": policy[1],
            "annual_limit": policy[2],
            "requires_approval": True,
            "description": policy[3],
        }
        for policy in POLICIES
    ]

    # 3. Company holidays
    holidays = []
    holiday_dates = set()

    holiday_names = [
        ("New Year's Day", date(2026, 1, 1)),
        ("Republic Day", date(2026, 1, 26)),
        ("Holi", date(2026, 3, 4)),
        ("Good Friday", date(2026, 4, 3)),
        ("Independence Day", date(2026, 8, 15)),
        ("Gandhi Jayanti", date(2026, 10, 2)),
        ("Diwali", date(2026, 11, 8)),
        ("Christmas", date(2026, 12, 25)),
        ("New Year's Day", date(2027, 1, 1)),
        ("Republic Day", date(2027, 1, 26)),
    ]

    for i, (name, holiday_date) in enumerate(holiday_names, 1):
        holidays.append({
            "holiday_id": f"HOL{i:03d}",
            "holiday_name": name,
            "holiday_date": holiday_date.isoformat(),
            "description": "Synthetic company holiday calendar entry.",
        })
        holiday_dates.add(holiday_date)

    # 4. Leave requests
    leave_requests = []
    approved_days = {}

    statuses = (
        ["Approved"] * 10
        + ["Pending"] * 8
        + ["Rejected"] * 7
    )

    request_start = date(2026, 1, 1)
    request_end = date(2026, 11, 30)

    for i, employee in enumerate(employee_users, 1):
        policy = random.choice(leave_policies)
        status = statuses[i - 1]

        start = fake.date_between(
            start_date=request_start,
            end_date=request_end,
        )

        while start.weekday() >= 5 or start in holiday_dates:
            start += timedelta(days=1)

        duration = random.randint(1, 3)
        end = start
        counted = 0

        while counted < duration:
            if end.weekday() < 5 and end not in holiday_dates:
                counted += 1
            if counted < duration:
                end += timedelta(days=1)

        manager_id = employee["manager_id"]

        applied_at = datetime.combine(
            start - timedelta(days=random.randint(2, 15)),
            time(
                random.randint(9, 16),
                random.choice([0, 15, 30, 45]),
            ),
        )

        decision_at = None

        if status != "Pending":
            decision_at = (
                applied_at + timedelta(hours=random.randint(1, 48))
            ).isoformat(sep=" ")

        leave_days = working_days(start, end, holiday_dates)

        leave_requests.append({
            "request_id": f"LR{i:04d}",
            "employee_id": employee["employee_id"],
            "policy_id": policy["policy_id"],
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "leave_days": leave_days,
            "reason": reasons[i - 1],
            "status": status,
            "manager_id": manager_id,
            "applied_at": applied_at.isoformat(sep=" "),
            "decision_at": decision_at,
        })

        if status == "Approved":
            key = (employee["employee_id"], policy["policy_id"])
            approved_days[key] = approved_days.get(key, 0) + leave_days

    # 5. Leave balances
    leave_balances = []

    for employee in employee_users:
        for policy in leave_policies:
            used = approved_days.get(
                (employee["employee_id"], policy["policy_id"]), 0
            )
            total = policy["annual_limit"]

            leave_balances.append({
                "balance_id": f"BAL{len(leave_balances) + 1:04d}",
                "employee_id": employee["employee_id"],
                "policy_id": policy["policy_id"],
                "total_days": total,
                "used_days": used,
                "remaining_days": total - used,
                "year": 2026,
            })

    # 6. Attendance records
    attendance_records = []
    today = date.today()

    attendance_days = []
    current = today - timedelta(days=30)

    while current < today:
        if current.weekday() < 5 and current not in holiday_dates:
            attendance_days.append(current)
        current += timedelta(days=1)

    for employee in employee_users:
        for attendance_date in attendance_days:
            status = random.choices(
                ["Present", "Absent", "On Leave"],
                weights=[88, 5, 7],
            )[0]

            if status == "Present":
                check_in = time(
                    random.randint(8, 10),
                    random.choice([0, 15, 30, 45]),
                )
                check_out = time(
                    random.randint(17, 19),
                    random.choice([0, 15, 30, 45]),
                )
            else:
                check_in = None
                check_out = None

            attendance_records.append({
                "attendance_id": f"ATT{len(attendance_records) + 1:05d}",
                "employee_id": employee["employee_id"],
                "attendance_date": attendance_date.isoformat(),
                "status": status,
                "check_in": check_in.isoformat() if check_in else None,
                "check_out": check_out.isoformat() if check_out else None,
            })

    return {
        "employees": employees,
        "leave_policies": leave_policies,
        "holidays": holidays,
        "leave_balances": leave_balances,
        "leave_requests": leave_requests,
        "attendance_records": attendance_records,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=25)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.rows < 1 or args.rows > 25:
        parser.error("--rows must be between 1 and 25")

    DATA_DIR.mkdir(exist_ok=True)

    tables = generate_data(args.rows, args.seed)

    for table_name, records in tables.items():
        if not records:
            print(f"{table_name}: 0 rows (skipped)")
            continue

        output = DATA_DIR / f"{table_name}.csv"

        with output.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(records[0].keys()),
            )
            writer.writeheader()
            writer.writerows(records)

        print(f"{table_name}: {len(records)} rows")


if __name__ == "__main__":
    main()
