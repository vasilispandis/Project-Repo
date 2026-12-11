# CommuneDesk (Project-Repo)

Project Repository for group 15.

CommuneDesk is a local-first prototype for a fictional town-hall service desk. A staff member can submit a resident message or invoice image, retrieve relevant handbook sections, check extracted invoice arithmetic, and stage a case for human approval.

The course labs use fictional commune data. The included handbook is synthetic and must not be treated as real Luxembourg policy. The app talks only to a local Ollama server; it does not send requests to a hosted model service.

## What is here

- Request routing with evidence-span validation.
- Handbook retrieval using local Ollama embeddings when available, with a transparent lexical fallback.
- Grounded response generation that must cite retrieved document IDs.
- Optional invoice extraction with `qwen3-vl:4b` and deterministic field/arithmetic checks. A purchase order is optional.
- Random case/proposal handles and idempotent human approval in SQLite. An explicit case-memory lookup reuses only an approved case's status, route, and linked handbook sections; it never stores the original message or invoice image.
- Redacted traces and guard events: the logs record rule names and source IDs, not the resident's raw message or blocked text.
- A retrieval evaluation script and a small editable gold set.

## Run locally

Requirements: Python 3.11+ and Ollama 0.12.7 or later. Qwen3-VL requires that Ollama version. This scaffold uses `qwen3:4b-instruct` and `nomic-embed-text`; image extraction also needs `qwen3-vl:4b`.

From a new PowerShell window, create the project environment and install its Python dependency once:

```powershell
cd D:\GenAI-TownHall-Agent
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
```

If `.venv` already exists, skip the `venv` command. Run the server and retrieval check with that same interpreter so the installed project dependency is available:

```powershell
cd D:\GenAI-TownHall-Agent
.\scripts\start-ollama-d.ps1
.\scripts\pull-course-models.ps1
.\.venv\Scripts\python.exe -m app.server
```

The helper starts a separate local Ollama endpoint on port `11435` and stores its models under `D:\GenAI-TownHall-Agent\.ollama-models` (ignored by Git). It leaves the Ollama app/server on port `11434` alone. Open `http://127.0.0.1:8000`. If Ollama is unavailable, the demo falls back to rule routing, keyword retrieval, and an extractive answer with a citation.

To score retrieval without generating answers or using a model judge (the local embedding model may be used for ranking):

```powershell
.\.venv\Scripts\python.exe -m app.evaluate
```

The score uses only gold-set cases with an explicit expected source ID. Cases without a source label are counted separately and excluded from Recall@3 and MRR.

## Run regression tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The Week 5 `toyrepo` is an intentionally failing teaching baseline: its one known failing test is the bug students are asked to fix on a copy. It is excluded from the root regression suite; running `python run_tests.py` from `labs/week05/toyrepo` reproduces that baseline.

## Course integration status

The official Project Spine and supplied Week 1–12 lab materials are included; the Week 11 reference solution and local SQLite run databases are excluded from Git. Lab code and the integrated app are present, but implementation is not the same as completing every practical or producing the required evidence. Live local results cover Weeks 1–4, 6–7, and part of Week 9; Week 10 has a live local judge run; Weeks 8, 11, and 12 have deterministic evidence. Week 9's clean extraction and full degradation/architecture sweep have live local measurements in artifacts/week09_extractions_live.json and artifacts/week09_break_live.json, using five synthetic invoices; one run is not a reliability estimate. Week 4's live prompt defenses all failed against the injected notice-board text, so the project does not treat prompt wording as a security gate. The instructor clarified that ontologies are exam-reference material and that no ethics-side project contribution is required. Ontologies and Use Cases remain separate Moodle activities; follow the project brief for the report and the Week 14 showcase.

The local Ollama endpoint currently has `qwen3:4b-instruct`, `qwen2.5:7b`, `nomic-embed-text`, and `qwen3-vl:4b` installed. Week 9 has a live clean-image extraction, a live INV-005 injection decision, and a live degradation and architecture sweep on five synthetic invoices. The clean run had two false alarms and no wrong amount accepted in that five-document sample; it is not a reliability estimate. The team still needs to photograph its own invoice. The Moodle showcase brief calls for a realistic request with cost and latency, a guardrail trigger with its record, one measured evaluation result with its conditions, and one failure with the first proposed fix; every member should answer at least one question. Moodle records the project repository URL as https://github.com/vasilispandis/Project-Repo.git, and that GitHub repository is public. The files document the work actually present; no weekly progress is claimed without supporting evidence.

The human team is you and your cousin. Each person must write their own report from work they personally understand and runs they can reproduce. Start from `reports/INDIVIDUAL_REPORT_TEMPLATE.md`; review the shared code and evidence together, but do not copy one person's contribution into the other's report. AI assistance is disclosed in `DECISIONS.md`.

## Safety and scope

This prototype stages proposals; it never sends email, changes a real resident record, pays an invoice, or contacts a municipality. Invoice arithmetic is checked in code. The local demo has no multi-user authentication, so do not put real resident or financial data in it.
