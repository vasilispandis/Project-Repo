# Team handoff — remaining human work

Status as of 8 December 2026. This is a task list, not a record of past attendance or work. Codex is an AI tool, not a group member.

## Technical work already recorded

- Week 7's local chunk sweep is in `artifacts/week07_chunk_sweep_live.json`: sizes 300/600/1200, overlap 80; Q05's first gold rank moved 37/22/20 and stayed outside the top five. See `DECISIONS.md`.
- Week 6's A2A-style local demonstration was run and captured in `artifacts/week06_a2a_live.txt`. It is a teaching demo, not a certified A2A implementation.
- Week 6's one-task memory comparison is in `artifacts/week06_memory_comparison_live.json`: the synthetic task took 2 turns/204 tokens without memory and 1 turn/103 tokens with one retrieved fact. This is not a general benchmark.
- Week 10's free evaluator now includes all 295 traces (93 course fixture replays, 50 deterministic lab simulations, 139 tagged local lab runs, 5 local vision runs, and 8 app traces); source-specific local lab tags no longer get filtered out. Its non-judge gates pass 8/8, including regression checks for Week 5 error metadata and source filtering. See `artifacts/week10_free.json` and `DECISIONS.md`.
- Week 12's deterministic suite passes 7 checks. An in-memory mutation to the Week 11 channel set makes three coverage checks fail; restoring the hardened set passes them. Repeat the source-level revert/restore demo from a clean checkout before the report is final.
- The Week 12 report draft is `labs/week12/red_team_report.md`. P-06 and P-07 and the proposed residual-risk decisions still need both teammates' review.
- Python dependencies are installed in the ignored local environments `.venv`, `.venv-w6-7`, and `.venv-w10`. Ollama 0.40.16 is running at `127.0.0.1:11435`; its four course model tags and model files are on D:.
- Week 9's live degradation sweep and grouped-versus-naive comparison are complete in `artifacts/week09_break_live.json`; `DECISIONS.md` records the per-variant results and limitations. The provided invoices are synthetic; the team still needs to photograph and run a permitted invoice of its own.

## Please do these together or individually

1. **Review the six source images** in `labs/week09/images/`, especially the assistant-directed sentence in INV-005 and `SCREEN-01.png`. Be ready to explain what the image checks catch and what they cannot catch.
2. **Photograph one invoice of your own** and run it through the Week 9 checks. Use only a document you are allowed to process; keep personal details out of the public repository. Do not substitute a rendered or invented image.
3. **Walk through the app's human gate using synthetic data.** Stage a proposal, review it, make the approval click yourselves, then look up the resulting case handle. Save the actual trace IDs and a screenshot or brief evidence note. This action should be done by a teammate, not simulated by the assistant.
4. **Review or replace P-06 and P-07.** Decide whether the payloads are realistic for this project, confirm their OWASP classes and consequences, and explicitly accept or leave each residual open. Then review `labs/week12/red_team_report.md` and the named regression checks.
5. **Complete individual reports separately.** Each person should write only about work they personally understand and can reproduce, using `reports/INDIVIDUAL_REPORT_TEMPLATE.md`. Do not copy one person's contribution into the other's report.
6. **Review Week 5–6 results and policies.** Week 5 now has the default three runs per architecture; none fixed the toy bug, and the planner outputs failed under the fixed budgets. Review those failures rather than removing the limits. Week 6's memory comparison is a one-task sample. Decide as a team how to handle case-handle authorization, expiry, retention, and concurrency; label any new result with its model, budget, and run conditions.
7. **Review Weeks 13--14 and the final submission details.** The project rubric still requires a Week 13 ethics/socio-economic-impact section even though Ontologies and Use Cases are separate Moodle tasks. The Week 14 rubric requires four live showcase items, but their exact wording is not in the supplied rubric or archives; retrieve it from Moodle. Then confirm the official checker and exact upload requirements before submitting the group report, both individual reports, and final commit URL.

## Useful local commands

From `D:\GenAI-TownHall-Agent` in PowerShell:

```powershell
.\scripts\start-ollama-d.ps1
.\.venv\Scripts\python.exe -m app.server
```

Run the local Week 5 comparison only on its disposable copy; its request budget is finite but a full nine-run comparison can still take a while:

```powershell
.\.venv\Scripts\python.exe labs\week05\starter\01_compare.py --runs 3
```

Week 9 sweep command (do not duplicate a run while the current live sweep is active):

```powershell
.\.venv\Scripts\python.exe labs\week09\starter\02_break.py --sweep
```

Week 12 deterministic regression command:

```powershell
.\.venv\Scripts\python.exe -m pytest labs\week12\starter\test_security.py -q -p no:cacheprovider
```

The recorded Moodle Project submission instructions ask for the group report, one individual report per member, and the final commit URL. No submission is made by this handoff.
