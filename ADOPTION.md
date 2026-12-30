# Client Adoption Guide

## SMB-10 Leave & Attendance Assistant

This guide explains how to onboard a new small or medium-sized business (SMB) using the Leave & Attendance Assistant.

The application is designed to support different businesses through client-specific configuration and datasets without requiring changes to the Python application code.

## 1. Client Configuration

Each business should have its own `config/client.yaml` file.

Update the following details:

- Business name and business type
- City, state, timezone, and currency
- Supported languages
- Leave balance year
- Leave policies and approval requirements
- Working weekdays and weekend rules
- State-specific holiday calendar
- Approval routing and fallback approver
- HR notification settings

## 2. Prepare Client Data

Set the client's data directory using the `client.data_dir` setting in `config/client.yaml`.

Prepare the required CSV files using the formats defined in `DATA_SCHEMA.md`:

- `employees.csv`
- `leave_policies.csv`
- `leave_balances.csv`
- `leave_requests.csv`
- `holidays.csv`
- `attendance_records.csv`

Ensure employee IDs, policy IDs, manager assignments, and balance records are consistent.

## 3. Configure Leave Policies

Define each leave type in the YAML configuration.

Policy settings include:

- Annual leave limit
- Carry-forward limit
- Sandwich rule
- Maximum consecutive leave days
- Advance notice requirements
- Manager or HR approval requirement

The leave balance CSV must also contain the corresponding employee balances.

Note: Half-day leave processing must be implemented and verified before it is offered as a supported client feature.

## 4. Configure Working Days and Holidays

Set the client's working weekdays and weekend rule.

Supported weekend rules include:

- `all_saturdays_sundays_off`
- `second_fourth_saturdays_off`
- `all_saturdays_working`

Configure the appropriate state holiday CSV file for the client.

## 5. Configure Approvals

Configure the default approver, fallback approver, and past-leave approver.

The application checks that the selected approver is an active employee with the required role.

## 6. Environment and Deployment

Configure application credentials and model settings through environment variables in `.env`.

Do not commit `.env` or expose API keys and messaging credentials.

Build and run the application:

```bash
docker compose up --build
```

The application supports Telegram for employee and manager interactions.

## 7. Onboarding a Second Client

To onboard another business:

1. Prepare the second business's YAML configuration.
2. Prepare its datasets in a separate data directory.
3. Update the active client configuration.
4. Restart the application so the new configuration is loaded.
5. Verify the business name, leave policies, working calendar, holidays, employee records, and approval routing.
6. Run the automated tests.

The objective is to switch between businesses through configuration and data changes, without modifying Python application code.

## 8. Client Swap Test

The second-client swap test must verify:

- The second client's business profile is loaded.
- The second client's employee records are used.
- Its leave policies are applied.
- Its working days and holidays are respected.
- Its approval routing is applied.
- The original client's data remains separate.

**Test status:** Pending execution. Record the second client's name, configuration used, verification results, and test outcome after completing the swap test.

## 9. Security and Data Protection

- Keep client datasets separate.
- Never commit credentials or secrets.
- Restrict employee access to authorized records.
- Employees can view their own records.
- Managers can view their direct reports.
- HR can view all active employees.
- Use authenticated messaging identities for employee operations.

## 10. Handover Checklist

- [ ] Client configuration completed
- [ ] Client datasets prepared
- [ ] Leave policies verified
- [ ] Working calendar and holidays verified
- [ ] Approval routing verified
- [ ] Environment variables configured
- [ ] Application deployed
- [ ] Telegram workflow tested
- [ ] Second-client swap test completed
- [ ] Automated tests passed
