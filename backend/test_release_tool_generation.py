import contextlib
import io
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from app.api.v1 import chat, compare, multi_chat, summary
from app.llm.ollama_service import OllamaService
from app.schemas.chat import ChatRequest
from app.services.qdrant_service import QdrantService
from app.services.search_service import SearchService


class ReleaseToolGenerationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.request = ChatRequest(question="What do the methods do?", filename="first.pdf",
                                   filenames=["first.pdf", "second.pdf"])

    @staticmethod
    def indexed(filename, **_):
        return [{"filename": filename, "page": 1, "chunk_number": 0, "section": "Methods",
                 "text": "The paper evaluates a forecasting method.", "preview": "Forecasting method.",
                 "score": 0.9}]

    async def test_every_audited_tool_serializes_cpu_only_model_requests(self):
        bodies = []

        def runner(request):
            self.assertEqual(request.url.path, "/api/generate")
            body = json.loads(request.content)
            bodies.append(body)
            result = {"findings": [], "notes": ["Verified methods."]} if "format" in body else None
            return httpx.Response(200, json={"response": json.dumps(result) if result else "Verified response."})

        async with httpx.AsyncClient(transport=httpx.MockTransport(runner)) as client:
            with (
                patch.object(OllamaService, "_client", client),
                patch.object(QdrantService, "get_full_paper", side_effect=self.indexed),
                patch.object(SearchService, "search", side_effect=self.indexed),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                for handler, expected_count, filenames in (
                    (summary.summarize, 2, {"first.pdf"}),
                    (compare.compare, 3, {"first.pdf", "second.pdf"}),
                    (multi_chat.multi_chat, 3, {"first.pdf", "second.pdf"}),
                    (chat.review_paper, 2, {"first.pdf"}),
                ):
                    with self.subTest(handler=handler.__name__):
                        bodies.clear()
                        response = await handler(self.request)
                        self.assertEqual(len(bodies), expected_count)
                        self.assertTrue(all(body["options"]["num_gpu"] == 0 for body in bodies))
                        sources = response["sources"] if isinstance(response, dict) else response.sources
                        self.assertEqual({source.filename for source in sources}, filenames)

    async def test_failed_model_returns_actionable_502_for_each_tool(self):
        def runner(_):
            return httpx.Response(500, json={"error": "runner exited"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(runner)) as client:
            with (
                patch.object(OllamaService, "_client", client),
                patch.object(QdrantService, "get_full_paper", side_effect=self.indexed),
                patch.object(SearchService, "search", side_effect=self.indexed),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                for handler in (summary.summarize, compare.compare, multi_chat.multi_chat, chat.review_paper):
                    with self.subTest(handler=handler.__name__), self.assertRaises(HTTPException) as caught:
                        await handler(self.request)
                    self.assertEqual(caught.exception.status_code, 502)
                    self.assertIn("Please try again", caught.exception.detail)

    async def test_multi_chat_preserves_pdf_text_under_windows_stdout_encoding(self):
        evidence = "The forecasting residual is −0.1 in this experiment."

        def indexed(filename, **kwargs):
            chunks = self.indexed(filename, **kwargs)
            chunks[0].update(text=evidence, preview=evidence)
            return chunks

        with io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as console:
            with (
                contextlib.redirect_stdout(console),
                patch.object(SearchService, "search", side_effect=indexed),
                patch.object(OllamaService, "generate_json", AsyncMock(return_value={"findings": []})) as analyze,
                patch.object(OllamaService, "generate", AsyncMock(return_value="Verified response.")),
            ):
                response = await multi_chat.multi_chat(self.request)

        self.assertEqual(analyze.await_count, 2)
        self.assertTrue(all(evidence in call.args[0] for call in analyze.await_args_list))
        self.assertEqual([source.preview for source in response.sources], [evidence, evidence])
