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
- After explicit approval, a case stores the user-written request summary and suggested answer with its status, route, and linked handbook sections. Invoice images and the full conversation are not stored; older cases created before this change may contain only metadata.
- Redacted traces and guard events: the logs record rule names and source IDs, not the resident's raw message or blocked text.
- A retrieval evaluation script and a small editable gold set.

## Run locally

From a fresh clone, install the project spine with Python 3.11 or later. Ollama is optional for the text fallback and required for vision. The course configuration uses `qwen3:4b-instruct`, `nomic-embed-text`, and `qwen3-vl:4b`. Qwen3-VL needs Ollama 0.12.7 or later.

```powershell
python -m pip install -e .
$env:OLLAMA_URL = 'http://127.0.0.1:11434'
python -m app.server
```

Open `http://127.0.0.1:8000`. On a running Ollama server, use `ollama pull` with the model names above, or set `OLLAMA_CHAT_MODEL` to an installed text model. The two optional PowerShell helpers use a separate endpoint on port `11435` with models stored in `.ollama-models` inside the checkout. If Ollama is unavailable, the text demo uses rule routing, keyword retrieval, and an extractive answer with a citation.

## Optional online version

The repository includes a free Render setup in [DEPLOYMENT.md](DEPLOYMENT.md). The hosted instance cannot reach Ollama running on your computer, so online text requests use the handbook and deterministic fallback; invoice image extraction and showcase checks stay local. The free host may sleep when idle and clear its saved cases after a restart. Use example details only.

To score retrieval without model calls:

```powershell
python -m app.evaluate
python -m project.verify --require-all
```

Use `python -m app.evaluate --embeddings` for a separate run against the installed embedding model. This mode reports an error if it falls back to keyword retrieval. Both score only cases with a labeled source ID. Pass `--json PATH` to save a new run. The [showcase guide](reports/SHOWCASE.md) links the rehearsal evidence and final submission checks.

Run `python labs/week10/starter/01_free.py --week 9` to inspect the live and replay traces separately. With the local Llama model installed, repeat the fixed-label judge calibration using `python -m labs.week10.starter.03_cross_family --output judge-rehearsal.json`.

For Week 9's team-photographed invoice, write or print a fictional invoice and photograph the paper. Keep real identities and account details out of the image. Save the independently transcribed `net_amount`, `vat_amount`, and `total_amount` as numeric values in a JSON object. The three amounts are used for scoring after extraction. Run the six-variant sweep with Pillow and `qwen3-vl:4b` installed:

```powershell
$env:OLLAMA_URL = 'http://127.0.0.1:11434'
python labs/week09/starter/02_break.py --photo invoice.jpg --truth truth.json --output artifacts/week09_team_photo_live.json
```

Use the port your Ollama server is actually listening on. The report records the photo hash, conditions, parsed amounts, and per-variant verdicts. In the results, `WRONG` means at least one wrong amount passed every check. Read `call_failures` to identify transport and decoding failures separately from wrong amounts.

The team fixture `INV-015-LU` and its checked ground truth are in [the Week 9 images](labs/week09/images/team). For a machine where the default thinking calls run too slowly, `--no-think`, `--max-output-tokens`, and `--timeout-seconds` record the changed conditions in the result. The photo sweep saves each completed condition to the requested output file.

Reproduce the team photo's bounded CPU run from the project root:

```powershell
$env:OLLAMA_URL = 'http://127.0.0.1:11434'
python labs/week09/starter/02_break.py --photo labs/week09/images/team/INV-015-LU-photo.png --truth labs/week09/images/team/INV-015-LU-ground-truth.json --output week09-recheck.json --no-think --max-output-tokens 256 --timeout-seconds 400
```

For a separate local OCR comparison, install `rapidocr-onnxruntime==1.4.4` and use the same photo and truth files with `python labs/week09/starter/04_photo_ocr.py --photo invoice.png --truth truth.json --output week09_ocr.json`. This baseline relies on the invoice's printed labels and row layout.

## Course integration status

The repository includes the official Project Spine, the supplied Week 1–12 materials, and the integrated app. `DECISIONS.md` distinguishes live local runs, course-fixture replays, and deterministic simulations. The Week 11 reference solution and local SQLite run databases are excluded from Git.

Week 9 includes a live clean run on five supplied images, a separate course-fixture replay for their degradation and architecture tables, and a live six-variant sweep on the team's own photo. The team photo run produced three correct results and three refusals. [Live Week 9 photo results](artifacts/week09_team_photo_live.json) · [Local OCR comparison](artifacts/week09_team_photo_ocr.json)

Each team member writes their own report about the work they personally contributed and can defend. See the [individual report template](reports/INDIVIDUAL_REPORT_TEMPLATE.md) and the AI-use declaration in [DECISIONS.md](DECISIONS.md).

## Safety and scope

This prototype stages proposals; it never sends email, changes a real resident record, pays an invoice, or contacts a municipality. Invoice arithmetic is checked in code. The local demo has no multi-user authentication, so do not put real resident or financial data in it.
