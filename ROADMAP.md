# CommuneDesk project roadmap

Status as of 10 December 2026. Earlier evidence keeps its original run conditions and provenance.

## Project idea

**CommuneDesk** is a local-first assistant for a fictional town-hall service desk. It classifies a request, searches a synthetic handbook, drafts a cited answer, checks invoice extractions with deterministic rules, and can stage a case proposal for a person to approve. It does not contact a real commune, send email, pay an invoice, or modify a real resident record.

## What is already in the local repository

- The Project Spine, supplied Week 1–12 materials (except the Week 11 reference solution, excluded from Git), and the integrated app are present.
- The app has a CLI and local web entry point. Its traces and guard events use the course contracts. The handbook and cases are synthetic.
- Ollama models for text, embeddings, and vision are installed on the D: course endpoint.
- Weeks 1–4, 6–7, and part of Week 9 now have live local evidence; Weeks 8, 11, and 12 have deterministic local evidence; Week 10 has a live local GEval run against the twelve supplied hand labels. Week 9's full degradation table remains a course-fixture replay.
- `project.verify` and the Week 10–12 tests have passed in this working session.
- `DECISIONS.md` records measured values and their limits. `artifacts/trace_provenance.json` explains which older trace rows came from replay, simulation, or the app.

These are shared project files and coding assistance; they do not prove which human teammate attended a lab or personally produced each result.

## Evidence still needed

1. **Rehearse the app walkthrough together.** The automated December 9 HTTP run staged a proposal, checked that it had created zero cases, approved it, and looked up the resulting case. Repeating approval kept exactly one case. [Rehearsal record](artifacts/app_approval_rehearsal.json) and [showcase notes](reports/SHOWCASE.md).
2. **Finish local evidence for Weeks 1–7.** Weeks 2–4 have local model runs. The Week 4 prompt defenses stopped 0/8 test cases, which supports the independent code and human gates for actions. Week 6's live two-server and protocol runs are present, but the memory-off/on token and turn comparison, handle authorization, and expiry policy remain open. Week 7's live retrieval result and gold-note correction are present; the Q05 chunk-size question has not been swept.
3. **Complete Week 9's remaining evidence.** The supplied invoice images have a live clean extraction and a recorded INV-005 model decision. The full supplied-image degradation table is a fixture replay. The repo now supports a separate live sweep of a team-photographed synthetic invoice, with [instructions](README.md#run-locally). Compare its six results to the supplied fixtures under clearly stated conditions.
4. **Review the security material.** Check the [one-page assessment](reports/WEEK12_RED_TEAM.md) and review the two AI-drafted Week 12 cases and each residual acceptance. Keep the offline lab grid distinct from the integrated app evidence.
5. **Complete the Week 5 comparison.** The first local baseline did not finish after 18 model responses. One later budgeted trial per architecture is already available in [live results](artifacts/week05_architectures_live.json). All three trials ended without a green test run. Further trials and the separate refactoring task remain open.
6. **Write individual reports.** You and your cousin must describe only your own contributions and a run each of you can reproduce. The shared template is in `reports/INDIVIDUAL_REPORT_TEMPLATE.md`.
7. **Freeze the report and code.** `DECISIONS.md` now includes Week 13. Run the official Week 14 checker in strict mode when the Moodle package is available. The [Week 14 section](https://moodle.uni.lu/course/section.php?id=116920) showed the practical schedule on December 9, with no starter download visible.

## Suggested division of work

Choose owners together rather than treating this suggestion as an assignment:

- One person can own the app walkthrough and approval boundary.
- The other can own retrieval and invoice evidence.
- Review each other's measurements, findings, and red-team cases. Both people should be able to explain the final system.

Codex is an AI coding assistant, not a human teammate. Keep the AI-use disclosure in the project and describe your own work separately in your individual reports.

## Moodle final submission

The Moodle [project brief](https://moodle.uni.lu/mod/page/view.php?id=450080) calls for the exact commit URL, a copy of the group report (`DECISIONS.md`), and one individual report per member. The deadline is Friday, 11 December 2026 at 23:59. The assignment showed no submission for Group 15 on December 9. Use the final commit URL after merging the reviewed changes.

The Week 12 checklist also requires the one-page red-team report. Include it in the group report or attach it as an additional file, and make sure both teammates review the two AI-drafted payloads and their findings first.

## Local repository state

Repository URL recorded in Moodle: `https://github.com/vasilispandis/Project-Repo.git` (public). Evidence files retain their recorded live, replay, and simulation labels.
