# CommuneDesk (Project-Repo)

Project Repository for group 15.

CommuneDesk is a local-first prototype for a fictional town-hall service desk. A staff member can submit a resident message or invoice image, retrieve relevant handbook sections, check extracted invoice arithmetic, and stage a case for human approval.

The course labs use fictional commune data. The included handbook is synthetic and must not be treated as real Luxembourg policy. The app talks only to a local Ollama server; it does not send requests to a hosted model service.

## What is here

- Request routing with evidence-span validation.
- Handbook retrieval using local Ollama embeddings when available, with a transparent lexical fallback.
- Grounded response generation that must cite retrieved document IDs.
- Optional invoice extraction with `qwen3-vl:4b` and deterministic field/arithmetic checks. A purchase order is optional.
- Random case/proposal handles and idempotent human approval in SQLite.
- Redacted traces and guard events: the logs record rule names and source IDs, not the resident's raw message or blocked text.
- A retrieval evaluation script and a small editable gold set.

## Run locally

Requirements: Python 3.11+ and Ollama 0.12.7 or later. Qwen3-VL requires that Ollama version. This scaffold uses `qwen3:4b-instruct` and `nomic-embed-text`; image extraction also needs `qwen3-vl:4b`.

```powershell
cd D:\GenAI-TownHall-Agent
.\scripts\start-ollama-d.ps1
.\scripts\pull-course-models.ps1
python -m app.server
```

The helper starts a separate local Ollama endpoint on port `11435` and stores its models under `D:\GenAI-TownHall-Agent\.ollama-models` (ignored by Git). It leaves the Ollama app/server on port `11434` alone. Open `http://127.0.0.1:8000`. If Ollama is unavailable, the demo falls back to rule routing, keyword retrieval, and an extractive answer with a citation.

To score retrieval without model calls:

```powershell
python -m app.evaluate
```

## Course integration status

The official Project Spine and supplied Week 1–12 lab materials are included; the Week 11 reference solution and local SQLite run databases are excluded from Git. Lab code and the integrated app are present, but implementation is not the same as completing every practical or producing the required evidence. Live local results now cover Weeks 1–4, 6–7, and part of Week 9; Week 10 has a live local judge run; Weeks 8, 11, and 12 have deterministic evidence. Week 9's full degradation and architecture tables are course-fixture replay, not live local measurements. Week 4's live prompt defenses all failed against the injected notice-board text, so the project does not treat prompt wording as a security gate. Read `DECISIONS.md` and `ROADMAP.md` before relying on any result: each number must be interpreted as a live local run, a course-fixture replay, or a deterministic simulation.

The local Ollama endpoint currently has `qwen3:4b-instruct`, `qwen2.5:7b`, `nomic-embed-text`, and `qwen3-vl:4b` installed. Week 9 now has a live clean-image extraction, a live INV-005 injection decision, and a separate course-fixture replay for the full degradation and architecture tables. The live clean run had two false alarms and no undetected wrong amount; it is a five-document synthetic sample, not a reliability estimate. The team still needs to photograph its own invoice. Weeks 13 and 14 materials were not among the supplied archives, so no work for them is claimed. Moodle records the project repository URL as https://github.com/vasilispandis/Project-Repo.git, and that GitHub repository is public. The files document the work actually present; no weekly progress is claimed without supporting evidence.

The human team is you and your cousin. Each person must write their own report from work they personally understand and runs they can reproduce. Start from `reports/INDIVIDUAL_REPORT_TEMPLATE.md`; review the shared code and evidence together, but do not copy one person's contribution into the other's report. AI assistance is disclosed in `DECISIONS.md`.

## Safety and scope

This prototype stages proposals; it never sends email, changes a real resident record, pays an invoice, or contacts a municipality. Invoice arithmetic is checked in code. The local demo has no multi-user authentication, so do not put real resident or financial data in it.
