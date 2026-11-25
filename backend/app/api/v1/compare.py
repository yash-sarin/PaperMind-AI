from fastapi import APIRouter, HTTPException
import time
import json
import httpx

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Source,
)

from app.services.search_service import SearchService
from app.services.qdrant_service import QdrantService

from app.llm.prompt_builder import PromptBuilder
from app.llm.ollama_service import OllamaService

router = APIRouter()

PER_PAPER_LIMIT = 8


def build_attributed_context(
    chunks: list[dict],
) -> str:
    """Format chunks so every block retains its document identity."""
    parts = []
    for item in chunks:
        parts.append(
            f"""SOURCE FILE: {item['filename']}
PAGE: {item['page']}
SECTION: {item.get('section', 'Document')}
CHUNK: {item['chunk_number']}

{item['text']}

END OF CHUNK FROM: {item['filename']} (page {item['page']})
"""
        )

    return "\n\n---\n\n".join(parts)


@router.post(
    "/compare",
    response_model=ChatResponse,
)
async def compare(
    request: ChatRequest,
):

    total = time.perf_counter()

    # Determine which papers to compare. Prefer explicit filenames; fall
    # back to the active document, then to all indexed papers.
    filenames = []

    if request.filenames:
        filenames = [name for name in request.filenames if name]
    elif request.filename:
        filenames = [request.filename]

    if len(filenames) < 2:
        available = QdrantService.list_filenames()
        filenames = available

    if len(filenames) < 2:
        raise ValueError(
            "Comparing papers requires at least two indexed papers."
        )

    # Retrieve each paper independently so document identity is never lost.
    all_chunks = []
    document_analyses = []

    for filename in filenames:
        results = SearchService.search(
            query=request.question,
            filename=filename,
            limit=PER_PAPER_LIMIT,
        )

        all_chunks.extend(results)

        if not results:
            document_analyses.append({
                "filename": filename,
                "findings": [],
            })
            continue

        attributed = build_attributed_context(results)

        prompt = PromptBuilder.build_document_analysis(
            filename=filename,
            context=attributed,
            question=(
                "Extract findings from this document that are relevant "
                "to comparing it with other research papers on this topic: "
                f"{request.question}"
            ),
        )

        try:
            analysis = await OllamaService.generate_json(
                prompt,
                num_predict=1100,
                num_gpu=0,
            )
        except Exception as e:
            # Isolate a failing analysis; do not lose the whole comparison.
            print(
                f"WARNING: compare analysis failed for {filename}: "
                f"{type(e).__name__}: {e}"
            )
            document_analyses.append({
                "filename": filename,
                "findings": [],
            })
            continue

        document_analyses.append(analysis)

    context = json.dumps(
        {"documents": document_analyses},
        ensure_ascii=False,
        indent=2,
    )

    prompt = PromptBuilder.build_compare(
        context,
        filenames,
    )

    try:
        answer = await OllamaService.generate(prompt, num_predict=1500, num_gpu=0)
    except httpx.HTTPError as error:
        raise HTTPException(502, "The local model could not finish the comparison. Please try again.") from error

    print(
        f"COMPARE: {time.perf_counter() - total:.3f}s "
        f"papers={filenames} analyses={len(document_analyses)}"
    )

    sources = [
        Source(
            filename=item["filename"],
            page=item.get("page"),
            chunk_number=item["chunk_number"],
            preview=item.get("preview"),
            score=round(item["score"], 4),
        )
        for item in all_chunks
    ]

    return ChatResponse(
        answer=answer,
        sources=sources,
    )
