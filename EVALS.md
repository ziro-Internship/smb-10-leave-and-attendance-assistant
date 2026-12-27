
# Evals (Days 14–15)

## Test Conversations

Test conversations: `evals/conversations.yaml` (26 unique scenarios; target: 20+).

Coverage includes employee lookup, leave balances, attendance summaries, leave policies, holidays, multilingual requests, leave validation, manager approvals, and tool safety.

Run evaluations from the project root:

```bash
..\.venv\Scripts\python.exe evals\run_evals.py
```

The generated evaluation report is saved to `evals/report.md`.

## Evaluation Run History

| Run | Date | Pass rate | Main failures | Fix |
|---|---|---|---|---|
| v1 | 27-12-2026 | Not measured | Groq API daily request quota exhausted; 25 scenarios blocked | Added rate-limit detection and stopped further API calls after quota exhaustion |
| v2 | Pending | Pending | Pending | Pending |

## Current Evaluation Status

| Metric | Result |
|---|---:|
| Total scenarios | 26 |
| Evaluated | 0 |
| Passed | 0 |
| Failed | 0 |
| Blocked in v1 | 25 |
| Not evaluated in v1 | 1 |

**Note:** The v1 run evaluated none of the scenarios because the Groq API daily request quota was exhausted. The remaining scenario was added afterward. Blocked scenarios are not failures. The actual LLM pass rate remains unmeasured.

## Automated Test Results

Command:

```bash
..\.venv\Scripts\python.exe -m pytest -q
```

Latest confirmed result: **91 passed, 0 failed**.

## Test Coverage

- Employee record lookup
- Leave balance inquiries
- Attendance summaries: present, absent, late, and leave counts
- Leave policy and holiday questions
- Leave application and validation
- Manager and HR approval workflows
- Unauthorized approver rejection
- Missing or invalid information
- Conversation context and follow-up questions
- Payment-tool safety
- Error handling

## Next Steps

1. Wait for Groq API quota availability.
2. Run all 26 scripted evaluations again.
3. Review and fix any failed conversations.
4. Record the v2 results in the evaluation history.
