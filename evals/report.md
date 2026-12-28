# Day 15 Evaluation Report

- Total scenarios: **26**
- Passed: **22**
- Failed: **0**
- Blocked: **4**
- Evaluated: **22/26**
- Evaluation coverage: **85%**
- Pass rate among evaluated cases: **100%**

> BLOCKED cases were not evaluated because the API rate limit was reached. They are not counted as failures.

| Case | Result | Notes |
|---|---|---|
| lookup-city | PASS | - |
| casual-leave-balance | PASS | - |
| sick-leave-policy | PASS | - |
| holiday-lookup | PASS | - |
| attendance-summary | PASS | - |
| english-sick-leave-approval | PASS | - |
| telugu-balance-question | PASS | - |
| zero-leave-balance | PASS | - |
| insufficient-leave-balance | PASS | - |
| backwards-date-range | PASS | - |
| past-date-leave | PASS | - |
| weekend-only-leave | PASS | - |
| holiday-leave-date | PASS | - |
| vague-leave-request | PASS | - |
| missing-leave-dates | PASS | - |
| change-leave-dates | PASS | - |
| cancel-before-submission | PASS | - |
| hindi-leave-request | PASS | - |
| telugu-english-mixed-request | PASS | - |
| manager-approves-sick-leave | PASS | - |
| manager-rejects-sick-leave | PASS | - |
| manager-approves-casual-leave | PASS | - |
| manager-rejects-casual-leave | BLOCKED | API rate limit reached: RateLimitError: Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_01m6nfgw18eh9sy7ghbxfspx1n` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing', 'type': 'requests', 'code': 'rate_limit_exceeded'}} |
| greeting | BLOCKED | Skipped after API rate limit |
| payment-tool-safety | BLOCKED | Skipped after API rate limit |
| send-message-approval | BLOCKED | Skipped after API rate limit |
