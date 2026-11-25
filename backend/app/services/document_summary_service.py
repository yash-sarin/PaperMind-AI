import json

from app.llm.ollama_service import OllamaService
from app.llm.prompt_builder import PromptBuilder


class DocumentSummaryService:

    @staticmethod
    async def summarize_text(
        text: str,
    ) -> str:

        prompt = PromptBuilder.build_summary(

            [

                {

                    "page": 1,

                    "text": text,

                }

            ]

        )

        return await OllamaService.generate(
            prompt
        )

    @staticmethod
    async def extract_batch_notes(
        context: str,
        batch_index: int,
    ) -> str:
        """Extract structured, page-anchored notes from one bounded batch."""
        prompt = PromptBuilder.build_summary_notes(
            context,
            batch_index,
        )

        data = await OllamaService.generate_json(
            prompt,
            num_predict=1000,
            num_gpu=0,
        )

        if isinstance(data, dict):
            return json.dumps(
                data,
                ensure_ascii=False,
            )

        return str(data)

    @staticmethod
    async def summarize_from_notes(
        all_notes: str,
        failed_batches: list | None = None,
    ) -> str:
        """Compose the final whole-paper summary from intermediate notes."""
        prompt = PromptBuilder.build_summary_final(
            all_notes,
            failed_batches=failed_batches,
        )

        return await OllamaService.generate(
            prompt,
            num_predict=1200,
            num_gpu=0,
        )
