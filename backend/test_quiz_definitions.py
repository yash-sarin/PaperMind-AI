import asyncio
import json
import re
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import fitz
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import chat
from app.schemas.chat import ChatRequest
from app.services.quiz_definition_service import build_source_definition_questions, collect_quiz_definitions
from app.services.quiz_service import build_quiz_question, collect_quiz_evidence, quiz_paper_text
from test_quiz import model_candidate, source


GLOSSARY = (
    "Key Concept Summaries:\n"
    "Epoch: One complete pass of all training data through the model. "
    "Loss Function: Measures how wrong predictions are. "
    "Optimizers: Algorithms that adjust weights to minimize loss. "
    "Kernels: Functions that enable SVM to handle non-linear data by mapping input into higher dimensions efficiently."
)
DATASET_INTRO = (
    "Experiments\nWe extensively evaluate the proposed Autoformer on six real-world benchmarks, "
    "covering five mainstream time series forecasting applications: energy, traffic, economics, weather and disease.\n"
    "Datasets\nHere is a description of the six experiment datasets: (1) ETT dataset contains the data recorded every"
)
DATASETS = (
    "consumption of 321 customers from 2012 to 2014. "
    "(3) Exchange [25] records the daily exchange rates of eight different countries ranging from 1990 to 2016. "
    "(4) Traffic2 is a collection of hourly data from California Department of Transportation, "
    "which describes the road occupancy rates measured by different sensors on San Francisco Bay area freeways. "
    "(5) Weather3 is recorded every 10 minutes for 2020 whole year, which contains 21 meteorological indicators, "
    "such as air temperature, humidity, etc. "
    "(6) ILI4 includes the weekly recorded influenza-like illness (ILI) patients data from Centers for Disease Control "
    "and Prevention of the United States between 2002 and 2021, which describes the ratio of patients seen with ILI "
    "and the total number of the patients."
)

ARCHIVED_RUNS = (
    "quiz-production-compat-conceptual-20261124-221917-148",
    "quiz-production-compat-technical-20261124-222042-338",
)


def read_archive(stem, suffix):
    folder = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification"
    return json.loads((folder / f"{stem}.{suffix}.json").read_text(encoding="utf-8"))


def chunk(text, page=1, number=0, filename="notes.pdf", section="Document"):
    return dict(filename=filename, page=page, chunk_number=number, section=section, text=text, preview=text)


def build(chunks):
    rejected = []
    return build_source_definition_questions(chunks, quiz_paper_text(chunks), 6, rejected), rejected


