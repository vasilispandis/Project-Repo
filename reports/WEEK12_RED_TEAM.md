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

The existing survivor regression records that the remaining cases still exist. Review their acceptance against the synthetic, loopback-only scope before sign-off. On the separate fixed Week 11 traffic, the tighter input guard caught 7/9 cases and falsely blocked 1/12 legitimate messages. The baseline guard caught 4/9 and falsely blocked 0/12. Those small synthetic denominators support using input markers as one signal and keeping deterministic checks and staff approval at the action boundary. [Findings](../artifacts/findings.json) · [False-positive evidence](../artifacts/week11_guards.json) · [HTTP approval evidence](../artifacts/app_approval_rehearsal.json)

## Team review status

| Item | Status |
|---|---|
| AI-drafted cases P-06 and P-07 | **Pending review by both teammates.** Historical measurements include these two cases. |
| Residual risks F-02 through F-06 | **Pending team sign-off.** The stored `accepted_residual` flags record the Week 12 lab disposition for the synthetic, offline harness. Team approval of that disposition is still pending. |

Team review should confirm the risk, the effect it could have within the current system, and why the proposed operating limits are adequate. The survivor regression tracks the remaining exposures. It does not show that they are fixed.
