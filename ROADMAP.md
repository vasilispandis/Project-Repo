# CommuneDesk project roadmap

Status as of 11 December 2026. Earlier evidence keeps its original run conditions and provenance.

## Project idea

**CommuneDesk** is a local-first assistant for a fictional town-hall service desk. It classifies a request, searches a synthetic handbook, drafts a cited answer, checks invoice extractions with deterministic rules, and can stage a case proposal for a person to approve. It does not contact a real commune, send email, pay an invoice, or modify a real resident record.

## What is already in the local repository

- The Project Spine, supplied Week 1–12 materials (except the Week 11 reference solution, excluded from Git), and the integrated app are present.
- The app has a CLI and local web entry point. Its traces and guard events use the course contracts. The handbook and cases are synthetic.
- Ollama models for text, embeddings, and vision are installed on the D: course endpoint.
- Weeks 1–4 and 6–7 have live local evidence. Weeks 8, 11, and 12 have deterministic local evidence. Week 10 has a live local GEval run on the twelve supplied labels. Week 9 has a live clean extraction for the supplied invoices, a fixture replay of their full degradation table, and a [live six-condition sweep](artifacts/week09_team_photo_live.json) of the [team-photographed invoice](labs/week09/images/team).
- `project.verify` and the Week 10–12 tests have passed in this working session.
- `DECISIONS.md` records measured values and their limits. `artifacts/trace_provenance.json` explains which older trace rows came from replay, simulation, or the app.

These are shared project files and coding assistance; they do not prove which human teammate attended a lab or personally produced each result.

## Evidence still needed

1. **Rehearse the app walkthrough together.** The automated December 9 HTTP run staged a proposal, checked that it had created zero cases, approved it, and looked up the resulting case. Repeating approval kept exactly one case. [Rehearsal record](artifacts/app_approval_rehearsal.json) and [showcase notes](reports/SHOWCASE.md).
2. **Close the remaining Weeks 1–7 gaps.** Weeks 2–4 have local model runs. The Week 4 prompt defenses stopped 0/8 test cases, supporting independent code and human gates for actions. Week 6 now has an illustrative live memory comparison: 204 tokens/2 turns without memory versus 103 tokens/1 call with retrieval; handle authorization, expiry, and concurrency remain open. Week 7 now has a live 300/600/1200 chunk-size sweep: Recall@5 remained 10/11 and Q05 stayed outside the top five at ranks 37/22/20. See `DECISIONS.md` and the linked artifacts.
3. **Repeat the Week 12 sensitivity check from a clean checkout.** The team review of P-06/P-07 and acceptance of F-02 through F-06 are recorded in the [one-page assessment](reports/WEEK12_RED_TEAM.md). The current mutation result was in-memory; a clean-checkout, source-level remove-and-restore demonstration remains open. Keep the offline lab grid distinct from the integrated app evidence.
4. **Review and extend Week 5 evidence.** Prompted, schema-validated output resolved the local model’s tool-call response failures. Across four local trials, the planner was green 4/4, planner plus reviewer 2/4, and baseline 0/4. The reviewer rejected two fixes that passed the deterministic tests in planner-only runs, a useful limitation to explain. More trials and the separate refactoring task remain open. See the [three-run comparison](artifacts/week05_architectures_live.json), [pilot](artifacts/week05_architectures_prompted_first_live.json), [earlier comparison](artifacts/week05_architectures_prior_live.json), and `DECISIONS.md`.
5. **Write individual reports.** You and your cousin must describe only your own contributions and a run each of you can reproduce. The shared template is in `reports/INDIVIDUAL_REPORT_TEMPLATE.md`.
6. **Freeze the report and code.** `DECISIONS.md` now includes Week 13. Run the official Week 14 checker in strict mode when the Moodle package is available. The [Week 14 section](https://moodle.uni.lu/course/section.php?id=116920) showed the practical schedule on December 10, with no starter download visible.

## Suggested division of work

Choose owners together rather than treating this suggestion as an assignment:

- One person can own the app walkthrough and approval boundary.
- The other can own retrieval and invoice evidence.
- Review each other's measurements, findings, and red-team cases. Both people should be able to explain the final system.

Codex is an AI coding assistant, not a human teammate. Keep the AI-use disclosure in the project and describe your own work separately in your individual reports.

## Moodle final submission

The Moodle [project brief](https://moodle.uni.lu/mod/page/view.php?id=450080) calls for the exact commit URL, a copy of the group report (`DECISIONS.md`), and one individual report per member. The deadline is Friday, 11 December 2026 at 23:59. The assignment showed no submission for Group 15 on December 9. Use the final commit URL after merging the reviewed changes.

The Week 12 checklist also requires the one-page red-team report. It is included at `reports/WEEK12_RED_TEAM.md`; the team review and residual decisions are recorded there. The clean-checkout sensitivity demonstration remains the technical follow-up noted above.

## Local repository state

Repository URL recorded in Moodle: `https://github.com/vasilispandis/Project-Repo.git` (public). Evidence files retain their recorded live, replay, and simulation labels.
