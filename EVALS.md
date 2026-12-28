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

| Run | Date | Result | Main failures / blockers | Action |
|---|---|---|---|---|
| v1 | 27-12-2026 | 2 passed; 24 blocked | Groq API daily request quota exhausted | Added rate-limit detection and stopped further API calls after quota exhaustion |
| v2 | 28-12-2026 | 22 passed; 0 failed; 4 blocked | Groq API daily request quota exhausted during the final scenarios | Improved evaluation coverage; remaining scenarios require a later rerun |

### Latest Evaluation Status — v2

| Metric | Result |
|---|---:|
| Total scenarios | 26 |
| Evaluated | 22 |
| Passed | 22 |
| Failed | 0 |
| Blocked by quota | 4 |
| Evaluation coverage | 84.6% |
| Pass rate among evaluated cases | 100% |

**Note:** All 22 evaluated scenarios passed. Four scenarios were blocked when the Groq daily request limit was reached. Blocked scenarios are neither passes nor failures. The overall result for all 26 scenarios remains unverified.

## Automated Test Results

Command:

```bash
..\.venv\Scripts\python.exe -m pytest -q
```

Latest confirmed result: **91 passed, 0 failed** (before the latest evaluation run).

## Langfuse Tracing (Day 15)

### Integration

- Added `langfuse>=5,<6` to `requirements.txt`.
- Integrated Langfuse `CallbackHandler` using `from langfuse.langchain import CallbackHandler`.
- Added conditional tracing configuration in `app/api.py`.
- Attached tracing to all three graph invocation paths:
  - Chat endpoint
  - Approval workflow
  - Telegram webhook
- Credentials are loaded from `.env` and are not hardcoded.
- Verified Langfuse authentication successfully.

### First Trace Verification

A synthetic greeting was executed successfully and appeared in the Langfuse dashboard.

Observed trace:

| Detail | Result |
|---|---|
| Framework | LangGraph |
| Total execution time | 1.83 seconds |
| Token usage displayed | Approximately 4k |
| Agent execution | 1.08 seconds |
| First ChatGroq generation | 2,067 tokens |
| Response formatting | 0.74 seconds |
| Second ChatGroq generation | 2,091 tokens |

The trace displayed the LangGraph execution tree, two ChatGroq generations, input, output, duration, and token usage.

**Observation:** The greeting generated two LLM calls: one in the agent node and another in response formatting. Further inspection is needed to determine whether the second call is necessary.

No real employee records or approval actions were used in this tracing test.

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
2. Rerun the four blocked scenarios, or rerun all 26 for a complete evaluation.
3. Inspect any newly observed failures and their Langfuse traces.
4. Fix verified failures without weakening tool or approval safety.
5. Investigate whether the second LLM call in response formatting is necessary.
6. Run the automated test suite again and record final results.
