import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import chat
from app.llm.ollama_service import OllamaService
from app.schemas.chat import ChatRequest
from app.schemas.flashcards import Flashcard


class FlashcardGenerationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.batches = [
            [
                {
                    "filename": "comp.pdf",
                    "page": page,
                    "section": "Document",
                    "chunk_number": 0,
                    "preview": "Prose source",
                    "text": f"Source prose for page {page}.",
                }
            ]
            for page in (1, 2, 3)
        ]
        self.request = ChatRequest(
            question="Generate flashcards.",
            filename="comp.pdf",
        )

    async def test_generate_json_only_sets_gpu_when_requested(self):
        response = Mock(status_code=200)
        response.json.return_value = {"response": '{"flashcards": []}'}

        with patch.object(
            OllamaService._client,
            "post",
            new_callable=AsyncMock,
            return_value=response,
        ) as post:
            await OllamaService.generate_json("prompt", num_gpu=0)
            await OllamaService.generate_json("prompt")

        requests = [call.kwargs["json"] for call in post.await_args_list]
        self.assertEqual(requests[0]["options"]["num_gpu"], 0)
        self.assertNotIn("num_gpu", requests[1]["options"])

    async def test_flashcards_and_streaming_keep_cpu_only_request_options(self):
        payloads = []

        def ollama(request):
            self.assertEqual((request.method, request.url.path), ("POST", "/api/generate"))
            body = json.loads(request.content)
            payloads.append(body)
            if body["stream"]:
                return httpx.Response(200, text='{"response":"token","done":true}\n')
            return httpx.Response(200, json={"response": '{"flashcards":[]}'})

        async with httpx.AsyncClient(transport=httpx.MockTransport(ollama)) as client:
            with (
                patch.object(OllamaService, "_client", client),
                patch.object(chat.QdrantService, "get_full_paper", return_value=self.batches[0]),
            ):
                flashcards = await chat.generate_flashcards(self.request)
                tokens = [token async for token in OllamaService.generate_stream("Study prompt")]

        self.assertEqual(flashcards.flashcards, [])
        self.assertEqual(tokens, ["token"])
        self.assertEqual([body["stream"] for body in payloads], [False, True])
        self.assertEqual([body["options"]["num_gpu"] for body in payloads], [0, 0])

    async def test_all_generation_batch_failures_return_502(self):
        with (
            patch.object(
                chat.QdrantService,
                "get_full_paper",
                return_value=self.batches[0],
            ),
            patch.object(chat, "batch_chunks", return_value=self.batches[:2]),
            patch.object(
                chat.OllamaService,
                "generate_json",
                new_callable=AsyncMock,
                side_effect=[RuntimeError("runner crashed")] * 2,
            ) as generate_json,
        ):
            with self.assertRaises(HTTPException) as raised:
                await chat.generate_flashcards(self.request)

        self.assertEqual(raised.exception.status_code, 502)
        self.assertIn("every batch", raised.exception.detail)
        self.assertEqual(generate_json.await_count, 2)
        self.assertTrue(
            all(call.kwargs["num_gpu"] == 0 for call in generate_json.await_args_list)
        )

    async def test_partial_batch_failures_preserve_valid_cards(self):
        evidence = "The paper proposes a sparse self-attention mechanism for long-horizon forecasts."
        self.batches[1][0]["text"] = evidence
        generated = {
            "flashcards": [
                {
                    "question": "What does the paper propose for long-horizon forecasts?",
                    "answer": "a sparse self-attention mechanism",
                    "page": 2,
                    "chunk_number": 0,
                    "supporting_excerpt": evidence,
                }
            ]
        }
        with (
            patch.object(
                chat.QdrantService,
                "get_full_paper",
                return_value=self.batches[0],
            ),
            patch.object(chat, "batch_chunks", return_value=self.batches),
            patch.object(
                chat.OllamaService,
                "generate_json",
                new_callable=AsyncMock,
                side_effect=[
                    RuntimeError("first runner crashed"),
                    generated,
                    RuntimeError("third runner crashed"),
                ],
            ) as generate_json,
        ):
            response = await chat.generate_flashcards(self.request)

        self.assertEqual(generate_json.await_count, 3)
        self.assertEqual(len(response.flashcards), 1)
        self.assertEqual(
            response.flashcards[0].question,
            "What does the paper propose for long-horizon forecasts?",
        )
        self.assertEqual([source.page for source in response.flashcards[0].sources], [2])
        self.assertTrue(
            all(call.kwargs["num_gpu"] == 0 for call in generate_json.await_args_list)
        )

    async def test_verified_indexed_facts_replace_uncited_live_cards(self):
        texts = [
            "The overall performance gap is substantial when the prediction length is greater than 48 points.",
            "The total number of epochs is 8 with proper early stopping.",
            "All the datasets are performed standardization such that the mean of variable is 0 and the standard deviation is 1.",
            "For Informer, the layer of encoder is chosen from {6, 4, 3, 2} and the layer of decoder is set as 2. "
            "The head number of multi-head attention is chosen from {8, 16}, and the dimension of multi-head attention’s output is set as 512.",
        ]
        chunks = [dict(self.batches[0][0], page=page, text=source) for page, source in enumerate(texts, 1)]
        uncited = [
            dict(question="What is the proposed ProbSparse self-attention mechanism?", answer="Only the top-u queries."),
            dict(question="What are the evaluation metrics used for multivariate long sequence time-series forecasting?", answer="MSE and MAE"),
            dict(question="What is the definition of M(qi, K)?", answer="M(qi, K) = ln PLK j=1 eqik⊤j / √d − LK PLK j=1 (qik⊤j / √d)"),
            dict(question="What is the skip-length for Recurrent-skip layer in ETTh1, ETTh2, Weather and ECL dataset?", answer="24"),
            dict(question="What is the primary challenge for Long Sequence Time-Series Forecasting (LSTF)?", answer="To enhance the prediction capacity."),
            dict(question="What is the learning rate of the optimizer?", answer="1e−4"),
            dict(question="What is the dimension of multi-head attention's output?", answer="512", page=4, chunk_number=0,
                 supporting_excerpt="the dimension of multi-head attention's output is set as 512."),
        ]
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
            patch.object(OllamaService, "generate_json", new_callable=AsyncMock,
                         return_value={"flashcards": uncited}) as generate,
        ):
            result = await chat.generate_flashcards(self.request)
        self.assertEqual(generate.await_count, 1)
        cited = [card for card in result.flashcards if card.sources]
        self.assertEqual([(card.sources[0].page, card.answer) for card in cited], [(1, "48"), (2, "8"), (3, "1"), (4, "512")])
        self.assertEqual(result.flashcards, cited)
        self.assertIn("For Informer", cited[-1].question)
        self.assertIn("For Informer", cited[-1].sources[0].excerpt)

    async def test_unverified_candidate_does_not_hide_a_grounded_duplicate(self):
        passage = "The paper describes a polynomial kernel for categorical data."
        chunks = [dict(self.batches[0][0], text=passage)]
        unsupported = {"question": "What kernel does the paper describe for categorical data?", "answer": "a Gaussian kernel"}
        supported = dict(unsupported, answer="a polynomial kernel", page=1, chunk_number=0, supporting_excerpt=passage)
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=chunks),
            patch.object(OllamaService, "generate_json", new_callable=AsyncMock) as generate,
        ):
            generate.return_value = {"flashcards": [unsupported]}
            self.assertEqual((await chat.generate_flashcards(self.request)).flashcards, [])
            generate.return_value = {"flashcards": [unsupported, supported]}
            result = await chat.generate_flashcards(self.request)
        self.assertEqual([card.answer for card in result.flashcards], ["a polynomial kernel"])
        self.assertEqual(result.flashcards[0].sources[0].excerpt, passage)

    def test_flashcard_provenance_survives_selection_and_api_serialization(self):
        first = "The optimizer learning rate is fixed at 0.01."
        second = "The training procedure sets the batch size to 32 samples."
        independent = "The optimizer learning rate is set to 0.01 for all trials."
        rows = [dict(self.batches[0][0], text=first), dict(self.batches[1][0], text=second),
                dict(self.batches[2][0], text=independent),
                dict(self.batches[0][0], chunk_number=1, text=first)]
        items = [
            dict(question="What is the optimizer learning rate?", answer="0.01", page=1, chunk_number=0,
                 supporting_excerpt=first, additional_sources=[
                    dict(page=1, chunk_number=1, supporting_excerpt=first),
                    dict(page=3, chunk_number=0, supporting_excerpt=independent),
                    dict(page=2, chunk_number=0, supporting_excerpt=second),
                 ]),
            dict(question="What training batch size is used?", answer="32", page=2, chunk_number=0,
                 supporting_excerpt=second),
            dict(question="Which stopping policy was used?", answer="Early stopping"),
        ]
        app = FastAPI()
        app.include_router(chat.router, prefix="/api/v1")
        with (
            patch.object(chat.QdrantService, "get_full_paper", return_value=rows),
            patch.object(OllamaService, "generate_json", new_callable=AsyncMock,
                         return_value={"flashcards": items}) as generate,
            TestClient(app) as client,
        ):
            response = client.post("/api/v1/flashcards", json={"question": "Make flashcards", "filename": "comp.pdf"})
            schema = client.get("/openapi.json").json()["components"]["schemas"]
        self.assertEqual(response.status_code, 200)
        self.assertIn("supporting_excerpt", generate.await_args.args[0])
        first_card, second_card = response.json()["flashcards"]
        self.assertEqual(first_card["sources"], [
            {"filename": "comp.pdf", "page": 1, "chunk_number": 0, "excerpt": first},
            {"filename": "comp.pdf", "page": 3, "chunk_number": 0, "excerpt": independent},
        ])
        self.assertEqual(second_card["sources"][0]["page"], 2)
        legacy = {"question": "Which stopping policy was used?", "answer": "Early stopping"}
        self.assertEqual(Flashcard.model_validate(legacy).model_dump(exclude_none=True), legacy)
        self.assertEqual(schema["Flashcard"]["required"], ["question", "answer"])
        self.assertEqual(set(schema["FlashcardSource"]["required"]), {"filename", "page", "chunk_number", "excerpt"})


if __name__ == "__main__":
    unittest.main()
