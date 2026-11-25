from collections.abc import Callable
import json
from typing import AsyncGenerator

import httpx

from app.core.config import settings


class OllamaService:

    MODEL = "llama3.2:latest"

    # Local CPU inference is slow (especially for long JSON extractions).
    # A 30-minute per-request read budget is deliberate: the real fix for
    # latency is reducing the number of sequential calls in the routes, not
    # an unlimited timeout here.
    _client = httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=10.0,
            read=1800.0,
            write=30.0,
            pool=30.0,
        ),
        limits=httpx.Limits(
            max_keepalive_connections=20,
            max_connections=50,
        ),
    )

    @classmethod
    async def generate(
        cls,
        prompt: str,
        num_predict: int = 800,
        *,
        num_gpu: int | None = None,
    ) -> str:

        options = {
            "temperature": 0.1,
            "top_p": 0.9,
            "repeat_penalty": 1.1,
            "num_predict": num_predict,
            "num_ctx": 8192,
            "num_thread": 8,
        }
        if num_gpu is not None:
            options["num_gpu"] = num_gpu

        response = await cls._client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": cls.MODEL,
                "prompt": prompt,
                "stream": False,
                "keep_alive": "1h",
                "options": options,
            },
        )

        response.raise_for_status()

        return response.json()["response"].strip()

    @classmethod
    async def generate_json(
        cls,
        prompt: str,
        num_predict: int = 1300,
        num_gpu: int | None = None,
        *,
        format_schema: dict | None = None,
        parse_response: Callable[[str], dict] | None = None,
    ) -> dict:

        options = {
            "temperature": 0.1,
            "top_p": 0.9,
            "repeat_penalty": 1.1,
            "num_predict": num_predict,
            "num_ctx": 8192,
            "num_thread": 8,
        }
        if num_gpu is not None:
            options["num_gpu"] = num_gpu

        response = await cls._client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": cls.MODEL,
                "prompt": prompt,
                "stream": False,
                "format": format_schema if format_schema is not None else "json",
                "keep_alive": "1h",
                "options": options,
            },
        )

        if response.status_code != 200 and parse_response is None:
            print("Status Code:", response.status_code)
            print("Response Body:", response.text)

        response.raise_for_status()

        raw = response.json()["response"].strip()
        if parse_response is not None:
            return parse_response(raw)

        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            print("========== INVALID JSON ==========")
            print(f"JSON error: {e}")
            print("Raw response:")
            print(raw)
            print("==================================")

            raise ValueError(
                "Ollama returned invalid JSON."
            ) from e

    @classmethod
    async def generate_stream(
        cls,
        prompt: str,
    ) -> AsyncGenerator[str, None]:
        async with cls._client.stream(
            "POST",
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": cls.MODEL,
                "prompt": prompt,
                "stream": True,
                "keep_alive": "1h",
                "options": {
                    "temperature": 0.1,
                    "top_p": 0.9,
                    "repeat_penalty": 1.1,
                    "num_predict": 220,
                    "num_ctx": 8192,
                    "num_thread": 8,
                    "num_gpu": 0,
                },
            },
        ) as response:
            if response.status_code != 200:
                print("=" * 80)
                print("OLLAMA ERROR")
                print("Status:", response.status_code)
                print(await response.aread())
                print("=" * 80)

            response.raise_for_status()

            async for line in response.aiter_lines():
                if not line:
                    continue

                data = json.loads(line)

                token = data.get("response")

                if token:
                    yield token

                if data.get("done"):
                    break

    @classmethod
    async def close(cls):
        await cls._client.aclose()
