"""Focused regression checks for the integrated local app."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import pipeline, retrieval, store
from app import llm
from app import server


class RouteTests(unittest.TestCase):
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
            "text": "Reports of a broken badge reader are service requests. Record the building and entrance. Do not promise a repair time.",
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
            "text": "Reports of a broken badge reader are service requests. Record the building and entrance. Do not promise a repair time.",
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
        self.assertIn("could not find a sufficiently relevant section", result["answer"])


class AnswerPromptTests(unittest.TestCase):
    def test_answer_prompt_prefers_relevant_guidance_before_abstaining(self) -> None:
        source = {
            "id": "commune-handbook#address-changes",
            "title": "Address changes",
            "text": "Staff should collect the new address and effective date.",
        }
        with patch.object(pipeline, "chat", return_value={
                "text": "Staff should collect the new address and effective date [DOC:commune-handbook#address-changes]",
                "model": "test-model",
        }) as model, patch.object(pipeline, "_guard_event"):
            answer, _, cited = pipeline._answer(
                "How do I register a new address?", "information", [source], "test-trace")

        system_prompt = model.call_args.args[0]
        self.assertIn("summarize what it supports before stating any limits", system_prompt)
        self.assertIn("do not describe relevant guidance as missing", system_prompt)
        self.assertIn("collect the new address and effective date", answer)
        self.assertEqual(cited, ["commune-handbook#address-changes"])


class ApprovalTests(unittest.TestCase):
    def test_case_memory_only_shortcuts_clear_status_requests(self) -> None:
        self.assertTrue(pipeline._asks_case_status("What is the status of this case?"))
        self.assertTrue(pipeline._asks_case_status("Can you update me on this case?"))
        self.assertFalse(pipeline._asks_case_status(
            "Please update the handbook with the repair instructions."))

    def test_approval_is_idempotent_and_case_is_lookupable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(store, "DB_PATH", Path(temp_dir, "cases.sqlite3")):
            proposal_id = store.propose_case("service_request", ["handbook#repairs"])
            first = store.approve_proposal(proposal_id)
            second = store.approve_proposal(proposal_id)

            self.assertIsNotNone(first)
            self.assertEqual(first["case_id"], second["case_id"])
            self.assertEqual(store.get_case(first["case_id"])["source_ids"],
                             ["handbook#repairs"])
            self.assertIsNone(store.approve_proposal("unknown-proposal"))

    def test_explicit_case_handle_recalls_status_without_model_call(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(store, "DB_PATH", Path(temp_dir, "cases.sqlite3")):
            proposal_id = store.propose_case(
                "service_request", [
                    "commune-handbook#building-access-and-badge-readers",
                    "commune-handbook#building-access-and-badge-readers",
                ])
            approved = store.approve_proposal(proposal_id)
            with patch.object(pipeline, "_guard_event"), \
                 patch.object(pipeline, "_write_trace"):
                result = pipeline.process_request(
                    "What is the status of this case?",
                    case_handle=approved["case_id"],
                )

        self.assertIn("status: approved", result["answer"])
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
    def test_request_form_exposes_optional_case_memory_handle(self) -> None:
        page = server._page().decode("utf-8")
        self.assertIn('name="case_handle"', page)
        self.assertIn("Loads only the saved status, request type, and linked reference sections.", page)
        self.assertIn("no staff sign-in", page)

    def test_workspace_uses_neutral_brand_and_shows_honest_wait_state(self) -> None:
        page = server._page().decode("utf-8")
        self.assertIn("Service Desk Assistant", page)
        self.assertNotIn("town-hall", page.lower())
        self.assertNotIn("communedesk", page.lower())
        self.assertIn('id="processing" class="processing" role="status"', page)
        self.assertIn("The first request may take longer while the model loads.", page)
        self.assertIn("Use a realistic example with personal details removed.", page)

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
        self.assertIn("approval is not linked to a signed-in staff identity", page)
        self.assertIn("Approve and create demo case", page)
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
