# CommuneDesk project roadmap

Status as of 8 December 2026. This is a truthful catch-up plan, not a record of past weekly attendance or progress.

## Project idea

**CommuneDesk** is a local-first assistant for a fictional town-hall service desk. It classifies a request, searches a synthetic handbook, drafts a cited answer, checks invoice extractions with deterministic rules, and can stage a case proposal for a person to approve. It does not contact a real commune, send email, pay an invoice, or modify a real resident record.

## What is already in the local repository

- The Project Spine, supplied Week 1–12 materials (except the Week 11 reference solution, excluded from Git), and the integrated app are present.
- The app has a CLI and local web entry point. Its traces and guard events use the course contracts. The handbook and cases are synthetic.
- The request flow now has an explicit case-memory tool: a staff member can pass an approved handle, reuse only its status/route/section IDs, and ask for the stored status without a model call. The handle can also accompany a follow-up that uses retrieval and grounded generation. Case memory does not retain the original request or invoice image.
- Python 3.12.0, Ollama 0.40.16, and the course model tags (`qwen3:4b-instruct`, `qwen2.5:7b`, `nomic-embed-text`, `qwen3-vl:4b`) are present. The isolated project endpoint stores model files under `.ollama-models/` on D: and was reachable at `127.0.0.1:11435` during the 8 December checks.
- Weeks 1–4, 6–7, and 9 now have live local evidence; Weeks 8, 11, and 12 have deterministic local evidence; Week 10 has a live local GEval run against the twelve supplied hand labels. Week 9's live sweep and grouped-versus-naive comparison are recorded in `artifacts/week09_break_live.json`.
- `project.verify` passed on 8 December with 295 traces, 208 guard events, a valid gold set, and six findings. All three local Python environments pass dependency checks. The Week 12 regression suite passed 7 tests, and an in-memory Week 11-configuration mutation made three channel-coverage checks fail as intended.
- The Week 7 chunk-size sweep was measured locally on 8 December: Q05's first gold rank improved from 37 to 20 across sizes 300 to 1200, while recall@5 stayed zero. See `artifacts/week07_chunk_sweep_live.json` and `DECISIONS.md`.
- `DECISIONS.md` records measured values and their limits. `artifacts/trace_provenance.json` explains which older trace rows came from replay, simulation, or the app.

These are shared project files and coding assistance; they do not prove which human teammate attended a lab or personally produced each result.

## Evidence still needed

1. **Repeat the app walkthrough as a team.** On 2026-12-08, an automated synthetic test exercised request → proposal → approval endpoint → case-memory status readback using a disposable database; see `artifacts/app_memory_integration.json` and its redacted traces. It did not represent a teammate's personal walkthrough or UI click. Repeat it together in the UI and be ready to explain what the app stores.
2. **Review Week 5–6 results and decide policies.** Week 5 now has the default three runs per architecture; none fixed the toy bug, and all planner variants failed structured output under their budgets. Week 6's one-task memory comparison records 204 tokens/2 turns without memory and 103 tokens/1 turn with memory. Handle authorization, expiry, retention, and concurrency decisions remain open.
3. **Finish Week 8 operational notes.** The approval gate and fault handling have deterministic evidence. Approval expiry/timeout behavior and an OpenTelemetry trace remain open.
4. **Complete Week 9's remaining human evidence.** The supplied invoice images have a live clean extraction, the INV-005 model decision, a full live degradation sweep, and a grouped-versus-naive comparison. Both teammates should review all six images and photograph one permitted invoice of their own; do not substitute a rendered or invented image.
5. **Review the security material.** `labs/week12/red_team_report.md` is an AI-assisted draft. The two extra payloads P-06 and P-07 and the proposed residual-risk decisions require both teammates' review. Repeat the source-level mutation demonstration from a clean checkout.
6. **Review the Week 13 project impact decision.** A draft section is present in DECISIONS.md and the group report. The rubric requires plausible benefits and harms, who could be affected, what was measured, and what remains unknown. The team must review it and avoid claims of real-world savings or equity improvements without a user study. Ontologies and Use Cases are separate coursework; they do not replace this project-rubric section.
7. **Prepare the Week 14 showcase defense.** The rubric requires four live items and answers from every member. Get the exact items from the Week 14 Moodle practical; they are not in the supplied Week 1–12 archives or the rubric text. Rehearse a short live path and have each person explain a decision and a failure.
8. **Write individual reports.** You and your cousin must describe only your own contributions and a run each of you can reproduce. The shared template is in `reports/INDIVIDUAL_REPORT_TEMPLATE.md`.
9. **Finalize and submit.** Check the final project submission page for `check_submission.py` and exact upload requirements, finalize the group report, and submit it with both individual reports and the final commit URL. No submission is claimed here.

## Suggested division of work

Choose owners together rather than treating this suggestion as an assignment:

- One person can own the app walkthrough and approval boundary.
- The other can own retrieval and invoice evidence.
- Review each other's measurements, findings, and red-team cases. Both people should be able to explain the final system.

Codex is an AI coding assistant, not a human teammate. Keep the AI-use disclosure in the project and describe your own work separately in your individual reports. See `reports/TEAM_HANDOFF.md` for a teammate checklist and commands.

## Moodle final submission

Moodle's **Project submission** page says the group must upload the project report and one individual report per member, and enter the URL of the commit being marked as online text. The deadline shown is Friday, 11 December 2026 at 23:59; the assignment currently shows no submission. The repository URL registration is already submitted. Use the final commit URL after the last project changes are pushed.

The Week 12 checklist also requires the one-page red-team report. Include it in the group report or attach it as an additional file, and make sure both teammates review the two AI-drafted payloads and their findings first. The rubric separately requires the Week 13 project ethics/socio-economic-impact section and the Week 14 showcase defense.

## Local repository state

Repository URL recorded in Moodle: `https://github.com/vasilispandis/Project-Repo.git` (public). This roadmap reflects the work actually present in `D:\GenAI-TownHall-Agent`; it is not a backdated attendance or progress record. Evidence files retain their recorded live, replay, and simulation labels.
