from fastapi import APIRouter, HTTPException
import time
import httpx

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Source,
)

from app.services.qdrant_service import QdrantService
from app.services.document_summary_service import (
    DocumentSummaryService,
)

router = APIRouter()

# Bounded batch budget so no single intermediate extraction prompt
# overflows the 8192-token Ollama context window. 15000 chars is ~3750
# input tokens; with ~1000 output tokens it stays inside num_ctx. Larger
# batches reduce the number of sequential CPU extraction calls.
MAX_CONTEXT_CHARS = 15000


def batch_chunks(
    chunks: list[dict],
    max_chars: int = MAX_CONTEXT_CHARS,
):
    batches = []
    current = []
    current_len = 0

    for chunk in chunks:
        text = chunk.get("text", "") or ""
        length = len(text)

        if current and (current_len + length) > max_chars:
            batches.append(current)
            current = []
            current_len = 0

        current.append(chunk)
        current_len += length

    if current:
        batches.append(current)

    return batches


def build_batch_context(chunks: list[dict]) -> str:
    parts = []
    for item in chunks:
        parts.append(
            f"""SOURCE FILE: {item['filename']}
PAGE: {item['page']}
SECTION: {item.get('section', 'Document')}

{item['text']}

END OF CHUNK FROM: {item['filename']} (page {item['page']})
"""
        )

    return "\n\n---\n\n".join(parts)


@router.post(
    "/summary",
    response_model=ChatResponse,
)
async def summarize(
    request: ChatRequest,
):

    total = time.perf_counter()

    if not request.filename:
        raise ValueError("No filename provided.")

    # Whole-paper, reference-filtered, page-ordered chunks.
    chunks = QdrantService.get_full_paper(
        request.filename
    )

    if not chunks:
        return ChatResponse(
            answer="No extractable paper content is available to summarize.",
            sources=[],
        )

    batches = batch_chunks(chunks)

    all_notes = []
    failed_batches = []

    for index, batch in enumerate(batches):
        context = build_batch_context(batch)

        try:
            notes = await DocumentSummaryService.extract_batch_notes(
                context,
                index,
            )
        except Exception as e:
            # Isolate a single failing batch instead of failing the whole
            # summary. The final pass is told which batches are missing so
            # it never pretends that content was analyzed.
            print(
                f"WARNING: summary batch {index + 1} failed: "
                f"{type(e).__name__}: {e}"
            )
            failed_batches.append(index + 1)
            continue

        all_notes.append(notes)

    if not all_notes:
        raise HTTPException(502, "The local model could not read the paper for this summary. Please try again.")

    combined = "\n\n---\n\n".join(all_notes)
    try:
        answer = await DocumentSummaryService.summarize_from_notes(combined, failed_batches=failed_batches)
    except httpx.HTTPError as error:
        raise HTTPException(502, "The local model could not finish the summary. Please try again.") from error

    print(
        f"SUMMARY: {time.perf_counter() - total:.3f}s "
        f"({len(batches)} batches, failed={failed_batches})"
    )

    sources = [
        Source(
            filename=item["filename"],
            page=item.get("page"),
            chunk_number=item["chunk_number"],
            preview=item.get("preview"),
            score=round(
                item.get("score", 1.0),
                4,
            ),
        )
        for item in chunks
    ]

    return ChatResponse(
        answer=answer,
        sources=sources,
    )
