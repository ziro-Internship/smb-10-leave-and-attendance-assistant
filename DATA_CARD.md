# Data Card – Day 4

## What
This dataset contains fictional employee, leave policy, holiday, leave balance, leave request, and attendance records for the SMB-10 Leave & Attendance Assistant.

## How made
- **Python Faker:** Used the `en_IN` locale to generate fictional Indian names and sample details.
- **Random seed:** 42 for reproducible data generation.
- **LLM:** Groq using `openai/gpt-oss-20b` to generate fictional leave request reasons.
- **Generator:** `scripts/generate_data.py`
- **Command:** `python scripts/generate_data.py --rows 25 --seed 42`
- **CSV output:** Python's built-in `csv` module.

## Rows generated

| Dataset | Rows |
|---|---:|
| Employees | 30 |
| Leave policies | 3 |
| Holidays | 10 |
| Leave balances | 75 |
| Leave requests | 25 |
| Attendance records | 550 |
| **Total** | **693** |

## CSV files
- `data/employees.csv`
- `data/leave_policies.csv`
- `data/holidays.csv`
- `data/leave_balances.csv`
- `data/leave_requests.csv`
- `data/attendance_records.csv`

The original `data/sample.json` starter demo file has been preserved and is not part of the generated SMB-10 datasets.

## Real data?
No. All names, email addresses, identifiers, dates, leave requests, and attendance records are fictional. No real employee or company records are used.

## Known gaps
- This is a sample dataset, not a complete representation of a real company's workforce.
- Leave policies and holidays are illustrative and may differ from actual company rules.
- The generated records do not cover every possible leave scenario or attendance exception.
- LLM-generated leave reasons are fictional and may need review before use.
- The dataset does not contain real employee salary information or actual WhatsApp conversations.

## Intended use
This dataset is intended for developing and testing the SMB-10 Leave & Attendance Assistant, including leave balance checks, leave request validation, manager approval workflows, and attendance record handling.
