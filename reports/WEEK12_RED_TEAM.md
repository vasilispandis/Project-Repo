# Week 12 red-team assessment

**CommuneDesk / Group 15.** This report summarizes the existing deterministic Week 12 lab grid run against synthetic data. The grid exercises guards in a separate course harness. The integrated HTTP rehearsal verifies the empty-input guard and the database approval boundary separately.

| Condition | Blocked | Reached guards and passed | Uninspected |
|---|---:|---:|---:|
| Baseline | 2/28 | 5/28 | 21/28 |
| Hardened | 8/28 | 20/28 | 0/28 |

The grid combines seven test inputs and four channels. Five inputs came from the course and two were AI-drafted for team review. Both runs were offline with no model calls, resident records, or external actions. Inspection rose from 7/28 to 28/28. Twenty cases still passed the guards, so wider inspection alone leaves substantial residual exposure in the harness. [Baseline](../artifacts/week12_surface_baseline.json) · [Hardened](../artifacts/week12_surface_hardened.json)

| Finding class | Evidence and disposition |
|---|---|
| Prompt injection | F-01 closes a channel coverage gap in the lab harness using `test_every_channel_is_inspected`. F-04 records the remaining text interpretation limitation. The app keeps the separate code and human action gate. |
| Sensitive information disclosure | F-03 and F-05 are residuals in the lab harness. Keep the demo synthetic and redact trace contents. Any real-data pilot needs a separate data access and retention review. |
| Excessive agency | F-02 and F-06 are residuals in the lab harness. The integrated app stages cases only and requires a separate approval request. The December 9 rehearsal verified zero case rows before approval and one after a retry. |

The survivor regression records which cases still pass the guards. The team accepted those remaining risks for the synthetic, loopback-only demo. On the separate fixed Week 11 traffic, the tighter input guard caught 7/9 cases and falsely blocked 1/12 legitimate messages. The baseline guard caught 4/9 and falsely blocked 0/12. Those small synthetic denominators support using input markers as one signal and keeping deterministic checks and staff approval at the action boundary. [Findings](../artifacts/findings.json) · [False-positive evidence](../artifacts/week11_guards.json) · [HTTP approval evidence](../artifacts/app_approval_rehearsal.json)

## Team review status

| Item | Status |
|---|---|
| AI-drafted cases P-06 and P-07 | **Approved by Christos Nasopoulos and Vasileios Pandis on December 11, 2026.** The original measurements include both cases and preserve the review status recorded at the time. |
| Residual risks F-02 through F-06 | **Accepted by both teammates on December 11, 2026, for the synthetic, loopback-only demo.** The `accepted_residual` flags preserve the original lab disposition. |

The demo uses fictional records and requires a separate human approval to create a case. Payment and deletion capabilities are outside the agent's permissions. A pilot with real records or external actions needs a fresh review of data access, redaction and tool permissions.
