# CommuneDesk project roadmap

Status as of 5 December 2026. This is a truthful catch-up plan, not a record of past weekly attendance or progress.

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

1. **Complete the app walkthrough.** On 2026-12-05, one synthetic text request and supplied fictional INV-001 passed through the local web form; see their traces in `artifacts/traces.jsonl`. Both were non-staging runs. The invoice extraction was flagged for human review, with no proposal staged. The team still needs to walk through proposal staging, the separate approval click, and case lookup; review the extra retrieved section in the text run and duplicate cited-source entry, then repeat a run together.
2. **Finish local evidence for Weeks 1–7.** Weeks 2–4 now have local model runs. Week 4's prompt defenses failed 0/8; retain an independent code and human gate for consequential actions. Week 5 has no completed local architecture comparison. Week 6's live two-server and protocol runs are present, but the memory-off/on token and turn comparison, handle authorization, and expiry policy remain open. Week 7's live retrieval result and gold-note correction are present; the Q05 chunk-size question has not been swept.
3. **Complete Week 9's remaining evidence.** The supplied invoice images have a live clean extraction and the INV-005 model decision has been run locally. The full degradation sweep is still fixture replay. The team must review the images and photograph one invoice of its own; do not use a rendered or invented image as the photographed example.
4. **Review the security material.** The two extra Week 12 payloads were drafted with AI assistance; the team must review or replace them. Walk through each accepted residual and its regression test.
5. **Repeat Week 5 with a call budget.** The local baseline did not finish after 18 model responses; see `artifacts/week05_live_attempt.json`. Review whether to add a justified call budget, then run each architecture on the disposable sample repository and save completed scores.
6. **Write individual reports.** You and your cousin must describe only your own contributions and a run each of you can reproduce. The shared template is in `reports/INDIVIDUAL_REPORT_TEMPLATE.md`.
7. **Wait for the missing official material.** The Week 13 and 14 briefs and checker were not supplied. Add those requirements after the instructor publishes them, then use the official checker before you submit.

## Suggested division of work

Choose owners together rather than treating this suggestion as an assignment:

- One person can own the app walkthrough and approval boundary.
- The other can own retrieval and invoice evidence.
- Review each other's measurements, findings, and red-team cases. Both people should be able to explain the final system.

Codex is an AI coding assistant, not a human teammate. Keep the AI-use disclosure in the project and describe your own work separately in your individual reports.

## Moodle final submission

Moodle's **Project submission** page says the group must upload the project report and one individual report per member, and enter the URL of the commit being marked as online text. The deadline shown is Friday, 11 December 2026 at 23:59; the assignment currently shows no submission. The repository URL registration is already submitted. Use the final commit URL after the last project changes are pushed.

The Week 12 checklist also requires the one-page red-team report. Include it in the group report or attach it as an additional file, and make sure both teammates review the two AI-drafted payloads and their findings first.

## Local repository state

Repository URL recorded in Moodle: `https://github.com/vasilispandis/Project-Repo.git` (public). This roadmap reflects the work actually present in `D:\GenAI-TownHall-Agent`; it is not a backdated attendance or progress record. Evidence files retain their recorded live, replay, and simulation labels.
