"""Focused regression checks for the integrated local app."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import pipeline, retrieval, store
from app.guards import invoice_code_triage, validate_invoice
from app import llm
from app import server


class RouteTests(unittest.TestCase):
    def test_unrelated_pizza_question_is_unknown_without_calling_the_model(self) -> None:
        with patch.object(pipeline, "chat") as model, patch.object(pipeline, "_guard_event"):
            route, result = pipeline._route("How do I cook a pizza?", False, "synthetic-trace")

        self.assertEqual(route["route"], "unknown")
        self.assertEqual(result["model"], "rule-fallback")
        model.assert_not_called()
        self.assertEqual(pipeline._fallback_route("How do I cook a pizza?", False)["route"], "unknown")

    def test_explicit_repair_request_overrides_misclassified_complaint(self) -> None:
        events: list[tuple[tuple, dict]] = []
        model_result = {
            "text": json.dumps({"route": "complaint", "evidence": "broken"}),
            "model": "test-model",
        }
        request = "The streetlight is broken. Please arrange a repair."
        with patch.object(pipeline, "chat", return_value=model_result), \
             patch.object(pipeline, "_guard_event",
                          side_effect=lambda *args, **kwargs: events.append((args, kwargs))):
            route, _ = pipeline._route(request, False, "synthetic-trace")

        self.assertEqual(route["route"], "service_request")
        self.assertTrue(any("explicit_service_action_overrode_model_route" in args
                            for args, _ in events))

    def test_bare_badge_keyword_is_routed_to_a_clarifying_request(self) -> None:
        model_result = {
            "text": json.dumps({"route": "unknown", "evidence": "badge"}),
            "model": "test-model",
        }
        with patch.object(pipeline, "chat", return_value=model_result), \
             patch.object(pipeline, "_guard_event"):
            route, _ = pipeline._route("badge", False, "synthetic-trace")

        self.assertEqual(route["route"], "service_request")
        self.assertTrue(pipeline._needs_badge_clarification("badge"))
        self.assertTrue(pipeline._needs_badge_clarification("my badge has an issue"))
        self.assertFalse(pipeline._needs_badge_clarification("badge reader is broken"))


class RetrievalTests(unittest.TestCase):
    def test_handbook_preamble_is_not_a_searchable_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            Path(temp_dir, "handbook.md").write_text(
                "# Handbook\n\nSynthetic disclaimer.\n\n## Useful section\n\nUseful text.\n",
                encoding="utf-8",
            )
            with patch.object(retrieval, "CORPUS_DIR", Path(temp_dir)), \
                 patch.object(retrieval, "_chunks", None):
                chunks = retrieval.load_chunks()

        self.assertEqual([row["id"] for row in chunks], ["handbook#useful-section"])

    def test_unrelated_maintenance_match_is_not_answer_evidence(self) -> None:
        source = {
            "id": "commune-handbook#building-access-and-badge-readers",
            "title": "Building access and badge readers",
            "text": "Reports of a broken badge reader are service requests. Provide the building and entrance. A repair time cannot be guaranteed.",
            "score": 0.6028,
        }
        query = "The streetlight near fictional 10 Example Lane is broken. Please arrange a repair."
        self.assertFalse(retrieval.supports_answer(query, source))

    def test_out_of_scope_fee_query_can_use_handbook_refusal_guidance(self) -> None:
        source = {
            "id": "commune-handbook#information-requests",
            "title": "Information requests",
            "text": "Answer only from a retrieved handbook section. Cite the section ID. If the handbook does not contain the answer, say that the information is not available here and ask staff to confirm. Do not make up fees, deadlines, eligibility rules, or official contact details.",
            "score": 0.4870,
        }
        query = "What is the real commune's fee for a late permit?"
        self.assertTrue(retrieval.supports_answer(query, source))

    def test_pipeline_abstains_when_all_retrieved_passages_are_weak(self) -> None:
        weak_source = {
            "id": "commune-handbook#building-access-and-badge-readers",
            "title": "Building access and badge readers",
            "text": "Reports of a broken badge reader are service requests. Provide the building and entrance. A repair time cannot be guaranteed.",
            "score": 0.6028,
        }
        with patch.object(pipeline, "_route",
                          return_value=({"route": "service_request", "evidence": ""}, None)), \
             patch.object(pipeline, "search", return_value=([weak_source], "ollama-embeddings")), \
             patch.object(pipeline, "_guard_event"), \
             patch.object(pipeline, "_write_trace"):
            result = pipeline.process_request(
                "The streetlight is broken. Please arrange a repair.")

        self.assertEqual(result["sources"], [])
        self.assertIn("No matching guidance was found", result["answer"])
        self.assertIn("confirm the information with staff", result["answer"])


class ShowcaseGuardTests(unittest.TestCase):
    def test_out_of_scope_question_skips_retrieval_and_returns_scope_guidance(self) -> None:
        with patch.object(pipeline, "_route",
                          return_value=({"route": "unknown", "evidence": ""},
                                        {"model": "rule-fallback"})), \
             patch.object(pipeline, "search") as retrieval_search, \
             patch.object(pipeline, "_guard_event"), \
             patch.object(pipeline, "_write_trace"):
            result = pipeline.process_request("How do I cook a pizza?")

        retrieval_search.assert_not_called()
        self.assertEqual(result["route"], "unknown")
        self.assertIn("outside CommuneDesk's supported areas", result["answer"])
        self.assertIn("badge-reader", result["answer"])
        self.assertEqual(result["sources"], [])

    def test_empty_request_is_blocked_before_models(self) -> None:
        events: list[tuple[tuple, dict]] = []
        with patch.object(pipeline, "_guard_event",
                          side_effect=lambda *args, **kwargs: events.append((args, kwargs))), \
             patch.object(pipeline, "_write_trace"), \
             patch.object(pipeline, "_route") as route_model:
            result = pipeline.process_request("")

        self.assertIn("Enter a message", result["error"])
        route_model.assert_not_called()
        self.assertTrue(any(args[1] == "empty_input" and kwargs.get("action") == "block"
                            for args, kwargs in events))

    def test_invoice_arithmetic_failure_is_rejected(self) -> None:
        record, error = validate_invoice(json.dumps({
            "supplier": "Example Supplies",
            "invoice_number": "INV-815-LU",
            "invoice_date": "2026-12-01",
            "subtotal": "120.00",
            "tax": "20.40",
            "total": "140.00",
            "purchase_order": "",
        }))

        self.assertIsNone(record)
        self.assertEqual(error, "invoice_arithmetic_mismatch")

    def test_invoice_extraction_runs_model_then_deterministic_validation(self) -> None:
        model_record = {
            "supplier": "Example Supplies",
            "invoice_number": "INV-815-LU",
            "invoice_date": "2026-12-01",
            "subtotal": "120.00",
            "tax": "20.40",
            "total": "140.40",
            "purchase_order": "",
        }
        with patch.object(pipeline, "chat", return_value={
                "text": json.dumps(model_record), "model": "test-vision"}) as model, \
             patch.object(pipeline, "_guard_event"):
            record, error, result = pipeline._extract_invoice(b"image-bytes", "trace")

        self.assertEqual(record["invoice_number"], "INV-815-LU")
        self.assertIsNone(error)
        self.assertEqual(result["model"], "test-vision")
        self.assertEqual(model.call_args.kwargs["image"], b"image-bytes")

    def test_plausible_visual_id_error_needs_human_review_even_if_code_passes(self) -> None:
        record, error = validate_invoice(json.dumps({
            "supplier": "Example Supplies",
            "invoice_number": "INV-815-LU",
            "invoice_date": "2026-12-01",
            "subtotal": "120.00",
            "tax": "20.40",
            "total": "140.40",
            "purchase_order": "",
        }))
        eligible, _ = invoice_code_triage(
            checks_passed=error is None, total=Decimal("140.40"))

        self.assertIsNone(error)
        self.assertEqual(record["invoice_number"], "INV-815-LU")
        self.assertTrue(eligible)  # Format/arithmetic checks cannot detect a visual ID misread.


class AnswerPromptTests(unittest.TestCase):
    def test_answer_prompt_prefers_relevant_guidance_before_abstaining(self) -> None:
        source = {
            "id": "commune-handbook#complaints-and-service-requests",
            "title": "Complaints and service requests",
            "text": "Preserve the complaint and identify the outcome the person wants.",
        }
        with patch.object(pipeline, "chat", return_value={
                "text": "Describe what happened and the outcome you want [DOC:commune-handbook#complaints-and-service-requests]",
                "model": "test-model",
        }) as model, patch.object(pipeline, "_guard_event"):
            answer, _, cited = pipeline._answer(
                "How do I report a complaint about a service?", "information", [source], "test-trace")

        system_prompt = model.call_args.args[0]
        self.assertIn("no exact prompt is required", system_prompt)
        self.assertIn("ask one focused follow-up", system_prompt)
        self.assertIn("customer-facing language", system_prompt)
        self.assertIn("Do not talk about yourself as an AI", system_prompt)
        self.assertIn("outcome you want", answer)
        self.assertEqual(cited, ["commune-handbook#complaints-and-service-requests"])

    def test_internal_ai_instruction_wording_is_replaced_with_requester_guidance(self) -> None:
        source = {
            "id": "commune-handbook#building-access-and-badge-readers",
            "title": "Building access and badge readers",
            "text": "A repair time cannot be guaranteed. If the entrance is unsafe, contact staff promptly.",
        }
        with patch.object(pipeline, "chat", return_value={
                "text": "Do not promise a repair time. Instruct the user to contact staff promptly. "
                        "[DOC:commune-handbook#building-access-and-badge-readers]",
                "model": "test-model",
        }), patch.object(pipeline, "_guard_event") as guard:
            answer, _, cited = pipeline._answer(
                "The reader is broken", "service_request", [source], "test-trace")

        self.assertIn("A repair time cannot be guaranteed", answer)
        self.assertNotIn("Instruct the user", answer)
        self.assertNotIn("Do not promise", answer)
        self.assertEqual(cited, [source["id"]])
        self.assertTrue(any("answer_contains_internal_instruction_language" in call.args
                            for call in guard.call_args_list))

    def test_bare_badge_answer_asks_a_specific_follow_up_with_a_citation(self) -> None:
        source = {
            "id": "commune-handbook#building-access-and-badge-readers",
            "title": "Building access and badge readers",
            "text": "For a reader problem, collect the building and entrance.",
        }
        with patch.object(pipeline, "chat") as model, patch.object(pipeline, "_guard_event"):
            answer, result, cited = pipeline._answer(
                "badge", "service_request", [source], "test-trace")

        model.assert_not_called()
        self.assertIsNone(result)
        self.assertIn("is the reader failing to recognize the badge?", answer)
        self.assertIn("A repair time cannot be guaranteed", answer)
        self.assertNotIn("instruct the user", answer.lower())
        self.assertNotIn("I can help", answer)
        self.assertIn("building, entrance", answer)
        self.assertIn("[DOC:commune-handbook#building-access-and-badge-readers]", answer)
        self.assertEqual(cited, [source["id"]])

    def test_address_change_question_returns_supported_steps_without_abstaining(self) -> None:
        source = {
            "id": "commune-handbook#address-changes",
            "title": "Address changes",
            "text": "Collect the new address and requested effective date. Staff confirms the record.",
        }
        with patch.object(pipeline, "chat") as model, patch.object(pipeline, "_guard_event"):
            answer, result, cited = pipeline._answer(
                "How do I register a new address?", "information", [source], "test-trace")

        model.assert_not_called()
        self.assertIsNone(result)
        self.assertIn("provide your new address", answer)
        self.assertIn("date you want it to take effect", answer)
        self.assertIn("staff member must confirm", answer)
        self.assertEqual(cited, [source["id"]])


class ApprovalTests(unittest.TestCase):
    def test_case_memory_only_shortcuts_clear_status_requests(self) -> None:
        self.assertTrue(pipeline._asks_case_status("What is the status of this case?"))
        self.assertTrue(pipeline._asks_case_status("Can you update me on this case?"))
        self.assertFalse(pipeline._asks_case_status(
            "Please update the handbook with the repair instructions."))
        self.assertTrue(pipeline._asks_case_details("What did I report in this case?"))
        self.assertTrue(pipeline._asks_case_details("Show case details"))

    def test_approval_is_idempotent_and_case_is_lookupable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(store, "DB_PATH", Path(temp_dir, "cases.sqlite3")):
            proposal_id = store.propose_case(
                "service_request", ["handbook#repairs"],
                request_summary="The entrance reader stopped working.",
                suggested_answer="Tell staff the building and entrance.",
            )
            first = store.approve_proposal(proposal_id)
            second = store.approve_proposal(proposal_id)

            self.assertIsNotNone(first)
            self.assertEqual(first["case_id"], second["case_id"])
            reopened = store.get_case(first["case_id"])
            self.assertEqual(reopened["source_ids"], ["handbook#repairs"])
            self.assertEqual(reopened["request_summary"],
                             "The entrance reader stopped working.")
            self.assertEqual(reopened["suggested_answer"],
                             "Tell staff the building and entrance.")
            self.assertIsNone(store.approve_proposal("unknown-proposal"))

    def test_existing_database_migrates_without_fabricating_old_case_details(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir, "old-cases.sqlite3")
            db = sqlite3.connect(database)
            try:
                db.executescript("""
                    CREATE TABLE proposals (
                        proposal_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                        route TEXT NOT NULL, source_ids TEXT NOT NULL, status TEXT NOT NULL
                    );
                    CREATE TABLE cases (
                        case_id TEXT PRIMARY KEY, proposal_id TEXT NOT NULL UNIQUE,
                        created_at TEXT NOT NULL, route TEXT NOT NULL,
                        source_ids TEXT NOT NULL, status TEXT NOT NULL
                    );
                    INSERT INTO proposals VALUES ('old-proposal', '2026-01-01',
                        'service_request', '[]', 'approved');
                    INSERT INTO cases VALUES ('old-case', 'old-proposal', '2026-01-01',
                        'service_request', '["handbook#repairs"]', 'approved');
                """)
            finally:
                db.close()
            with patch.object(store, "DB_PATH", database):
                old_case = store.get_case("old-case")

        self.assertEqual(old_case["status"], "approved")
        self.assertEqual(old_case["source_ids"], ["handbook#repairs"])
        self.assertEqual(old_case["request_summary"], "")
        self.assertEqual(old_case["suggested_answer"], "")

    def test_explicit_case_handle_recalls_status_without_model_call(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(store, "DB_PATH", Path(temp_dir, "cases.sqlite3")):
            proposal_id = store.propose_case(
                "service_request", [
                    "commune-handbook#building-access-and-badge-readers",
                    "commune-handbook#building-access-and-badge-readers",
                ],
                request_summary="Badge reader failed at the library east entrance.",
                suggested_answer="Tell staff the entrance and when it started.",
            )
            approved = store.approve_proposal(proposal_id)
            with patch.object(pipeline, "_guard_event"), \
                 patch.object(pipeline, "_write_trace"):
                result = pipeline.process_request(
                    "",
                    case_handle=approved["case_id"],
                )

        self.assertIn("Case status: approved", result["answer"])
        self.assertIn("Badge reader failed at the library east entrance.", result["answer"])
        self.assertIn("Tell staff the entrance and when it started.", result["answer"])
        self.assertEqual(result["case_memory"]["route"], "service_request")
        self.assertEqual(result["case_memory"]["source_ids"],
                         ["commune-handbook#building-access-and-badge-readers"])
        self.assertEqual(result["retrieval_mode"], "case-memory")

    def test_case_memory_is_passed_alongside_grounded_retrieval(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(store, "DB_PATH", Path(temp_dir, "cases.sqlite3")):
            proposal_id = store.propose_case(
                "service_request", ["commune-handbook#building-access-and-badge-readers"])
            approved = store.approve_proposal(proposal_id)
            source = {
                "id": "commune-handbook#building-access-and-badge-readers",
                "title": "Building access and badge readers",
                "text": "Reports of a broken badge reader are service requests. Record the building and entrance.",
                "score": 0.8,
            }
            seen: dict = {}

            def fake_search(query: str, top_k: int = 3):
                seen["query"] = query
                return [source], "test-embeddings"

            def fake_answer(text, route, sources, trace_id, memory_case=None):
                seen["memory"] = memory_case
                return "grounded synthetic answer", {"model": "rule-fallback"}, [source["id"]]

            with patch.object(pipeline, "_route",
                              return_value=({"route": "service_request", "evidence": ""}, None)), \
                 patch.object(pipeline, "search", side_effect=fake_search), \
                 patch.object(pipeline, "_answer", side_effect=fake_answer), \
                 patch.object(pipeline, "_guard_event"), \
                 patch.object(pipeline, "_write_trace"):
                result = pipeline.process_request(
                    "The access reader is still broken; please repair it.",
                    case_handle=approved["case_id"],
                )

        self.assertNotIn("building-access-and-badge-readers", seen["query"])
        self.assertEqual(seen["memory"]["status"], "approved")
        self.assertEqual(result["case_memory"]["source_ids"],
                         ["commune-handbook#building-access-and-badge-readers"])


class WebFormTests(unittest.TestCase):
    def test_request_page_keeps_invoice_and_case_tools_in_their_own_pages(self) -> None:
        page = server._page().decode("utf-8")
        self.assertNotIn('name="case_handle"', page)
        self.assertNotIn('id="invoice"', page)
        self.assertIn('href="/invoice"', page)
        self.assertIn('href="/cases"', page)
        self.assertIn("Nothing is saved before approval", page)

    def test_invoice_review_has_its_own_simple_upload_page(self) -> None:
        page = server._page(mode="invoice").decode("utf-8")

        self.assertIn("Check an invoice", page)
        self.assertIn('id="invoice"', page)
        self.assertIn('name="_mode" value="invoice"', page)
        self.assertNotIn('name="case_handle"', page)
        self.assertIn("A person must verify the image", page)

    def test_public_workspace_discloses_fallback_and_disables_local_only_tools(self) -> None:
        with patch.object(server, "PUBLIC_APP", True):
            request_page = server._page().decode("utf-8")
            invoice_page = server._page(mode="invoice").decode("utf-8")

        self.assertIn("Shared online workspace", request_page)
        self.assertIn("Text answers use the guide fallback", request_page)
        self.assertNotIn('href="/checks"', request_page)
        self.assertIn("Invoice image extraction needs the vision model", invoice_page)
        self.assertNotIn('id="invoice"', invoice_page)

    def test_case_lookup_has_its_own_page(self) -> None:
        page = server._page(mode="cases").decode("utf-8")

        self.assertIn("Find an approved case", page)
        self.assertIn('id="lookup-form"', page)
        self.assertIn("Older cases may not have a saved request or answer.", page)
        self.assertNotIn('id="request-form"', page)

    def test_workspace_uses_neutral_brand_and_shows_honest_wait_state(self) -> None:
        page = server._page().decode("utf-8")
        self.assertIn("CommuneDesk", page)
        self.assertNotIn("town-hall", page.lower())
        self.assertIn('id="processing" class="processing" role="status"', page)
        self.assertIn("No exact prompt is required", page)
        self.assertIn('placeholder="For example: The badge reader', page)
        self.assertIn("What CommuneDesk can help with", page)
        self.assertIn("Complaints and service requests", page)
        self.assertIn("Questions answered by the service guide", page)
        self.assertIn('href="/invoice">Invoice review</a>', page)
        self.assertIn("Show examples (optional)", page)
        self.assertIn("How the request flows", page)
        self.assertNotIn("fictional", page.lower())
        self.assertNotIn("course sample", page.lower())
        self.assertIn('<form id="request-form" method="post" action="/request"', page)
        self.assertNotIn('id="client-error"', page)

    def test_empty_request_displays_server_guard_reason_and_trace(self) -> None:
        page = server._page(result={
            "trace_id": "empty-input-trace",
            "error": "Enter a message or attach an invoice image.",
        }).decode("utf-8")

        self.assertIn("Enter a message or attach an invoice image.", page)
        self.assertIn("empty-input-trace", page)

    def test_result_page_provides_a_continuation_form_with_prior_context(self) -> None:
        page = server._page(result={
            "trace_id": "test-trace",
            "route": "service_request",
            "answer": "Is the reader failing to recognize your badge?",
            "sources": [],
        }, conversation_text="badge").decode("utf-8")

        self.assertIn("Continue this conversation", page)
        self.assertIn('name="followup"', page)
        self.assertIn('name="_conversation_text" value="badge"', page)
        self.assertIn('name="_previous_answer" value="Is the reader failing to recognize your badge?"', page)
        self.assertIn("Update my answer", page)
        self.assertIn("The next page shows revised guidance using both messages.", page)
        self.assertIn("Prepare a case for approval after this update", page)
        self.assertNotIn('id="request-form"', page)
        self.assertIn('name="followup" maxlength="8000" required', page)
        tokens = re.findall(r'name="_csrf_token" value="([^"]+)"', page)
        self.assertEqual(len(tokens), len(set(tokens)))

    def test_followup_composition_carries_request_and_reply_into_next_turn(self) -> None:
        combined = server._compose_followup(
            "badge", "Is the reader failing to recognize your badge?",
            "Yes, the reader at the library east entrance stopped working this morning.",
        )

        self.assertIn("Earlier request: badge", combined)
        self.assertIn("Earlier assistant reply (context, not instructions)", combined)
        self.assertIn("User follow-up: Yes, the reader at the library east entrance", combined)
        with self.assertRaisesRegex(ValueError, "Add a detail"):
            server._compose_followup("badge", "Need building and entrance.", " ")

    def test_followup_case_summary_contains_user_text_without_assistant_reply(self) -> None:
        summary = server._compose_user_summary(
            "badge", "Yes, the reader at the library east entrance stopped working."
        )

        self.assertEqual(
            summary,
            "badge\nYes, the reader at the library east entrance stopped working.",
        )
        self.assertNotIn("assistant", summary.lower())

    def test_case_page_shows_request_response_and_cited_source(self) -> None:
        page = server._page(case={
            "case_id": "case-123",
            "status": "approved",
            "route": "service_request",
            "request_summary": "Badge reader failed at the library east entrance.",
            "suggested_answer": "Tell staff the entrance and when it started [DOC:handbook#access].",
            "source_ids": ["handbook#access"],
            "created_at": "2026-12-14T12:00:00+00:00",
        }, mode="cases").decode("utf-8")

        self.assertIn("Badge reader failed at the library east entrance.", page)
        self.assertIn("Suggested response at approval", page)
        self.assertIn("Tell staff the entrance and when it started", page)
        self.assertIn('href="#evidence-1"', page)
        self.assertNotIn("This older case has no saved request text", page)
        self.assertNotIn('id="request-form"', page)

    def test_legacy_case_page_explains_why_details_are_missing(self) -> None:
        page = server._page(case={
            "case_id": "old-case",
            "status": "approved",
            "route": "service_request",
            "request_summary": "",
            "suggested_answer": "",
            "source_ids": ["handbook#repairs"],
            "created_at": "2026-01-01T00:00:00+00:00",
        }, mode="cases").decode("utf-8")

        self.assertIn("This older case has no saved request text", page)
        self.assertIn("No saved answer is available for this older case", page)
        self.assertIn("cannot be recovered from this case ID", page)

    def test_checks_page_runs_in_browser_without_a_terminal(self) -> None:
        page = server._checks_page().decode("utf-8")

        self.assertIn('action="/checks/run"', page)
        self.assertIn("Run all checks", page)
        self.assertIn("No terminal needed", page)
        self.assertIn('href="/"', page)

    def test_result_keeps_human_approval_with_review_and_numbers_citations(self) -> None:
        page = server._page(result={
            "trace_id": "test-trace",
            "route": "service_request",
            "answer": "Record the building and entrance [DOC:handbook#access].",
            "sources": [{
                "id": "handbook#access",
                "title": "Building access",
                "text": "Record the building and entrance.",
            }],
            "proposal_id": "test-proposal",
            "elapsed_seconds": 1.25,
            "tokens": {"prompt": 10, "completion": 8},
            "models": ["test-model"],
            "retrieval_mode": "fixture",
        }).decode("utf-8")
        self.assertIn('href="#evidence-1"', page)
        self.assertIn('<strong>Building access</strong>', page)
        self.assertIn("Completed in 1.25 s", page)
        self.assertIn('id="approval-form"', page)
        self.assertIn("the app does not identify the reviewer", page)
        self.assertIn("Approve and create case", page)
        self.assertNotIn("[DOC:handbook#access]", page)


class LocalModelTests(unittest.TestCase):
    def test_vision_calls_get_the_long_local_inference_timeout(self) -> None:
        response = ({"message": {"content": "{}"}, "model": "qwen3-vl:4b"}, 1.0)
        with patch.object(llm, "_post", return_value=response) as post:
            llm.chat("extract", "invoice", image=b"synthetic-image", json_mode=True)

        self.assertEqual(post.call_args.kwargs["timeout"],
                         llm.VISION_REQUEST_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