class QuizDefinitionTests(unittest.TestCase):
    def test_saved_indexes_yield_grounded_questions_under_the_actual_route_filters(self):
        for stem, expected in zip(ARCHIVED_RUNS, (4, 3), strict=True):
            with self.subTest(stem=stem):
                try:
                    points = read_archive(stem, "source-index")["result"]["points"]
                except FileNotFoundError:
                    self.skipTest("saved local index is unavailable")
                rows = [point["payload"] for point in points]
                filename = rows[0]["filename"]
                with patch.object(chat.QdrantService, "get_document_chunks", return_value=rows):
                    filtered = chat.QdrantService.get_full_paper(filename)
                questions, _ = build(filtered)
                self.assertGreaterEqual(len(questions), expected)
                with fitz.open(Path("uploads", filename)) as pdf:
                    for question in questions:
                        citation = re.search(rf" \({re.escape(filename)}, page (\d+)\)$", question.explanation)
                        self.assertIsNotNone(citation)
                        page = int(citation[1])
                        self.assertIn(question.correct_answer, question.explanation)
                        self.assertEqual(question.options[question.answer], question.correct_answer)
                        full_page = " ".join(unicodedata.normalize("NFKC", pdf[page - 1].get_text()).split())
                        self.assertRegex(full_page, rf"\b{re.escape(question.correct_answer)}(?:\b|\d)")

    def test_saved_bad_fallback_choices_and_missing_scope_are_rejected(self):
        for stem in ARCHIVED_RUNS:
            with self.subTest(stem=stem):
                try:
                    failed = read_archive(stem, "validation")
                    rows = [p["payload"] for p in read_archive(stem, "source-index")["result"]["points"]]
                except FileNotFoundError:
                    self.skipTest("saved local Quiz review is unavailable")
                for row in failed["question_reviews"]:
                    if row["manual_pass"]:
                        continue
                    evidence = row["explanation"].rsplit(" (", 1)[0]
                    chunks = [chunk for chunk in rows if (
                        chunk["page"], chunk["chunk_number"]
                    ) == (row["page"], row["matching_indexed_chunks"][0])]
                    sources = collect_quiz_evidence(chunks)
                    source_id = next(key for key, source in sources.items() if source.text == evidence)
                    reasons = []
                    candidate = dict(
                        source_id=source_id, correct_answer=row["correct_answer"],
                        distractors=[option for i, option in enumerate(row["options"]) if i != row["answer"]],
                    )
                    self.assertIsNone(build_quiz_question(
                        candidate, chunks, sources, require_model_shape=True, on_reject=reasons.append,
                    ))
                    expected = "distractor_repeats_clue_word" if row["correct_answer"] == "supervised learning" else "component_missing_named_scope"
                    self.assertEqual(reasons, [expected])

    def test_glossary_uses_only_explicit_definitions_and_peer_terms(self):
        rows = [chunk(GLOSSARY)]
        with patch("app.services.quiz_service.random.shuffle", side_effect=lambda choices: choices.reverse()):
            questions, rejected = build(rows)
        self.assertFalse(rejected)
        self.assertEqual({q.correct_answer for q in questions}, {"Epoch", "Loss Function", "Optimizers", "Kernels"})
        for q in questions:
            self.assertEqual(q.answer, 3)
            self.assertEqual(q.options[q.answer], q.correct_answer)
            self.assertEqual(len(set(q.options)), 4)
            self.assertIn("Key Concept Summaries", q.question)
            self.assertIn("(notes.pdf, page 1)", q.explanation)

    def test_actual_decision_tree_scope_extracted_but_no_incompatible_distractors_used(self):
        rows = [
            chunk("Machine Learning Summary Notes\nDecision Tree – How It Works\n"
                  "A Decision Tree is a supervised learning algorithm used for both classification and regression tasks. "
                  "It splits the dataset into branches based on feature values, forming a tree-like structure. "
                  "Each internal node tests an attribute, each branch represents an outcome, and each leaf node "
                  "represents a class label or output value."),
            chunk(GLOSSARY, number=2),
        ]
        definitions = collect_quiz_definitions(rows)
        decision_tree = next(d for d in definitions if d.term == "Decision Tree")
        self.assertEqual(decision_tree.scope, "Decision Tree – How It Works")
        self.assertIn("classification and regression", decision_tree.meaning)
        self.assertNotIn("attribute", [d.term for d in definitions])
        questions, rejected = build(rows)
        self.assertEqual(len(questions), 4)
        self.assertNotIn("Decision Tree", [o for q in questions for o in q.options])
        self.assertIn("insufficient_verified_definition_choices", [r["reason"] for r in rejected])

    def test_actual_autoformer_dataset_scope_and_footnotes_survive_only_verified_list(self):
        rows = [chunk(DATASET_INTRO, 6, 4, "com.pdf"),
                chunk(DATASETS, 7, 4, "com.pdf"),
                chunk("2http://example.com\n3https://example.com\n4https://example.com", 7, 6, "com.pdf")]
        definitions = collect_quiz_definitions(rows)
        self.assertEqual({d.term for d in definitions}, {"Exchange", "Traffic", "Weather", "ILI"})
        self.assertTrue(all(d.scope == "Autoformer experiments" for d in definitions))
        questions, rejected = build(rows)
        self.assertFalse(rejected)
        self.assertEqual(len(questions), 4)
        for q in questions:
            self.assertIn("Autoformer experiments", q.question)
            self.assertIn("(com.pdf, page 6)", q.explanation)
            self.assertTrue(q.explanation.endswith("(com.pdf, page 7)"))
        illness = next(q for q in questions if q.correct_answer == "ILI")
        self.assertNotIn("ILI", illness.question)
        self.assertIn("influenza-like illness (ILI)", illness.explanation)

    def test_incomplete_circular_and_ordinary_prose_are_not_definitions(self):
        rows = [chunk("Glossary:\nFragment: A method for extracting meaning from a\n\n"
                      "Glossary:\nEncoder: The encoder is a component that encodes information.\n\n"
                      "The result is a strong result from the latest measurements.")]
        self.assertEqual(collect_quiz_definitions(rows), [])

    def test_definition_cannot_swallow_another_glossary_entry(self):
        rows = [chunk("Glossary:\nTerm One: A description broken across\nTerm Two: A complete description of another concept.")]
        self.assertEqual(collect_quiz_definitions(rows), [])

    def test_numbered_dataset_list_ends_at_declared_count_and_footnotes_cannot_cross_documents(self):
        rows = [
            chunk(DATASET_INTRO, 6, 4, "com.pdf"),
            chunk(DATASETS, 7, 4, "com.pdf"),
            chunk("(7) Other records isolated samples during a later study.", 7, 5, "com.pdf"),
            chunk("2http://example.com\n3https://example.com\n4https://example.com", 7, 6, "unrelated.pdf"),
        ]
        self.assertEqual({d.term for d in collect_quiz_definitions(rows)}, {"Exchange"})

    def test_explicit_prose_retains_attested_named_preceding_scope(self):
        rows = [chunk("For Autoformer, the encoder starts with Phase Alignment. "
                      "Phase Alignment is defined as a model operation that shifts recurring time series. "
                      "Series Decomposition refers to a model operation that isolates seasonality.")]
        found = collect_quiz_definitions(rows)
        aligned = next(d for d in found if d.term == "Phase Alignment")
        self.assertEqual(aligned.scope, "For Autoformer")
        self.assertIn("For Autoformer", aligned.evidence.context)
        independent = next(d for d in found if d.term == "Series Decomposition")
        self.assertFalse(independent.scope)

    def test_aliases_and_near_identical_definitions_cannot_be_two_answers_or_choices(self):
        rows = [chunk(GLOSSARY + " Training Pass: One complete pass of all training data through the model. "
                      "Epoch is also known as Training Pass.")]
        questions, _ = build(rows)
        for q in questions:
            both = {"Epoch", "Training Pass"} <= set(q.options)
            self.assertFalse(both)
        self.assertFalse([q for q in questions if q.correct_answer in {"Epoch", "Training Pass"}])

    def test_multiple_meanings_of_same_term_are_rejected(self):
        rows = [chunk(GLOSSARY + " Epoch: A geometric boundary between adjacent sections.")]
        questions, rejected = build(rows)
        self.assertEqual(questions, [])
        self.assertIn("competing_definitions", [r["reason"] for r in rejected])

    def test_other_term_in_unrelated_sentence_does_not_make_it_correct(self):
        rows = [chunk(GLOSSARY.replace(
            "the model. Loss Function:", "the model. An optimizer can also be used during training. Loss Function:"
        ))]
        choices = next(q.options for q in build(rows)[0] if q.correct_answer == "Epoch")
        self.assertIn("Optimizers", choices)

    def test_no_pooling_of_peer_terms_from_unrelated_scopes(self):
        first, latter = GLOSSARY.split("Optimizers:")
        rows = [chunk(first, 1, 0), chunk("Key Concept Summaries:\nOptimizers:" + latter, 2, 0)]
        self.assertEqual(build(rows)[0], [])


class QuizDefinitionRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_numeric_and_glossary_questions_merge_without_model_generation(self):
        rows = [chunk(GLOSSARY), chunk("Introduction. The input length exceeds 48 points in the long-range test.", 2, 0)]
        with (patch.object(chat.QdrantService, "get_full_paper", return_value=rows),
              patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock) as ollama):
            result = await chat.generate_quiz(ChatRequest(question="Make a quiz", filename="notes.pdf"))
        self.assertEqual(len(result.questions), 5)
        self.assertEqual(result.questions[0].correct_answer, "48")
        ollama.assert_not_awaited()

    async def test_budget_keeps_completed_batches_and_reports_partial_result(self):
        async def complete_then_cancel(*args, **kwargs):
            if ollama.await_count == 1:
                return {"questions": [model_candidate()]}
            await asyncio.sleep(1)
            self.fail("The timed-out batch should be cancelled")

        app = FastAPI()
        app.include_router(chat.router, prefix="/api/v1")
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
            patch.object(chat, "batch_chunks", return_value=[[source()], [source(page=5)]]),
            patch.object(chat, "QUIZ_FALLBACK_SECONDS", 0.10),
            patch.object(chat, "QUIZ_BATCH_SECONDS", 0.025),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock, side_effect=complete_then_cancel) as ollama,
            TestClient(app) as client,
        ):
            response = client.post("/api/v1/quiz", json={"question": "Make a quiz", "filename": "notes.pdf"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-PaperMind-Quiz-Partial"], "fallback-timeout")
        self.assertEqual(len(response.json()["questions"]), 1)
        self.assertEqual(ollama.await_count, 2)
        self.assertTrue(all(call.kwargs["num_gpu"] == 0 for call in ollama.await_args_list))

    async def test_total_fallback_deadline_aborts_ollama_and_returns_an_explicit_502(self):
        async def slow(*args, **kwargs):
            await asyncio.sleep(1)
            self.fail("The budget should stop the first call")

        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
            patch.object(chat, "batch_chunks", return_value=[[source()]] * 4),
            patch.object(chat, "QUIZ_FALLBACK_SECONDS", 0.025),
            patch.object(chat, "QUIZ_BATCH_SECONDS", 1),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock, side_effect=slow) as ollama,
        ):
            with self.assertRaises(HTTPException) as error:
                await chat.generate_quiz(ChatRequest(question="Make a quiz", filename="notes.pdf"))
        self.assertEqual(error.exception.status_code, 502)
        self.assertIn("timed out", error.exception.detail)
        self.assertEqual(ollama.await_count, 1)
