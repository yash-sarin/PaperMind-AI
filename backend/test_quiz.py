import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import fitz
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import chat
from app.schemas.chat import ChatRequest
from app.services import quiz_service
from app.services.quiz_fact_service import build_source_fact_questions
from app.services.quiz_service import (
    QuizEvidence,
    build_quiz_question,
    collect_quiz_evidence,
    quiz_evidence_context,
    quiz_paper_text,
)


EVIDENCE = "The distilling layer uses stride-2 max pooling to halve the sequence length."
CORRECT = "stride-2 max pooling"
OPTIONS = [CORRECT, "mean pooling", "a recurrent layer", "learned interpolation"]


def source(text=EVIDENCE, page=4, chunk_number=2):
    return {
        "filename": "comp.pdf",
        "page": page,
        "chunk_number": chunk_number,
        "section": "Document",
        "preview": text,
        "text": f"Overview. {text}" if chunk_number else text,
    }


def candidate(**updates):
    return {
        "evidence": EVIDENCE,
        "correct_answer": CORRECT,
        "options": OPTIONS,
        "page": 4,
        "chunk_number": 2,
        **updates,
    }


def model_candidate(**updates):
    return {
        "source_id": 1,
        "correct_answer": CORRECT,
        "distractors": OPTIONS[1:],
        **updates,
    }


def request(filename="comp.pdf"):
    return ChatRequest(question="Generate a quiz.", filename=filename)


