from fastapi import APIRouter
import time

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Source,
)

from app.services.notebook_service import NotebookService, render_guide, source_notes


router = APIRouter()

# Bounded batch budget so no single extraction prompt overflows the
# 8192-token Ollama context window. 15000 chars is ~3750 input tokens;
# with ~1000 output tokens it stays inside num_ctx. Larger batches reduce
# the number of sequential CPU extraction calls.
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
CHUNK NUMBER: {item['chunk_number']}
SECTION: {item.get('section', 'Document')}

{item['text']}

END OF CHUNK FROM: {item['filename']} (page {item['page']})
"""
        )

    return "\n\n---\n\n".join(parts)


@router.post(
    "/notebook",
    response_model=ChatResponse,
)
async def notebook(
    request: ChatRequest,
):

    total = time.perf_counter()

    if not request.filename:
        raise ValueError("No filename provided.")

    service = NotebookService()
    chunks = service.get_chunks(request.filename)

    if not chunks:
        return ChatResponse(
            answer="No extractable paper content is available to summarize.",
            sources=[],
        )

    batches = batch_chunks(chunks)
    notes = source_notes(chunks)
    failed_batches = []
    for index, batch in enumerate(batches):
        try:
            batch_notes = await service.extract_batch_notes(
                build_batch_context(batch), batch, index,
            )
        except Exception as e:
            print(
                f"WARNING: notebook batch {index + 1} failed: "
                f"{type(e).__name__}: {e}"
            )
            failed_batches.append(index + 1)
            continue

        notes.extend(batch_notes)

    answer, cited_chunks = render_guide(notes, failed_batches)

    print(
        f"NOTEBOOK: {time.perf_counter() - total:.3f}s "
        f"({len(batches)} batches, failed={failed_batches})"
    )

    sources = [

        Source(

            filename=item["filename"],

            page=item["page"],

            chunk_number=item["chunk_number"],

            preview=item["preview"],

            score=1.0,

        )

        for item in cited_chunks

    ]

    return ChatResponse(

        answer=answer,

        sources=sources,

    )