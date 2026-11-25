import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import fitz

from app.api.v1 import chat, notebook
from app.llm.ollama_service import OllamaService
from app.schemas.chat import ChatRequest
from app.services.notebook_service import (
    NotebookService,
    render_guide,
    source_notes,
    validate_notes,
)
from app.services.qdrant_service import QdrantService


FIXTURE_NAME = "study-guide-live-20261123-225756-698.source-index.json"


def chunk(page, number, text):
    return {
        "filename": "comp.pdf", "page": page, "section": "Document",
        "chunk_number": number, "preview": text[:200], "text": text,
    }


def note(section, page, number, excerpt):
    return {"section": section, "page": page, "chunk_number": number, "excerpt": excerpt}


class NotebookEvidenceTests(unittest.TestCase):
    def test_every_accepted_note_matches_its_indexed_chunk(self):
        text = (
            "Informer completed the experiment. Informer‡ removes distilling "
            "and reaches OOM with\nlonger inputs (> 720)."
        )
        source = chunk(8, 2, text)
        notes = validate_notes({"notes": [
            note("Limitations", 8, 2, "reaches OOM with longer inputs (> 720)."),
        ]}, [source])

        self.assertEqual(len(notes), 1)
        self.assertIs(notes[0].chunk, source)
        self.assertIn(notes[0].excerpt, " ".join(text.split()))
        self.assertIn("Informer‡ removes distilling and reaches OOM", notes[0].excerpt)
        guide, cited = render_guide(notes, [])
        self.assertIn("longer inputs (> 720). (page 8)", guide)
        self.assertEqual(cited, [source])

    def test_unsupported_evidence_is_rejected_and_logged(self):
        source = chunk(1, 0, "Long sequence time-series forecasting (LSTF) requires a long input.")
        wrong_definition = "Long Short-Term Forecasting (LSTF)"
        with self.assertLogs("app.services.notebook_service", level="WARNING") as logs:
            notes = validate_notes({"notes": [
                note("Important Definitions", 1, 0, wrong_definition),
                note("Important Definitions", 2, 0, source["text"]),
                note("Important Definitions", 1, 4, source["text"]),
                note("Important Definitions", True, 0, source["text"]),
                note("Important Definitions", 1, 0, "LSTF"),
                note("Important Equations", 1, 0, source["text"]),
                "unstructured text",
            ]}, [source])
        self.assertEqual(notes, [])
        self.assertIn("Rejected 7", logs.output[0])

    def test_invalid_batch_shape_raises(self):
        for payload in (None, [], {"notes": {"dataset": ["page 5 - Weather"]}}):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "notes array"):
                    validate_notes(payload, [])

    def test_verbatim_evidence_renders_as_text_in_markdown(self):
        excerpt = "The [dataset] is named <Weather> in the paper."
        source = chunk(5, 0, excerpt)
        notes = validate_notes({"notes": [note("Dataset", 5, 0, excerpt)]}, [source])
        guide, _ = render_guide(notes, [])
        self.assertIn(r"The \[dataset\] is named \<Weather> in the paper.", guide)

    def test_formula_fragment_is_not_rendered_as_prose(self):
        equation = chunk(3, 0, "The equation has damaged text: f(x) = √\x00x."
                         "\n(1)")
        with self.assertLogs("app.services.notebook_service", level="WARNING"):
            notes = validate_notes({"notes": [
                note("Methodology", 3, 0, "has damaged text"),
            ]}, [equation])
        self.assertEqual(notes, [])
        guide, cited = render_guide(source_notes([equation]), [])
        self.assertIn("Equation (1)", guide)
        self.assertIn("(page 3)", guide)
        self.assertNotIn("f(x) =", guide)
        self.assertNotIn("\x00", guide)
        self.assertEqual(cited, [equation])


class NotebookIndexedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        override = os.environ.get("PAPERMIND_STUDY_GUIDE_FIXTURE")
        candidates = [Path(override)] if override else [
            Path(os.environ["TEMP"]) / "papermind-direct-api-verification" / FIXTURE_NAME
            if "TEMP" in os.environ else Path(FIXTURE_NAME),
            Path.home() / "AppData/Local/Temp/papermind-direct-api-verification" / FIXTURE_NAME,
        ]
        cls.fixture_path = next((path for path in candidates if path.is_file()), None)
        if cls.fixture_path is None:
            raise unittest.SkipTest("Saved comp.pdf Qdrant snapshot is unavailable")
        cls.indexed = json.loads(cls.fixture_path.read_bytes())
        cls.points = [SimpleNamespace(payload=c) for c in reversed(cls.indexed + cls.indexed)]
        with patch.object(QdrantService.client, "scroll", return_value=(cls.points, None)):
            cls.guide_chunks = NotebookService.get_chunks("comp.pdf")
        cls.guide_notes = source_notes(cls.guide_chunks)
        cls.guide, cls.cited_chunks = render_guide(cls.guide_notes, [])

    def test_exact_filename_lookup_order_and_deduplication(self):
        with patch.object(QdrantService.client, "scroll", return_value=(self.points, None)) as scroll:
            chunks = NotebookService.get_chunks("comp.pdf")
        request = scroll.call_args.kwargs
        self.assertEqual(request["scroll_filter"].must[0].key, "filename")
        self.assertEqual(request["scroll_filter"].must[0].match.value, "comp.pdf")
        keys = [(c["page"], c["chunk_number"]) for c in chunks]
        self.assertEqual(keys, sorted(set(keys)))

    def test_weather_description_survives_inline_citation_filtering(self):
        weather = next(c for c in self.guide_chunks if c["page"] == 5 and c["chunk_number"] == 5)
        self.assertIn("Li et al.", weather["text"])
        self.assertIn("This dataset contains local climatological data", weather["text"])
        self.assertIn("Weather 4: This dataset contains local climatological data", self.guide)

    def test_core_source_facts_survive_without_model_notes(self):
        self.assertIn("long sequence time-series forecasting (lstf) (page 1)", self.guide.casefold())
        self.assertRegex(self.guide, r"Self-attention Distilling[^\n]*\(page 4\)")
        self.assertRegex(self.guide, r"Informer‡ removes the distilling operation and "
                                     r"reaches OOM with longer inputs \(> 720\)\. \(page 8\)")
        self.assertNotIn("Not mentioned in the paper", self.guide)

    def test_equations_one_through_six_have_verified_pages_and_prose(self):
        expected = {
            1: (3, "kernel smoother"),
            2: (3, "arithmetic mean"),
            3: (3, "dominant queries"),
            4: (3, "max-mean measurement"),
            5: (4, "distilling"),
            6: (4, "placeholder for the target sequence"),
        }
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not pdf_path.is_file():
            self.skipTest("Original comp.pdf is unavailable")
        with fitz.open(pdf_path) as pdf:
            for number, (page, explanation) in expected.items():
                with self.subTest(equation=number):
                    verified = next(n for n in self.guide_notes if n.equation_number == number)
                    self.assertEqual(verified.chunk["page"], page)
                    self.assertIn(explanation, verified.excerpt)
                    self.assertIn(verified.excerpt, " ".join(verified.chunk["text"].split()))
                    self.assertRegex(pdf[page - 1].get_text(), rf"(?m)\({number}\)[ \t]*$")
                    self.assertRegex(self.guide, rf"\*\*Equation \({number}\)\*\*[^\n]*\(page {page}\)")
        self.assertNotIn("\x00", self.guide)
        self.assertNotIn("A(Q, K, V) =", self.guide)

    def test_distilling_explains_stride_two_length_reduction_and_retained_features(self):
        methodology = self.guide.split("# Methodology\n\n", 1)[1].split("\n\n# Dataset", 1)[0]
        self.assertRegex(methodology, r"Stride-2 max pooling halves the sequence length[^\n]*"
                                      r"reducing memory use\. \(page 4\)")
        self.assertRegex(methodology, r"distilling operation[^\n]*dominating features[^\n]*\(page 4\)")
        self.assert_page_four_evidence(1, r"distilling operation.*dominating features")
        self.assert_page_four_evidence(
            3, r"max-pooling layer with stride 2 and down- sample .*? into its half slice "
               r"after stacking a layer, which reduces the whole memory usage",
        )

    def test_equation_five_describes_the_verified_layer_operation(self):
        line = next(line for line in self.guide.splitlines() if line.startswith("- **Equation (5)**"))
        self.assertRegex(line, r"one-dimensional convolution.*ELU.*stride-2 max pooling")
        self.assertRegex(line, r"halves the sequence length.*\(page 4\)")
        self.assert_page_four_evidence(2, r"MaxPool.*?ELU\( Conv1d\(")
        self.assert_page_four_evidence(2, r"max-pooling layer with stride 2.*?into its half slice")
        self.assertNotIn("Conv1d(", line)

    def test_equation_six_explains_combining_start_token_and_target_placeholder(self):
        line = next(line for line in self.guide.splitlines() if line.startswith("- **Equation (6)**"))
        self.assertIn("concatenates the start token with the placeholder for the target sequence", line)
        self.assertIn("set to zero", line)
        self.assertTrue(line.endswith("(page 4)"))
        self.assert_page_four_evidence(4, r"Concat\([^,()]*\btoken\s*,[^()]*\b0\s*\)")
        self.assert_page_four_evidence(
            4, r"is the start token,.*?is a placeholder for the target sequence \(set scalar as 0\)",
        )
        self.assertNotIn("Concat(", line)

    def test_equation_operations_require_the_corresponding_local_evidence(self):
        sources = {
            c["chunk_number"]: c for c in self.guide_chunks if c["page"] == 4
        }
        guide, _ = render_guide(source_notes([
            {**sources[2], "text": sources[2]["text"].replace("stride 2", "stride 1")},
            {**sources[4], "text": sources[4]["text"].replace("Concat(", "Combine(")},
        ]), [])
        self.assertNotIn("stride-2 max pooling", guide)
        self.assertNotIn("concatenates the start token", guide)

    def assert_page_four_evidence(self, number, pattern):
        source = next(
            c for c in self.cited_chunks if (c["page"], c["chunk_number"]) == (4, number)
        )
        self.assertRegex(" ".join(source["text"].split()), pattern)
        pdf_path = Path(__file__).parent / "uploads/comp.pdf"
        if not pdf_path.is_file():
            self.skipTest("Original comp.pdf is unavailable")
        with fitz.open(pdf_path) as pdf:
            self.assertRegex(" ".join(pdf[3].get_text().split()), pattern)

    def test_legacy_full_paper_retrieval_matches_saved_response(self):
        response_path = self.fixture_path.with_name(
            self.fixture_path.name.replace(".source-index.json", ".json")
        )
        if not response_path.is_file():
            self.skipTest("Saved Study Guide response is unavailable")
        with patch.object(QdrantService.client, "scroll", return_value=(self.points, None)):
            legacy = QdrantService.get_full_paper("comp.pdf")
        saved = json.loads(response_path.read_bytes())["sources"]
        def metadata(chunks):
            return [(c["filename"], c["page"], c["chunk_number"], c["preview"]) for c in chunks]
        self.assertEqual(metadata(legacy), metadata(saved))


class NotebookRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_route_assembles_only_verified_evidence_and_cited_sources(self):
        source = chunk(1, 0, "This paper evaluates the proposed forecasting technique on "
                       "several datasets. The proposed technique improves the forecast accuracy "
                       "on the main dataset in this experiment.")
        unused = chunk(2, 0, "This long enough discussion describes unrelated material "
                       "with sufficient words for the Study Guide filtering logic to retain it.")
        data = {"notes": [
            note("Results", 1, 0, "improves the forecast accuracy"),
            note("Results", 2, 0, "A made-up metric proves the model works."),
        ]}
        with (
            patch.object(QdrantService, "get_document_chunks", return_value=[source, unused]),
            patch.object(OllamaService, "generate_json", new_callable=AsyncMock, return_value=data) as extract,
            patch.object(OllamaService, "generate", new_callable=AsyncMock) as final_model,
            self.assertLogs("app.services.notebook_service", level="WARNING"),
        ):
            result = await notebook.notebook(ChatRequest(question="Study guide", filename="comp.pdf"))

        self.assertIn("improves the forecast accuracy", result.answer)
        self.assertNotIn("made-up", result.answer)
        self.assertEqual([(s.page, s.chunk_number) for s in result.sources], [(1, 0)])
        self.assertEqual(set(result.model_dump()), {"answer", "sources", "suggested_questions"})
        extract.assert_awaited_once()
        self.assertIn("PAGE: 1\nCHUNK NUMBER: 0", extract.await_args.args[0])
        final_model.assert_not_awaited()

    async def test_failed_model_batch_keeps_verified_source_evidence(self):
        source = chunk(5, 0, "Weather: This dataset contains local climatological data "
                       "and is described with its target variable, recorded observations, climate features, "
                       "collection dates, and the geographic region.")
        with (
            patch.object(QdrantService, "get_document_chunks", return_value=[source]),
            patch.object(OllamaService, "generate_json", new_callable=AsyncMock,
                         side_effect=RuntimeError("mock runner error")),
        ):
            result = await notebook.notebook(ChatRequest(question="Study guide", filename="comp.pdf"))
        self.assertIn("could not be analyzed (batches 1)", result.answer)
        self.assertIn("Weather: This dataset contains local climatological data", result.answer)
        self.assertEqual([s.page for s in result.sources], [5])

    async def test_existing_qa_route_still_uses_search_and_source_page(self):
        hit = {**chunk(3, 0, "The paper describes an attention mechanism."), "score": 0.91}
        request = ChatRequest(question="What does the paper describe?", filename="comp.pdf")
        with (
            patch.object(chat.SearchService, "search", return_value=[hit]) as search,
            patch.object(OllamaService, "generate", new_callable=AsyncMock, return_value="Answer"),
            patch.object(chat, "generate_suggested_questions", new_callable=AsyncMock, return_value=[]),
        ):
            result = await chat.chat(request)
        search.assert_called_once_with(query=request.question, filename="comp.pdf", limit=chat.CHAT_LIMIT)
        self.assertEqual(result.answer, "Answer")
        self.assertEqual([(source.filename, source.page) for source in result.sources], [("comp.pdf", 3)])

    async def test_stream_returns_the_prompt_excerpt_for_citation_resolution(self):
        definition = "Long sequence time-series forecasting (LSTF)."
        text = "Abstract " * 30 + definition
        hit = {**chunk(1, 0, text), "preview": text[:200], "score": 0.91}

        async def tokens(_prompt):
            yield "Answer"

        request = ChatRequest(question="What does LSTF stand for?", filename="comp.pdf")
        with (
            patch.object(QdrantService, "get_document_chunks", return_value=[]),
            patch.object(chat.SearchService, "search", return_value=[hit]),
            patch.object(OllamaService, "generate_stream", side_effect=tokens),
        ):
            streamed = await chat.chat_stream(request)
            frames = [json.loads(frame.removeprefix("data: ")) async for frame in streamed.body_iterator]
        self.assertEqual(frames[0], {"token": "Answer"})
        self.assertTrue(frames[-1]["done"])
        source = frames[-1]["sources"][0]
        self.assertEqual((source["filename"], source["page"], source["chunk_number"]), ("comp.pdf", 1, 0))
        self.assertIn(definition, source["preview"])
        self.assertNotIn(definition, chat.build_sources([hit])[0].preview)

    def test_acronym_query_prefers_the_explicit_definition_and_refuses_conflicting_expansions(self):
        definition = chunk(1, 0, "Long sequence time-series forecasting (LSTF) is a research problem.")
        benchmark = chunk(6, 3, "Under the LSTF settings, we prolong the prediction window.")
        prompt = "In the Informer paper, what does LSTF stand for? Cite the page."
        with patch.object(QdrantService, "get_document_chunks", return_value=[benchmark, definition]):
            self.assertEqual(chat.SearchService.acronym_definition(prompt, "comp.pdf"), [definition])
        conflicting = chunk(9, 1, "Local spatial temporal filtering (LSTF) is an alternative term.")
        with patch.object(QdrantService, "get_document_chunks", return_value=[definition, conflicting]):
            self.assertEqual(chat.SearchService.acronym_definition(prompt, "comp.pdf"), [])


if __name__ == "__main__":
    unittest.main()