class QuizQuestionTests(unittest.TestCase):
    def test_source_facts_on_saved_comp_index_stay_grounded_without_model_candidates(self):
        archive = (
            Path.home() / "AppData/Local/Temp/papermind-direct-api-verification"
            / "quiz-final-quality-gate-20261124-215010-145.source-index.json"
        )
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not archive.is_file() or not pdf_path.is_file():
            self.skipTest("Saved comp.pdf index and original PDF are required")
        points = json.loads(archive.read_bytes())["result"]["points"]
        with patch.object(chat.QdrantService, "get_document_chunks", return_value=[p["payload"] for p in points]):
            chunks = chat.QdrantService.get_full_paper("comp.pdf")
        rejects = []
        questions = build_source_fact_questions(chunks, quiz_paper_text(chunks), 6, rejects)
        self.assertGreaterEqual(len(questions), 3)
        self.assertEqual(rejects, [])
        with fitz.open(pdf_path) as pdf:
            for q in questions:
                with self.subTest(answer=q.correct_answer):
                    self.assertEqual(len(set(q.options)), 4)
                    self.assertEqual(q.options[q.answer], q.correct_answer)
                    evidence, page = q.explanation.rsplit(" (comp.pdf, page ", 1)
                    page = int(page[:-1])
                    literal = evidence.replace("the layer of encoder is chosen", "the layer of en- coder is chosen")
                    self.assertIn(literal, quiz_service._normalize(pdf[page - 1].get_text()))
                    self.assertTrue(any(literal in quiz_service._normalize(chunk["text"])
                                        for chunk in chunks if chunk["page"] == page))
        scoped = next(q for q in questions if q.correct_answer == "512")
        self.assertIn("For Informer", scoped.question)
        self.assertIn("For Informer", scoped.explanation)
        self.assertNotIn("en- coder", scoped.question + scoped.explanation)

    def test_source_facts_refuse_competing_values_ranges_and_damaged_evidence(self):
        chunks = [
            source("The total number of epochs is 8 for the selected setting."),
            source("The total number of epochs is 10.0 for the selected setting.", page=5),
            source("The prediction length is greater than 48 points or 64 points in the reported setting.", page=6),
            source("The batch size is 32 for the com- parison methods.", page=7),
            source("The batch size is 64 for the second test. For the test, the ratio is > or < zero.", page=8),
        ]
        rejects = []
        questions = build_source_fact_questions(chunks, quiz_paper_text(chunks), 6, rejects)
        self.assertEqual([q.correct_answer for q in questions], ["64"])
        self.assertEqual([row["reason"] for row in rejects], ["unresolved_numeric_fact"] * 2)
        self.assertTrue(all(row["strategy"] == "source_fact" for row in rejects))

    def test_symbol_only_answers_in_saved_failure_shape_still_reject(self):
        batch = [source("In the proof, the reported comparison uses > between the variables.")]
        evidence = collect_quiz_evidence(batch)
        self.assertEqual(build_source_fact_questions(batch, quiz_paper_text(batch), 6, []), [])
        for answer in (">", "> "):
            with self.subTest(answer=answer):
                reasons = []
                self.assertIsNone(build_quiz_question(
                    model_candidate(correct_answer=answer, distractors=["B1 < B2", "B1 > B2", "B1 = B2"]),
                    batch, evidence, require_model_shape=True, on_reject=reasons.append,
                ))
                self.assertEqual(reasons, ["invalid_option_text"])

    def test_reproduces_all_six_live_rejection_cases_without_repairing_answers(self):
        numeric = "The training procedure used 8 examples for each run."
        distractor_supported = f"The method uses {CORRECT} and mean pooling to reduce the sequence."
        cases = (
            (EVIDENCE, model_candidate(correct_answer="minimum pooling"), "answer_not_found"),
            (EVIDENCE, model_candidate(correct_answer="maximum pooling"), "answer_not_found"),
            (EVIDENCE, candidate(correct_answer="minimum pooling"), "answer_not_in_options"),
            (EVIDENCE, candidate(correct_answer="maximum pooling"), "answer_not_in_options"),
            (distractor_supported, model_candidate(), "alternative_supported_completion"),
            (numeric, model_candidate(correct_answer="8", distractors=["16", "32", "twenty four"]),
             "inconsistent_option_type"),
        )
        for index, (text, item, reason) in enumerate(cases, start=1):
            with self.subTest(candidate=index):
                batch = [source(text)]
                rejected = []
                self.assertIsNone(build_quiz_question(
                    item, batch, collect_quiz_evidence(batch), on_reject=rejected.append,
                ))
                self.assertEqual(rejected, [reason])

    def test_constructs_options_from_one_grounded_answer_and_three_distractors(self):
        numeric = "The training procedure used 8 examples for each run."
        batch = [source(numeric)]
        available = collect_quiz_evidence(batch)
        item = model_candidate(correct_answer=8, distractors=[16, "32", 24])
        question = build_quiz_question(item, batch, available, require_model_shape=True)
        self.assertIsNotNone(question)
        self.assertCountEqual(question.options, ["8", "16", "32", "24"])
        self.assertEqual(question.correct_answer, "8")
        self.assertEqual(question.options[question.answer], "8")
        self.assertIn("used 8 examples", question.explanation)

        for updates, reason in (
            ({"distractors": [16, "8", 24]}, "duplicate_options"),
            ({"distractors": [16, False, 24]}, "invalid_option_text"),
            ({"distractors": [16, 32.0, 24]}, "invalid_option_text"),
            ({"answer": 2}, "invalid_model_fields"),
            ({"correct_answer": 9}, "answer_not_found"),
        ):
            with self.subTest(updates=updates):
                rejected = []
                self.assertIsNone(build_quiz_question(
                    {**item, **updates}, batch, available, require_model_shape=True, on_reject=rejected.append,
                ))
                self.assertEqual(rejected, [reason])

    def test_replays_all_eight_saved_candidates_with_their_exact_indexed_excerpts(self):
        folder = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification"
        stem = folder / "quiz-consistency-acceptance-live-20261124-213511-522"
        paths = [Path(str(stem) + suffix) for suffix in (".rejections.json", ".validation.json", ".source-index.json")]
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not all(path.is_file() for path in [*paths, pdf_path]):
            self.skipTest("Saved candidate, excerpt, index and original PDF fixtures are required")
        diagnostics, validation, snapshot = [json.loads(path.read_bytes()) for path in paths]
        recorded = diagnostics["rejections"]
        excerpts = validation["rejection_evidence_replay"]
        chunks = [row["payload"] for row in snapshot["result"]["points"]]
        expected = [
            "source_metadata", "duplicate_options", "inconsistent_option_type", "overlapping_answer_choice",
            "overlapping_answer_choice", "overlapping_answer_choice", "structured_option", "structured_option",
        ]
        self.assertEqual(len(recorded), 8)
        with fitz.open(pdf_path) as pdf:
            for row, replay, reason in zip(recorded, excerpts, expected, strict=True):
                with self.subTest(batch=row["batch"], candidate=row["candidate"], page=row["selected_page"]):
                    self.assertEqual((row["batch"], row["candidate"]), (replay["batch"], replay["candidate"]))
                    page, number = row["selected_page"], row["selected_chunk"]
                    source_id = row["source_id"]["value"]
                    original = quiz_service._normalize(pdf[page - 1].get_text())
                    excerpt = replay["selected_excerpt"]
                    prefix, marker, _ = excerpt.partition(" [contact redacted]")
                    matching = {}
                    for chunk in chunks:
                        if (chunk["page"], chunk["chunk_number"]) != (page, number):
                            continue
                        for text, scope in quiz_service._scoped_sentences(chunk).items():
                            if text == excerpt or (marker and text.startswith(prefix)):
                                matching.setdefault(text, QuizEvidence(text, chunk, scope or ""))
                    [selected] = matching.values()
                    self.assertIn(selected.text, original)
                    self.assertEqual(selected.context, replay["preceding_scope"])
                    if selected.context:
                        self.assertIn(f"{selected.context} {selected.text}", original)
                    choices = row["raw_choices"]
                    item = model_candidate(
                        source_id=source_id, correct_answer=choices["correct_answer"]["value"],
                        distractors=[value["value"] for value in choices["distractors"]["items"]],
                    )
                    reasons = []
                    self.assertIsNone(build_quiz_question(
                        item, [selected.chunk], {source_id: selected}, require_model_shape=True,
                        on_reject=reasons.append,
                    ))
                    self.assertEqual(reasons, [reason])

    def test_figure_caption_distinguishes_the_answer_slot_from_other_mentions(self):
        caption = (
            "Figure 7: The Softmax scores in the self-attention from a 4-layer canonical "
            "Transformer trained on ETTh1 dataset."
        )
        texts = [
            caption,
            caption.removesuffix(".") + " and compared against Reformer on that benchmark.",
        ]
        for text in texts:
            with self.subTest(text=text):
                batch = [source(text, page=10)]
                key = model_candidate(correct_answer="Transformer", distractors=["Reformer", "LSTM", "LogTrans"])
                available = collect_quiz_evidence(batch)
                question = build_quiz_question(key, batch, available)
                self.assertIsNotNone(question)
                self.assertEqual(question.options[question.answer], "Transformer")
                self.assertIn(r"canonical \[…\] trained on ETTh1", question.question)

                for options, reason in (
                    (["4-layer", "canonical Transformer", "self-attention"], "overlapping_answer_choice"),
                    (["Reformer", "LSTM", "LogTrans"], "alternative_supported_completion"),
                ):
                    rejected = []
                    other = source(text.replace("canonical Transformer", "canonical Reformer"), page=10)
                    self.assertIsNone(build_quiz_question(
                        {**key, "distractors": options}, batch, available, paper_text=quiz_paper_text([*batch, other]),
                        on_reject=rejected.append,
                    ))
                    self.assertEqual(rejected, [reason])

    def test_numeric_units_normalize_only_when_the_blank_supplies_the_same_unit(self):
        text = "The LSTM performance gap grows when prediction length exceeds 48 points."
        batch = [source(text)]
        available = collect_quiz_evidence(batch)
        item = model_candidate(correct_answer="48", distractors=["64 points", "72", "96 points"])
        question = build_quiz_question(item, batch, available)
        self.assertIsNotNone(question)
        self.assertCountEqual(question.options, ["48", "64", "72", "96"])
        self.assertIn(r"exceeds \[…\] points", question.question)
        for distractors, reason in (
            (["48.0 points", "64 points", "72 points"], "duplicate_options"),
            (["64 days", "72 points", "96 points"], "inconsistent_option_type"),
            (["batch size", "72 points", "96 points"], "inconsistent_option_type"),
        ):
            with self.subTest(distractors=distractors):
                rejected = []
                self.assertIsNone(build_quiz_question({
                    **item, "distractors": distractors,
                }, batch, available, on_reject=rejected.append))
                self.assertEqual(rejected, [reason])
        alternative = source(text.replace("48 points", "64.0 points"), page=5)
        rejected = []
        self.assertIsNone(build_quiz_question(
            item, batch, available, paper_text=quiz_paper_text([*batch, alternative]), on_reject=rejected.append,
        ))
        self.assertEqual(rejected, ["alternative_supported_completion"])

    def test_informer_output_dimension_can_use_head_counts_as_incorrect_numeric_choices(self):
        scope = "For Informer, the layer of en- coder is chosen from {6, 4, 3, 2} and the layer of decoder is set as 2."
        text = (
            "The head number of multi-head attention is chosen from {8, 16}, and the dimension of "
            "multi-head attention’s output is set as 512."
        )
        batch = [source(f"{scope} {text}", page=13, chunk_number=1)]
        available = collect_quiz_evidence(batch)
        item = model_candidate(source_id=2, correct_answer="512", distractors=["8", "16", "256"])
        question = build_quiz_question(item, batch, available)
        self.assertIsNotNone(question)
        self.assertEqual(question.options[question.answer], "512")
        self.assertIn("For Informer", question.question)
        self.assertEqual(question.explanation, f"{scope} {text} (comp.pdf, page 13)")

    def test_uses_explicit_exclusion_but_rejects_supported_choices_in_an_answer_list(self):
        excluded = f"The method uses {CORRECT}, rather than mean pooling, to halve the sequence."
        batch = [source(excluded)]
        self.assertIsNotNone(build_quiz_question(model_candidate(), batch, collect_quiz_evidence(batch)))
        coordinated = f"The method uses {CORRECT}, gated pooling, and also mean pooling to halve the sequence."
        batch = [source(coordinated)]
        rejected = []
        self.assertIsNone(build_quiz_question(
            model_candidate(), batch, collect_quiz_evidence(batch), on_reject=rejected.append,
        ))
        self.assertEqual(rejected, ["alternative_supported_completion"])

        numeric_list = "For Informer, the number of attention heads is chosen from {8, 16, 32}."
        batch = [source(numeric_list)]
        rejected.clear()
        self.assertIsNone(build_quiz_question(
            model_candidate(correct_answer="8", distractors=["32", "12", "24"]), batch,
            collect_quiz_evidence(batch), on_reject=rejected.append,
        ))
        self.assertEqual(rejected, ["alternative_supported_completion"])

    def test_grounded_question_has_exactly_one_correct_option_after_shuffling(self):
        with patch("app.services.quiz_service.random.shuffle", side_effect=list.reverse):
            question = build_quiz_question(candidate(), [source()])

        self.assertIsNotNone(question)
        self.assertEqual(question.options, list(reversed(OPTIONS)))
        self.assertEqual(question.answer, 3)
        self.assertEqual(question.options[question.answer], question.correct_answer)
        self.assertEqual(question.options.count(question.correct_answer), 1)
        self.assertIn("uses", question.question)
        self.assertIn("…", question.question)
        self.assertNotIn(CORRECT, question.question)
        self.assertEqual(question.explanation, f"{EVIDENCE} (comp.pdf, page 4)")

    def test_invalid_options_and_unsupported_evidence_are_rejected(self):
        cases = [
            None,
            {"question": "What is pooling?", "options": OPTIONS, "answer": 0},
            candidate(options=[""] + OPTIONS[1:]),
            candidate(options=[False] + OPTIONS[1:]),
            candidate(options=OPTIONS[:3]),
            candidate(options=[CORRECT, CORRECT.upper(), *OPTIONS[2:]]),
            candidate(options=[CORRECT, "both A and B", *OPTIONS[2:]]),
            candidate(correct_answer=0),
            candidate(correct_answer="missing answer"),
            candidate(page=True),
            candidate(page=5),
            candidate(chunk_number=3),
            candidate(evidence="The authors always choose stride-2 max pooling for all models."),
            candidate(evidence="stride-2 max pooling"),
        ]
        for item in cases:
            with self.subTest(item=item):
                self.assertIsNone(build_quiz_question(item, [source()]))

    def test_requires_four_distinct_well_formed_options(self):
        cases = [
            (candidate(options=OPTIONS[:3]), "wrong_option_count"),
            (candidate(options=[*OPTIONS, "a convolution"]), "wrong_option_count"),
            (candidate(options=[CORRECT, f"“{CORRECT.upper()}.”", *OPTIONS[2:]]), "duplicate_options"),
            (candidate(options=[CORRECT, "...", *OPTIONS[2:]]), "invalid_option_text"),
            (candidate(options="missing choices"), "malformed_candidate"),
            (None, "malformed_candidate"),
        ]
        for item, expected in cases:
            with self.subTest(reason=expected, candidate=item):
                reasons = []
                self.assertIsNone(build_quiz_question(item, [source()], on_reject=reasons.append))
                self.assertEqual(reasons, [expected])

    def test_answer_uses_the_source_spelling_after_safe_normalization(self):
        cases = [
            (EVIDENCE, "Stride-2 Max Pooling", CORRECT.upper(), CORRECT),
            (EVIDENCE.replace("max pooling", "max\n  pooling"), "stride-2\tmax\r\npooling", CORRECT, CORRECT),
            ("The method uses a Café weighting scheme for the test.", "Cafe\u0301 weighting", "Café weighting", "Café weighting"),
            ("The method uses an efﬁcient distilling layer for prediction.", "efficient distilling", "efﬁcient distilling", "efficient distilling"),
            (EVIDENCE.replace("stride-2", "stride‑2"), "“stride-2 max pooling.”", CORRECT, "stride‑2 max pooling"),
            ("The experiment reports the model’s accuracy for each dataset.", "model's accuracy", "model’s accuracy", "model’s accuracy"),
        ]
        for evidence, option, marked, copied in cases:
            with self.subTest(evidence=evidence, option=option):
                batch = [source(evidence)]
                item = {"source_id": 1, "options": [option, *OPTIONS[1:]], "correct_answer": marked}
                question = build_quiz_question(item, batch, collect_quiz_evidence(batch))
                self.assertIsNotNone(question)
                self.assertEqual(question.correct_answer, copied)
                self.assertEqual(question.options[question.answer], copied)
                self.assertEqual(question.options.count(copied), 1)
                self.assertNotIn(copied, question.question)
                self.assertIn(copied, question.explanation)

    def test_absent_ambiguous_and_unsupported_answers_have_distinct_reasons(self):
        cases = [
            (EVIDENCE, "strided max pooling", "answer_not_found"),
            (f"The method compares {CORRECT} with {CORRECT.upper()} at another layer.", CORRECT,
             "answer_match_ambiguous"),
            ("The table records red red red for the same setup.", "red red", "answer_match_ambiguous"),
            ("The paper compares the Informer‡ variant in this ablation.", "Informer", "answer_not_found"),
            ("The implementation uses C++ for the main experiment.", "C", "answer_not_found"),
            ("The paper reports -3.5 as the temperature threshold.", "3.5", "answer_not_found"),
            ("The paper reports a naïve method in this ablation.", "naive", "answer_not_found"),
            ("The table records x\u0301 as the given quantity.", "x", "answer_not_found"),
        ]
        for evidence, answer, expected in cases:
            with self.subTest(evidence=evidence, answer=answer):
                batch = [source(evidence)]
                item = {"source_id": 1, "options": [answer, *OPTIONS[1:]], "correct_answer": answer}
                reasons = []
                self.assertIsNone(build_quiz_question(
                    item, batch, collect_quiz_evidence(batch), on_reject=reasons.append,
                ))
                self.assertEqual(reasons, [expected])

    def test_answer_must_match_one_complete_term_and_distractors_cannot_match(self):
        examples = [
            ("The method uses stride-2 max pooling and stride-2 max pooling again.", {}),
            ("The method uses stride-2 max pooling and mean pooling to reduce the sequence.", {}),
            ("The method compares blocks of 64 tokens in several settings.", {
                "correct_answer": "4", "options": ["4", "8", "16", "32"],
            }),
        ]
        for text, updates in examples:
            with self.subTest(text=text):
                item = candidate(evidence=text, **updates)
                self.assertIsNone(build_quiz_question(item, [source(text)]))

    def test_evidence_is_rendered_as_plain_source_text(self):
        text = "The paper tags <result> and uses stride-2 max pooling for this test."
        question = build_quiz_question(candidate(evidence=text), [source(text)])
        self.assertIsNotNone(question)
        self.assertIn(r"\<result>", question.question)
        self.assertIn(r"\[…\]", question.question)

    def test_whole_sentence_blank_is_rejected_but_a_short_fact_keeps_its_clue(self):
        text = "The total number of epochs is 8 with proper early stopping."
        batch = [source(text)]
        evidence = collect_quiz_evidence(batch)
        long_answer = text[:-1]
        reasons = []
        self.assertIsNone(build_quiz_question(
            {"source_id": 1, "options": [long_answer, *OPTIONS[1:]], "correct_answer": long_answer},
            batch, evidence, on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["insufficient_blank_context"])
        question = build_quiz_question(
            {"source_id": 1, "options": ["4", "8", "12", "16"], "correct_answer": "8"},
            batch, evidence,
        )
        self.assertIsNotNone(question)
        self.assertIn(r"number of epochs is \[…\] with proper early stopping", question.question)
        self.assertEqual(question.options[question.answer], "8")

    def test_rejects_placeholder_and_formatting_options(self):
        batch = [source()]
        reasons = []
        for option in ("correct_answer", "distractors", "Source ID", "[insert answer here]", "A. mean pooling", "`mean pooling`"):
            with self.subTest(option=option):
                reasons.clear()
                self.assertIsNone(build_quiz_question(
                    candidate(options=[CORRECT, option, *OPTIONS[2:]]), batch, on_reject=reasons.append,
                ))
                self.assertEqual(reasons, ["placeholder_option"])

    def test_complete_sentence_keeps_the_qualifier_and_confines_distractor_checks_to_it(self):
        text = "For LSTnet, the skip length on ETTh1 was set to 24 time steps."
        batch = [source(text)]
        available = collect_quiz_evidence(batch)
        item = {"source_id": 1, "options": ["24", "96", "36", "12"], "correct_answer": "24"}
        other_setting = source("For LSTnet, the skip length on ETTm was set to 96 time steps.", page=5)
        question = build_quiz_question(item, batch, available, paper_text=quiz_paper_text([*batch, other_setting]))
        self.assertIsNotNone(question)
        self.assertIn("For LSTnet, the skip length on ETTh1", question.question)
        self.assertEqual(question.explanation, f"{text} (comp.pdf, page 4)")

        same_setting = source("For LSTnet, the skip length on ETTh1 was set to 96 time steps.", page=5)
        reasons = []
        self.assertIsNone(build_quiz_question(
            item, batch, available, paper_text=quiz_paper_text([*batch, same_setting]), on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["alternative_supported_completion"])

        reasons.clear()
        self.assertIsNone(build_quiz_question(
            {**item, "options": ["LSTnet", "Informer", "Reformer", "LogTrans"], "correct_answer": "LSTnet"},
            batch, available, on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["blank_removes_scope"])

        text = "The decoder runs out of memory only when distilling is disabled."
        reasons.clear()
        self.assertIsNone(build_quiz_question(
            candidate(
                evidence=text, correct_answer="only when",
                options=["only when", "even when", "before", "regardless of whether"],
            ),
            [source(text)], on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["blank_removes_scope"])

    def test_sentence_boundaries_are_verified_for_both_candidate_formats(self):
        text = "Model accuracy was compared using the same training data."
        chunk = {**source(text), "text": text + " " + EVIDENCE}
        available = collect_quiz_evidence([chunk])
        self.assertEqual([entry.text for entry in available.values()], [EVIDENCE])
        item = {"options": ["accuracy", "latency", "throughput", "model size"], "correct_answer": "accuracy"}
        for legacy in (True, False):
            with self.subTest(legacy=legacy):
                model_item = {**item, "evidence": text, "page": 4, "chunk_number": 2} if legacy else {
                    **item, "source_id": 1,
                }
                mapping = None if legacy else {1: QuizEvidence(text, chunk)}
                reasons = []
                self.assertIsNone(build_quiz_question(model_item, [chunk], mapping, on_reject=reasons.append))
                self.assertEqual(reasons, ["incomplete_excerpt"])

    def test_replays_page_13_with_informer_scope_in_prompt_question_and_explanation(self):
        directory = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification"
        stem = directory / "quiz-quality-live-20261124-023454-474"
        paths = [Path(str(stem) + suffix) for suffix in (".json", ".validation.json", ".source-index.json")]
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not all(path.is_file() for path in [*paths, pdf_path]):
            self.skipTest("Latest live Quiz, validation, source index and original PDF are required")
        response, validation, snapshot = [json.loads(path.read_bytes()) for path in paths]
        self.assertEqual([(q["cited_page"], q["unique_chunk_numbers"]) for q in validation["questions"]],
                         [(1, [5]), (13, [1])])
        chunks = [p["payload"] for p in snapshot["result"]["points"]]
        page_1 = next(c for c in chunks if (c["page"], c["chunk_number"]) == (1, 5))
        page_13 = next(c for c in chunks if (c["page"], c["chunk_number"]) == (13, 1))
        previous = (
            "For Informer, the layer of en- coder is chosen from {6, 4, 3, 2} "
            "and the layer of decoder is set as 2."
        )
        for saved, chunk, context in zip(response["questions"], (page_1, page_13), ("", previous), strict=True):
            with self.subTest(page=chunk["page"]):
                evidence = saved["explanation"].rsplit(" (comp.pdf, page ", 1)[0]
                prefix = f"{context} " if context else ""
                with fitz.open(pdf_path) as pdf:
                    self.assertIn(prefix + evidence, " ".join(pdf[chunk["page"] - 1].get_text().split()))
                self.assertIn(prefix + evidence, " ".join(chunk["text"].split()))
                available = collect_quiz_evidence([chunk])
                source_id = next(n for n, entry in available.items() if entry.text == evidence)
                self.assertEqual(available[source_id].context, context)
                if context:
                    self.assertNotIn("For Informer", saved["question"])
                    self.assertNotIn("For Informer", saved["explanation"])
                    self.assertIn(f"PRECEDING CONTEXT (read only): {context}", quiz_evidence_context(available))
                item = {"source_id": source_id, "options": saved["options"], "correct_answer": saved["correct_answer"]}
                question = build_quiz_question(item, [chunk], available, paper_text=quiz_paper_text(chunks))
                self.assertIsNotNone(question)
                self.assertEqual(question.correct_answer, saved["correct_answer"])
                saved_head, saved_body = saved["question"].split("\n\n", 1)
                self.assertEqual(question.question, f"{saved_head}\n\n{prefix}{saved_body}")
                self.assertEqual(question.explanation, prefix + saved["explanation"])

    def test_verified_preceding_dataset_scope_is_in_both_outputs(self):
        previous = "For the Weather dataset, the forecast input window was chosen from 24 and 48 time steps."
        evidence = "The forecast horizon is 96 time steps for the final evaluation."
        chunk = source(f"{previous} {evidence}")
        sources = collect_quiz_evidence([chunk])
        source_id = next(n for n, entry in sources.items() if entry.text == evidence)
        item = {"source_id": source_id, "options": ["96", "120", "144", "192"], "correct_answer": "96"}
        question = build_quiz_question(item, [chunk], sources)
        self.assertIsNotNone(question)
        masked = evidence.replace("96", r"\[…\]")
        self.assertTrue(question.question.endswith(f"{previous} {masked}"))
        self.assertEqual(question.explanation, f"{previous} {evidence} (comp.pdf, page 4)")

        # Both model output forms must use verified scope, and a substituted context is rejected.
        legacy = {k: v for k, v in item.items() if k != "source_id"}
        legacy.update(evidence=evidence, page=4, chunk_number=2)
        self.assertEqual(build_quiz_question(legacy, [chunk]).explanation, question.explanation)
        reasons = []
        self.assertIsNone(build_quiz_question(
            item, [chunk], {source_id: QuizEvidence(evidence, chunk, previous.replace("Weather", "ETTh1"))},
            on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["unresolved_scope"])

    def test_independent_named_fact_ignores_even_a_related_earlier_setup(self):
        previous = "For Informer, the encoder dimension is set to 512 in this configuration."
        for evidence in (
            "The Reformer model sets its encoder dimension to 256 in the evaluation.",
            "The encoder dimension for the Reformer model is set to 256 in the evaluation.",
        ):
            with self.subTest(evidence=evidence):
                chunk = source(f"{previous} {evidence}")
                available = collect_quiz_evidence([chunk])
                source_id = next(n for n, entry in available.items() if entry.text == evidence)
                item = {"source_id": source_id, "options": ["256", "384", "512", "768"], "correct_answer": "256"}
                question = build_quiz_question(item, [chunk], available)
                self.assertIsNotNone(question)
                self.assertNotIn("Informer", question.question)
                self.assertEqual(question.explanation, f"{evidence} (comp.pdf, page 4)")

    def test_unrelated_preceding_sentence_is_not_appended_to_an_independent_fact(self):
        previous = "For the archival experiment, training logs were stored separately from the report."
        chunk = source(f"{previous} {EVIDENCE}")
        available = collect_quiz_evidence([chunk])
        source_id = next(n for n, entry in available.items() if entry.text == EVIDENCE)
        question = build_quiz_question(
            {"source_id": source_id, "options": OPTIONS, "correct_answer": CORRECT},
            [chunk], available,
        )
        self.assertIsNotNone(question)
        self.assertNotIn(previous, question.question)
        self.assertEqual(question.explanation, f"{EVIDENCE} (comp.pdf, page 4)")

    def test_rejects_configured_fact_when_scope_is_missing_unrelated_or_in_another_paragraph(self):
        seeded = "For Informer, the encoder dimension is chosen from 256 and 512."
        evidence = "The number of attention heads is chosen from 8 and 16 for the evaluation."
        for prefix in (
            "",
            "For this experiment, the encoder dimension is chosen from 256 and 512. ",
            "For the Weather dataset, the forecast horizon is set to 24 time steps. ",
            seeded + "\n\n",
        ):
            with self.subTest(prefix=prefix):
                chunk = source(prefix + evidence)
                self.assertNotIn(evidence, [item.text for item in collect_quiz_evidence([chunk]).values()])
                item = {"source_id": 1, "options": ["8", "12", "20", "24"], "correct_answer": "8"}
                reasons = []
                self.assertIsNone(build_quiz_question(
                    item, [chunk], {1: QuizEvidence(evidence, chunk)}, on_reject=reasons.append,
                ))
                self.assertEqual(reasons, ["unresolved_scope"])

    def test_replays_all_five_saved_live_questions_against_indexed_evidence(self):
        directory = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification"
        stem = directory / "quiz-structured-live-20261124-021254-314"
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        paths = [Path(str(stem) + ext) for ext in (".json", ".validation.json", ".source-index.json")]
        if not all(path.is_file() for path in [*paths, pdf_path]):
            self.skipTest("Saved live quiz, validation, comp.pdf index and original PDF are required")
        response, validation, archived = [json.loads(path.read_bytes()) for path in paths]
        self.assertEqual(len(response["questions"]), 5)
        chunks = [point["payload"] for point in archived["result"]["points"]]
        paper_text = quiz_paper_text(chunks)
        expected = [None, "insufficient_blank_context", "placeholder_option", "incomplete_excerpt", "incomplete_excerpt"]
        with fitz.open(pdf_path) as pdf:
            for row, details, rejection in zip(response["questions"], validation["questions"], expected, strict=True):
                with self.subTest(question=details["number"]):
                    page = details["cited_page"]
                    [number] = details["chunk_numbers_offering_exact_candidate_sentence"]
                    chunk = next(c for c in chunks if (c["page"], c["chunk_number"]) == (page, number))
                    text = row["explanation"].rsplit(" (comp.pdf, page ", 1)[0]
                    page_text = " ".join(pdf[page - 1].get_text().split()).replace("ﬁ", "fi")
                    self.assertIn(text, page_text)
                    self.assertIn(text, " ".join(chunk["text"].split()).replace("ﬁ", "fi"))
                    item = {"source_id": 1, "options": row["options"], "correct_answer": row["correct_answer"]}
                    recorded = {1: QuizEvidence(text, chunk)}
                    reasons = []
                    question = build_quiz_question(
                        item, [chunk], recorded, paper_text=paper_text, on_reject=reasons.append,
                    )
                    if rejection:
                        self.assertIsNone(question)
                        self.assertEqual(reasons, [rejection])
                    else:
                        self.assertIsNotNone(question)
                        self.assertEqual(question.correct_answer, row["correct_answer"])
                        self.assertEqual(question.explanation, row["explanation"])
                    if rejection == "incomplete_excerpt":
                        self.assertNotIn(text, [entry.text for entry in collect_quiz_evidence([chunk]).values()])
                        prefix = {4: "a long tail distri- ", 5: "For LSTnet, the hidden dimen- "}[details["number"]]
                        self.assertIn(prefix + text, page_text)

                    if details["number"] == 2:
                        # The original true statements must still be rejected when the blank is repaired.
                        answer = "proper early stopping"
                        narrower = {**item, "correct_answer": answer, "options": [answer, *row["options"][2:], "validation loss"]}
                        reasons.clear()
                        self.assertIsNone(build_quiz_question(
                            narrower, [chunk], recorded, paper_text=paper_text, on_reject=reasons.append,
                        ))
                        self.assertEqual(reasons, ["distractor_is_statement"])
                    if details["number"] == 3:
                        # Remove only the field name to exercise the second defect independently.
                        clean_options = ["single granularity", *item["options"][1:]]
                        reasons.clear()
                        self.assertIsNone(build_quiz_question(
                            {**item, "options": clean_options}, [chunk], recorded, on_reject=reasons.append,
                        ))
                        self.assertEqual(reasons, ["insufficient_blank_context"])

    def test_existing_indexed_paper_supports_explanation_and_page(self):
        filename = "study-guide-live-20261123-225756-698.source-index.json"
        snapshot = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification" / filename
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not snapshot.is_file() or not pdf_path.is_file():
            self.skipTest("Saved comp.pdf index and original PDF are required")
        indexed = json.loads(snapshot.read_bytes())
        chunk = next(c for c in indexed if (c["page"], c["chunk_number"]) == (1, 0))
        evidence = (
            "Long sequence time-series forecasting (LSTF) demands a high prediction capacity "
            "of the model, which is the ability to capture precise long-range dependency coupling "
            "between output and input efﬁciently."
        )
        item = candidate(
            evidence=evidence, page=1, chunk_number=0,
            correct_answer="high prediction capacity",
            options=["high prediction capacity", "a short forecast horizon", "class balancing", "an image encoder"],
        )
        with fitz.open(pdf_path) as pdf:
            self.assertIn(evidence, " ".join(pdf[0].get_text().split()))

        question = build_quiz_question(item, [chunk])
        self.assertIsNotNone(question)
        self.assertEqual(question.explanation, evidence.replace("ﬁ", "fi") + " (comp.pdf, page 1)")
        self.assertEqual(question.options[question.answer], "high prediction capacity")


    def test_pdf_ligature_can_be_copied_as_plain_letters_from_a_clean_span(self):
        text = "The efﬁcient distilling layer uses stride-2 max pooling to halve the sequence length."
        q = build_quiz_question(candidate(evidence=text.replace("ﬁ", "fi")), [source(text)])
        self.assertIsNotNone(q)
        self.assertTrue(q.explanation.startswith("The efficient distilling layer"))

    def test_real_pdf_chunk_with_damaged_equation_can_supply_undamaged_prose(self):
        saved = Path.home() / "AppData/Local/Temp/papermind-direct-api-verification/quiz-live-20261124-003651-114.source-index.json"
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not saved.is_file() or not pdf_path.is_file():
            self.skipTest("Saved live comp.pdf index and original PDF are required")
        points = json.loads(saved.read_bytes())["result"]["points"]
        chunk = next(row["payload"] for row in points if
                     (row["payload"]["page"], row["payload"]["chunk_number"]) == (11, 4))
        evidence = (
            "As for the joint probability dis- tribution function P (S1, S2, t; S10, S20, t0), "
            "the value of S1 and S2 at time t > t0 are provided by their initial value S10 and S20 "
            "at initial time t0."
        )
        self.assertIn("\x00", chunk["text"])
        with fitz.open(pdf_path) as pdf:
            self.assertIn(evidence, " ".join(pdf[10].get_text().split()))
        sources = collect_quiz_evidence([chunk])
        number = next(k for k, entry in sources.items() if entry.text == evidence)
        model_item = {
            "source_id": number, "correct_answer": "initial value",
            "options": ["final value", "initial value", "expected value", "boundary value"],
        }
        q = build_quiz_question(model_item, [chunk], sources)
        self.assertIsNotNone(q)
        self.assertEqual(q.explanation, f"{evidence} (comp.pdf, page 11)")
        self.assertNotIn("\x00", q.explanation)
        earlier = {k: v for k, v in model_item.items() if k != "source_id"}
        self.assertIsNotNone(build_quiz_question(
            {**earlier, "page": 11, "chunk_number": 4, "evidence": evidence}, [chunk],
        ))

        clipped_context = next(row["payload"] for row in points if
                               (row["payload"]["page"], row["payload"]["chunk_number"]) == (4, 2))
        dependent = (
            "It trims the input’s time dimension sharply, seeing the n-heads weights matrix "
            "(overlapping red squares) of Attention blocks in Fig.(3)."
        )
        self.assertIn(dependent, " ".join(clipped_context["text"].split()))
        self.assertNotIn(dependent, [entry.text for entry in collect_quiz_evidence([clipped_context]).values()])

    def test_source_id_must_exist_in_this_batch_and_answer_must_come_from_it(self):
        batch = [source()]
        available = collect_quiz_evidence(batch)
        item = {"source_id": 2, "options": OPTIONS, "correct_answer": CORRECT}
        reasons = []
        self.assertIsNone(build_quiz_question(item, batch, available, on_reject=reasons.append))
        self.assertEqual(reasons, ["unknown_source_id"])
        reasons.clear()
        self.assertIsNone(build_quiz_question(
            {**item, "source_id": 1, "correct_answer": "mean pooling"}, batch, available,
            on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["answer_not_found"])
        reasons.clear()
        self.assertIsNone(build_quiz_question(
            {**item, "source_id": True}, batch, available, on_reject=reasons.append,
        ))
        self.assertEqual(reasons, ["invalid_source_id"])


class QuizRouteTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def ollama_response(raw):
        return httpx.Response(
            200, request=httpx.Request("POST", "http://localhost:11434/api/generate"),
            json={"model": "llama3.2:latest", "response": raw, "done": True},
        )

    async def test_enough_source_facts_finish_through_route_without_calling_ollama(self):
        chunks = [
            source("The input length exceeds 48 points in the recorded long-range test."),
            source("The total number of epochs is 8 with proper early stopping.", page=5),
            source("The training batch size is 32 for the evaluation dataset.", page=6),
        ]
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock) as generate,
            self.assertLogs("app.quiz", level="INFO") as trace,
        ):
            response = await chat.generate_quiz(request())
        generate.assert_not_called()
        self.assertEqual([q.correct_answer for q in response.questions], ["48", "8", "32"])
        self.assertIn("strategy=source_fact questions=3 ollama_batches=0", "\n".join(trace.output))

    async def test_one_source_fact_survives_failure_of_model_fallback(self):
        with (
            patch.object(chat.QdrantService, "get_full_paper",
                         return_value=[source("The training batch size is 32 for the evaluation dataset.")]),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                         side_effect=RuntimeError("offline runner failure")) as generate,
            self.assertLogs("app.quiz", level="INFO"),
        ):
            response = await chat.generate_quiz(request())
        self.assertEqual([q.correct_answer for q in response.questions], ["32"])
        generate.assert_awaited_once()
        self.assertEqual(generate.await_args.kwargs["num_gpu"], 0)

    async def test_every_batch_sends_cpu_only_to_ollama_with_partial_and_total_failures(self):
        scope = "For Informer, the encoder dimension is chosen from 256 and 512."
        fact = "The number of attention heads is chosen from 8 and 16 for the evaluation."
        chunks = [source(page=1), source(f"{scope} {fact}", page=2), source(page=3), source()]
        valid = {
            2: model_candidate(source_id=2, correct_answer="8", distractors=["12", "20", "24"]),
            4: model_candidate(),
        }

        for successes in (valid, {}):
            payloads = []

            def ollama(ollama_request):
                self.assertEqual((ollama_request.method, ollama_request.url.path), ("POST", "/api/generate"))
                payloads.append(json.loads(ollama_request.content))
                candidate = successes.get(len(payloads))
                if candidate is None:
                    return httpx.Response(500, json={"error": "model runner failed"})
                return httpx.Response(200, json={"response": json.dumps({"questions": [candidate]})})

            async with httpx.AsyncClient(transport=httpx.MockTransport(ollama)) as client:
                with (
                    self.subTest(successful_batches=list(successes)),
                    patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
                    patch.object(chat, "batch_chunks", return_value=[[chunk] for chunk in chunks]),
                    patch.object(chat.OllamaService, "_client", client),
                    self.assertLogs("app.quiz", level="INFO"),
                ):
                    if successes:
                        response = await chat.generate_quiz(request())
                        self.assertEqual([q.correct_answer for q in response.questions], ["8", CORRECT])
                        scoped = response.questions[0]
                        self.assertIn(scope, scoped.question)
                        self.assertEqual(scoped.explanation, f"{scope} {fact} (comp.pdf, page 2)")
                    else:
                        with self.assertRaises(HTTPException) as error:
                            await chat.generate_quiz(request())
                        self.assertEqual(error.exception.status_code, 502)

                    self.assertEqual(len(payloads), 4)
                    self.assertEqual([body["options"].get("num_gpu") for body in payloads], [0] * 4)
                    for batch, body in enumerate(payloads, start=1):
                        self.assertIn(f"Batch {batch}.", body["prompt"])

    async def test_plain_and_fenced_ollama_envelopes_accept_grounded_source_ids(self):
        payload = {"questions": [model_candidate(source_id="1")]}
        raw = json.dumps(payload)
        fence = chr(96) * 3
        for wire in (raw, fence + "json\n" + raw + "\n" + fence):
            with (
                self.subTest(wire=wire),
                patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
                patch.object(chat.OllamaService._client, "post", new_callable=AsyncMock,
                             return_value=self.ollama_response(wire)) as post,
            ):
                result = await chat.generate_quiz(request())
            self.assertEqual(len(result.questions), 1)
            self.assertEqual(result.questions[0].explanation, f"{EVIDENCE} (comp.pdf, page 4)")
            json_body = post.await_args.kwargs["json"]
            self.assertIn("SOURCE 1 [PAGE: 4; CHUNK: 2]", json_body["prompt"])
            self.assertIn("one correct answer and three distractors", json_body["prompt"])
            fields = json_body["format"]["properties"]["questions"]["items"]
            self.assertEqual(fields["required"], ["source_id", "correct_answer", "distractors"])
            self.assertEqual(fields["properties"]["distractors"], {
                "type": "array", "items": {"type": "string"},
                "minItems": 3, "maxItems": 3, "uniqueItems": True,
            })
            post.assert_awaited_once()

    async def test_live_failure_shapes_preserve_valid_candidates_or_return_502(self):
        repeated = f"The paper compares {CORRECT} and {CORRECT.upper()} in two layers."
        chunks = [source(), source(repeated, chunk_number=3)]
        valid = model_candidate()
        invalid = [
            {**valid, "distractors": OPTIONS[1:3]},
            {**valid, "correct_answer": "minimum pooling"},
            {**valid, "source_id": 2},
        ]
        for items in (invalid, [*invalid, valid]):
            with (
                self.subTest(includes_valid=len(items) > len(invalid)),
                patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
                patch.object(chat.OllamaService._client, "post", new_callable=AsyncMock,
                             return_value=self.ollama_response(json.dumps({"questions": items}))) as post,
                self.assertLogs("app.quiz", level="INFO") as captured,
            ):
                if len(items) > len(invalid):
                    result = await chat.generate_quiz(request())
                    self.assertEqual(len(result.questions), 1)
                    self.assertEqual(result.questions[0].correct_answer, CORRECT)
                else:
                    with self.assertRaises(HTTPException) as error:
                        await chat.generate_quiz(request())
                    self.assertEqual(error.exception.status_code, 502)
            post.assert_awaited_once()
            log = "\n".join(captured.output)
            for reason in ("wrong_option_count", "answer_not_found", "answer_match_ambiguous"):
                self.assertIn(f"reason={reason}", log)
            self.assertNotIn(EVIDENCE, log)
            self.assertNotIn(CORRECT, log)

    async def test_quality_rejections_keep_valid_questions_and_all_invalid_still_returns_502(self):
        valid = model_candidate()
        whole = model_candidate(correct_answer=EVIDENCE[:-1])
        leaked = model_candidate(distractors=["correct_answer", *OPTIONS[2:]])
        for items in ([whole, leaked], [whole, leaked, valid]):
            with (
                self.subTest(item_count=len(items)),
                patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
                patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                             return_value={"questions": items}),
                self.assertLogs("app.quiz", level="INFO") as captured,
            ):
                if len(items) == 3:
                    result = await chat.generate_quiz(request())
                    self.assertEqual([q.correct_answer for q in result.questions], [CORRECT])
                else:
                    with self.assertRaises(HTTPException) as error:
                        await chat.generate_quiz(request())
                    self.assertEqual(error.exception.status_code, 502)
            log = "\n".join(captured.output)
            self.assertIn("reason=insufficient_blank_context", log)
            self.assertIn("reason=placeholder_option", log)

    async def test_logs_distinguish_invalid_json_shape_candidates_and_empty_batches_without_text(self):
        batches = [[source(page=p)] for p in (1, 2, 3, 4, 5)]
        raw = [
            "sensitive-model-text-not-json",
            json.dumps({"quiz": []}),
            json.dumps({"questions": [
                model_candidate(source_id=99),
                model_candidate(private_key_name="secret candidate"),
            ]}),
            json.dumps({"questions": []}),
            json.dumps({"questions": [model_candidate()]}),
        ]
        stdout = io.StringIO()
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=[s for batch in batches for s in batch]),
            patch.object(chat, "batch_chunks", return_value=batches),
            patch.object(chat.OllamaService._client, "post", new_callable=AsyncMock,
                         side_effect=[self.ollama_response(item) for item in raw]) as post,
            self.assertLogs("app.quiz", level="INFO") as captured,
            contextlib.redirect_stdout(stdout),
        ):
            result = await chat.generate_quiz(request())

        self.assertEqual(post.await_count, 5)
        self.assertEqual(len(result.questions), 1)
        self.assertTrue(result.questions[0].explanation.endswith("(comp.pdf, page 5)"))
        log = "\n".join(captured.output) + stdout.getvalue()
        for expected in ("status=malformed_output reason=invalid_json", "reason=missing_questions_array",
                         "reason=unknown_source_id", "status=invalid_candidates", "status=empty", "status=accepted"):
            self.assertIn(expected, log)
        for withheld in ("sensitive-model-text-not-json", "secret candidate", "private_key_name", EVIDENCE):
            self.assertNotIn(withheld, log)

    async def test_rejection_artifact_keeps_bounded_input_and_indexed_coordinates(self):
        credential = "Authorization: Bearer secret-candidate-token"
        invalid = model_candidate(correct_answer=" unverified answer ", distractors=[credential, "x " * 150, 12])
        with TemporaryDirectory() as temp:
            with (
                patch("app.services.quiz_diagnostics.gettempdir", return_value=temp),
                patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
                patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                             return_value={"questions": [invalid] * 26}),
                self.assertLogs("app.quiz", level="INFO") as captured,
                self.assertRaises(HTTPException) as error,
            ):
                await chat.generate_quiz(request())
            [artifact] = (Path(temp) / "papermind-direct-api-verification").glob("quiz-candidate-rejections-*.json")
            raw = artifact.read_text(encoding="utf-8")
        self.assertEqual(error.exception.status_code, 502)
        self.assertNotIn(credential, "\n".join(captured.output))
        self.assertNotIn(credential, raw)
        self.assertNotIn(EVIDENCE, raw)
        records = json.loads(raw)["rejections"]
        self.assertEqual(len(records), 24)
        first = records[0]
        self.assertEqual((first["batch"], first["candidate"], first["reason"]), (1, 1, "answer_not_found"))
        self.assertEqual(first["source_id"]["value"], 1)
        self.assertEqual((first["selected_page"], first["selected_chunk"]), (4, 2))
        self.assertEqual(first["raw_choices"]["correct_answer"]["value"], " unverified answer ")
        first, long_text, number = first["raw_choices"]["distractors"]["items"]
        self.assertEqual(first["value"], "[redacted]")
        self.assertTrue(long_text["truncated"])
        self.assertEqual(len(long_text["value"]), 160)
        self.assertEqual(number, {"type": "int", "value": 12})

    async def test_empty_index_and_explicit_empty_model_result(self):
        for chunks, expected_calls in (([], 0), ([source()], 1)):
            with (
                self.subTest(chunks=len(chunks)),
                patch.object(chat.QdrantService, "get_full_paper", return_value=chunks) as retrieve,
                patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                             return_value={"questions": []}) as generate,
            ):
                result = await chat.generate_quiz(request())
            retrieve.assert_called_once_with("comp.pdf")
            self.assertEqual(generate.await_count, expected_calls)
            self.assertEqual(result.questions, [])

    async def test_partial_failures_keep_valid_questions_without_repair(self):
        chunks = [source(page=2), source(page=3), source()]
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
            patch.object(chat, "batch_chunks", return_value=[[c] for c in chunks]),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                         side_effect=[
                             ValueError("Invalid JSON"), {"questions": "malformed"},
                             {"questions": [None, model_candidate(source_id=99), model_candidate(), model_candidate()]},
                         ]) as generate,
        ):
            result = await chat.generate_quiz(request())

        self.assertEqual(generate.await_count, 3)
        self.assertEqual(len(result.questions), 1)
        self.assertTrue(result.questions[0].explanation.endswith("(comp.pdf, page 4)"))
        prompt = generate.await_args.args[0]
        self.assertIn("PAGE: 4", prompt)
        self.assertIn("CHUNK: 2", prompt)
        self.assertIn('"source_id"', prompt)

    async def test_total_failure_or_invalid_nonempty_payload_returns_502(self):
        invalid_results = [
            RuntimeError("Ollama unavailable"), None, [],
            {"questions": None}, {"questions": [model_candidate(source_id=8)]},
        ]
        for payload in invalid_results:
            with (
                self.subTest(payload=payload),
                patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
                patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                             side_effect=[payload]) as generate,
                self.assertRaises(HTTPException) as error,
            ):
                await chat.generate_quiz(request())
            self.assertEqual(error.exception.status_code, 502)
            generate.assert_awaited_once()

    async def test_missing_filename_is_rejected_before_retrieval(self):
        with patch.object(chat.QdrantService, "get_full_paper") as retrieve:
            for filename in (None, "", " "):
                with self.subTest(filename=filename), self.assertRaises(HTTPException) as error:
                    await chat.generate_quiz(request(filename))
                self.assertEqual(error.exception.status_code, 422)
        retrieve.assert_not_called()

    async def test_question_cap_stops_subsequent_batches(self):
        items = []
        chunks = []
        for i in range(7):
            evidence = f"The method at stage {i} uses stride-2 max pooling to halve the sequence length."
            chunks.append(source(evidence, chunk_number=i))
            items.append(model_candidate(source_id=i + 1))
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
            patch.object(chat, "batch_chunks", return_value=[chunks, chunks]),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                         return_value={"questions": items}) as generate,
        ):
            result = await chat.generate_quiz(request())
        self.assertEqual(len(result.questions), chat.MAX_QUIZ_QUESTIONS)
        generate.assert_awaited_once()


class QuizContractTests(unittest.TestCase):
    def test_in_process_post_preserves_public_response_contract(self):
        app = FastAPI()
        app.include_router(chat.router, prefix="/api/v1")
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=[source()]),
            patch.object(chat.OllamaService, "generate_json", new_callable=AsyncMock,
                         return_value={"questions": [model_candidate()]}),
            TestClient(app) as client,
        ):
            response = client.post("/api/v1/quiz", json={"question": "Quiz", "filename": "comp.pdf"})

        self.assertEqual(response.status_code, 200)
        wire = response.json()
        self.assertEqual(set(wire), {"questions"})
        self.assertEqual(
            set(wire["questions"][0]), {"question", "options", "answer", "correct_answer", "explanation"},
        )
        self.assertEqual(wire["questions"][0]["explanation"], f"{EVIDENCE} (comp.pdf, page 4)")
