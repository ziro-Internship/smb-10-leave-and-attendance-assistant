# Data Schema (Day 3)

All data used in this project is synthetic. No real employee information is stored.

## 1. Tables

### 1. employees

Stores basic employee and role information.

| Field | Type | Example | Notes |
|---|---|---|---|
| employee_id | text | EMP001 | Primary key |
| employee_name | text | Ananya Rao | Synthetic name |
| email | text | ananya@example.com | Synthetic email |
| role | text | employee | employee, manager, or HR |
| manager_id | text | EMP002 | References employees.employee_id; nullable for top-level users |
| department | text | Engineering | Employee department |
| joining_date | date | 2025-06-10 | Date of joining |
| is_active | boolean | true | Employment status |

### 2. leave_policies

Stores leave types and their policy limits.

| Field | Type | Example | Notes |
|---|---|---|---|
| policy_id | text | POL001 | Primary key |
| leave_type | text | Casual | Casual, Sick, or Earned |
| annual_limit | integer | 12 | Maximum annual leave days |
| requires_approval | boolean | true | Manager approval required |
| description | text | Personal leave | Policy description |

### 3. holidays

Stores company holidays used when validating leave requests.

| Field | Type | Example | Notes |
|---|---|---|---|
| holiday_id | text | HOL001 | Primary key |
| holiday_name | text | Republic Day | Holiday name |
| holiday_date | date | 2027-01-26 | Holiday date |
| description | text | National holiday | Additional information |

### 4. leave_balances

Stores each employee's available leave balance.

| Field | Type | Example | Notes |
|---|---|---|---|
| balance_id | text | BAL001 | Primary key |
| employee_id | text | EMP001 | References employees.employee_id |
| policy_id | text | POL001 | References leave_policies.policy_id |
| total_days | integer | 12 | Allocated leave days |
| used_days | integer | 3 | Approved and consumed leave |
| remaining_days | integer | 9 | Available leave days |
| year | integer | 2026 | Leave year |

### 5. leave_requests

Stores employee leave applications and manager decisions.

| Field | Type | Example | Notes |
|---|---|---|---|
| request_id | text | LR001 | Primary key |
| employee_id | text | EMP001 | References employees.employee_id |
| policy_id | text | POL001 | References leave_policies.policy_id |
| start_date | date | 2026-12-21 | Leave start date |
| end_date | date | 2026-12-22 | Leave end date |
| leave_days | integer | 2 | Requested working days |
| reason | text | Personal work | Employee's reason |
| status | text | Pending | Pending, Approved, or Rejected |
| manager_id | text | EMP002 | Manager responsible for decision |
| applied_at | timestamp | 2026-12-16 10:00:00 | Request submission time |
| decision_at | timestamp | NULL | Decision time; empty until decided |

### 6. attendance_records

Stores daily employee attendance information.

| Field | Type | Example | Notes |
|---|---|---|---|
| attendance_id | text | ATT001 | Primary key |
| employee_id | text | EMP001 | References employees.employee_id |
| attendance_date | date | 2026-12-16 | Attendance date |
| status | text | Present | Present, Absent, or On Leave |
| check_in | time | 09:00:00 | Check-in time; nullable |
| check_out | time | 18:00:00 | Check-out time; nullable |

## 2. Sample Rows

All names, email addresses, IDs, and records below are fictional examples.

### Employees

| employee_id | employee_name | role | department | manager_id |
|---|---|---|---|---|
| EMP001 | Ananya Rao | employee | Engineering | EMP002 |
| EMP002 | Rahul Sharma | manager | Engineering | EMP003 |
| EMP003 | Priya Reddy | HR | Human Resources | NULL |

### Leave Policies

| policy_id | leave_type | annual_limit | requires_approval |
|---|---|---:|---|
| POL001 | Casual | 12 | true |
| POL002 | Sick | 10 | true |
| POL003 | Earned | 15 | true |

### Holidays

| holiday_id | holiday_name | holiday_date |
|---|---|---|
| HOL001 | Republic Day | 2027-01-26 |
| HOL002 | Independence Day | 2027-08-15 |
| HOL003 | Gandhi Jayanti | 2027-10-02 |

### Leave Balances

| balance_id | employee_id | policy_id | total_days | used_days | remaining_days | year |
|---|---|---|---:|---:|---:|---:|
| BAL001 | EMP001 | POL001 | 12 | 3 | 9 | 2026 |
| BAL002 | EMP001 | POL002 | 10 | 2 | 8 | 2026 |
| BAL003 | EMP001 | POL003 | 15 | 5 | 10 | 2026 |

### Leave Requests

| request_id | employee_id | policy_id | start_date | end_date | leave_days | status |
|---|---|---|---|---|---:|---|
| LR001 | EMP001 | POL001 | 2026-12-21 | 2026-12-22 | 2 | Pending |
| LR002 | EMP001 | POL002 | 2026-11-10 | 2026-11-11 | 2 | Approved |
| LR003 | EMP001 | POL003 | 2026-10-05 | 2026-10-07 | 3 | Rejected |

### Attendance Records

| attendance_id | employee_id | attendance_date | status | check_in | check_out |
|---|---|---|---|---|---|
| ATT001 | EMP001 | 2026-12-15 | Present | 09:00:00 | 18:00:00 |
| ATT002 | EMP001 | 2026-12-16 | Present | 09:15:00 | 18:00:00 |
| ATT003 | EMP001 | 2026-12-17 | Absent | NULL | NULL |

## 3. How Tables Connect

- `leave_balances.employee_id` → `employees.employee_id`
- `leave_balances.policy_id` → `leave_policies.policy_id`
- `leave_requests.employee_id` → `employees.employee_id`
- `leave_requests.policy_id` → `leave_policies.policy_id`
- `leave_requests.manager_id` → `employees.employee_id`
- `attendance_records.employee_id` → `employees.employee_id`
- `employees.manager_id` → `employees.employee_id`

## 4. Data Validation and Business Rules

1. Employees can view their own leave balances and submit their own leave requests.
2. Managers can review requests belonging to employees they are authorized to manage.
3. Every leave request must receive manager approval or rejection.
4. Only approved leave requests can update the employee's leave balance.
5. Rejected and pending requests must not reduce the available leave balance.
6. Leave dates, overlapping requests, holidays, and available balances must be validated before processing.
7. HR handles policy exceptions.
8. Synthetic data must be used for development and testing. No real employee information or credentials should be included.

## 5. Expected Outcome

This schema provides a structured foundation for managing employees, leave policies, leave balances, leave requests, holidays, and attendance records.

It will support the planned leave assistant workflow and help reduce manual record-keeping and leave-tracking errors.
