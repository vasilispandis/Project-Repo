# CommuneDesk showcase rehearsal

**Tuesday 15 December 2026 in the Week 14 practical.** BICS meets at 10:15 in Maison du Savoir 1.601. BINFO meets at 14:00 in Maison du Nombre 1.010. Check Moodle for the group running order. The [project brief](https://moodle.uni.lu/mod/page/view.php?id=450080) specifies four items in about six minutes.

| Time | Show | Evidence to have open |
|---|---|---|
| 0:00–2:30 | Submit `How do I register a new address?` with staging checked. Point out the cited section, wall time, token counts, and local API charge. Show the pending state, approve it, then open the case link. | [Approval rehearsal](../artifacts/app_approval_rehearsal.json). It measured zero case rows before approval and exactly one after an approval retry. |
| 2:30–3:20 | Submit an empty form. Point to the matching trace ID and the `empty_input` event with `fired=true` and `action=block`. | [Guard events](../artifacts/guard_events.jsonl), trace `987b8878-8ae9-4684-b1ca-c070a6792afd` from the rehearsal. Use the ID from the live response during the showcase. |
| 3:20–4:20 | Run `python -m app.evaluate`. Explain Recall@3 9/10 for both modes on ten labeled questions on December 10. Dense had MRR@3 0.850 to keyword's 0.683 and ranked all four paraphrase labels first. Point out the single miss in each mode. | [Keyword results](../artifacts/app_retrieval_keyword_comparison.json) · [Dense results](../artifacts/app_retrieval_dense_comparison.json). [The unsupported-fee check](../artifacts/app_unsupported_fee_live.json) separately records one appropriate response. |
| 4:20–6:00 | Volunteer one weakness. The dense fee refusal cited two unrelated sections because the guard checks whether a source ID was retrieved. Explain how you would measure citation relevance. If you demonstrate vision, explain how three incorrect amounts can still pass arithmetic when they reconcile and why staff review remains mandatory. | [Dense refusal trace summary](../artifacts/app_unsupported_fee_dense_live.json) · [Week 9 live extraction](../artifacts/week09_extractions_live.json). |

Warm the installed text model before the slot and confirm the current retrieval mode. The December 9 rehearsal used `qwen2.5:7b` on port `11434` and measured 69.73 s for the staging request. Keep the saved trace open in case the machine is slow. The fallback can still demonstrate the separate approval flow. If it runs, identify it as the keyword and rule fallback on screen.

Both members should take a turn, explaining a choice they personally helped make. Be ready to name a rejected architecture, a measured trade-off, the remaining risk, and the first fix you would make with another week. Read the report and the traces together before rehearsing.

## Before the Friday submission

- Freeze the repository at a commit the teaching team can access. Run `python -m project.verify --require-all` and the model-free CI commands on that commit. Run the official `python starter/check_submission.py --strict` when the Week 14 checker is available. The project verifier only checks the local evidence contracts and file presence.
- In [Moodle](https://moodle.uni.lu/mod/assign/view.php?id=450087) by **Friday 11 December 2026 at 23:59**, enter the exact commit URL, upload `DECISIONS.md`, and include one independently written individual report per member.
- Review the [red-team summary](WEEK12_RED_TEAM.md) and make sure the AI-use declaration covers the final set of changes.
