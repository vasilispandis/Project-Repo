# CommuneDesk showcase rehearsal

**Tuesday 15 December 2026 in the Week 14 practical.** BICS meets at 10:15 in Maison du Savoir 1.601. BINFO meets at 14:00 in Maison du Nombre 1.010. Check Moodle for the group running order. The [project brief](https://moodle.uni.lu/mod/page/view.php?id=450080) specifies four items in about six minutes.

This is the four-part rehearsal assembled from the project notes and available evidence. The supplied local files do not include the exact Moodle wording of the four showcase items; follow the Moodle practical if its instructions differ.

| Time | Show | Evidence to have open |
|---|---|---|
| 0:00–2:30 | Submit `How do I register a new address?` with staging checked. Point out the cited address section, the answer, and technical run details. Show the pending proposal, approve it, then open the created case. | [December 14 HTTP rehearsal](../artifacts/app_showcase_http_20261214.json): cited address section, zero cases before approval, one after, and successful lookup. The live answer was corrected to provide the supported address-change steps. |
| 2:30–3:20 | Submit the form empty. The page submits to its same-origin `/request` endpoint; the server returns the `empty_input` block, trace ID, and message. Point out that no model call or case creation follows. | The live in-app checks show the current trace ID and verify `fired=true` and `action=block`. See [browser check evidence](../artifacts/app_showcase_browser_checks_20261214.json). |
| 3:20–4:20 | Click **Run checks** in the app, then **Run all checks**. Point to keyword and dense retrieval metrics. The latest run scored keyword Recall@3 9/10 and MRR@3 0.800; dense scored 10/10 and 0.850 over ten labeled cases. Explain that this measures source ranking only. | [December 14 keyword run](../artifacts/app_showcase_keyword_20261214.json) · [December 14 dense run](../artifacts/app_showcase_dense_20261214.json). Both make zero judge-model calls. |
| 4:20–6:00 | Show the invoice degradation result as a saved experiment, not a live six-minute OCR run. Under low-quality compression and blur, the vision model misread two invoice IDs; missing amounts caused refusal. Explain that code can catch missing or inconsistent values but cannot verify that a plausible-looking ID was read from the pixels correctly. | [Team-photo results](../artifacts/week09_team_photo_live.json) · [Week 9 report](../DECISIONS.md#week-9--vision-extraction-and-code-checks). The recorded vision calls took about 180–390 seconds each; live OCR is too slow for this six-minute slot. |

## Run the checks from the app

Open `http://127.0.0.1:8012`, click **Run checks**, then **Run all checks**. This runs the regression suite, empty-input guard, a live short `badge` prompt, keyword and dense retrieval evaluation, and deterministic invoice validation. The invoice card is a guardrail test, not a live image OCR run. Warm Ollama before presenting; a cold model may take longer.

To continue a request such as `badge`, use the **Continue this conversation** box under the answer. Reply to its question in your own words, for example: “Yes, the reader at the library east entrance stopped recognizing my badge around 9 am.” The app carries the earlier request and answer into the follow-up. For the address approval demo, submit the address question, check **Prepare a case after review**, get guidance, review it, approve, and open the case link.

Use the lab's saved invoice evidence for the final weakness discussion; a live OCR call may exceed the entire six-minute slot.

Both members should take a turn, explaining a choice they personally helped make. Be ready to name a rejected architecture, a measured trade-off, the remaining risk, and the first fix you would make with another week. Read the report and the traces together before rehearsing.
