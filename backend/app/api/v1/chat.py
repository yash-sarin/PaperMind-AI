import asyncio
import logging
import httpx
from app.schemas.flashcards import (
    Flashcard,
    FlashcardsResponse,
)

from app.schemas.quiz import (
    QuizQuestion,
    QuizResponse,
)

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse

import json
import time

from app.schemas.chat import ChatRequest
from app.schemas.chat import ChatResponse
from app.schemas.chat import Source

from app.services.search_service import SearchService
from app.services.quiz_definition_service import build_source_definition_questions
from app.services.quiz_diagnostics import MAX_QUIZ_REJECTIONS, quiz_rejection, save_quiz_rejections
from app.services.quiz_fact_service import build_source_fact_questions
from app.services.quiz_service import (
    QUIZ_OUTPUT_SCHEMA,
    QuizModelOutputError,
    build_quiz_question,
    collect_quiz_evidence,
    parse_quiz_output,
    quiz_candidate_shape,
    quiz_evidence_context,
    quiz_paper_text,
)
from app.services.qdrant_service import QdrantService
from app.services.flashcard_fact_service import build_indexed_fact_flashcards
from app.services.flashcard_validation_service import (
    is_usable_flashcard_candidate,
    verified_flashcard_sources,
)

from app.llm.prompt_builder import PromptBuilder
from app.llm.ollama_service import OllamaService

router = APIRouter()

CHAT_LIMIT = 4
MAX_SOURCES = 5
MAX_HISTORY = 8

# Budget for grounding whole-paper modes. Bounded well below the
# 8192-token Ollama context window. Chars are ~0.25 token each for
# English, so a 15000-char batch is ~3750 input tokens; plus ~800 output
# tokens stays safely inside num_ctx. Larger batches dramatically cut the
# number of sequential CPU extraction calls.
MAX_CONTEXT_CHARS = 15000

# Hard caps so infinite pools of generated cards/questions are never
# accumulated across many batches.
MAX_FLASHCARDS = 10
MIN_CITED_FLASHCARDS = 3
MAX_QUIZ_QUESTIONS = 6
MIN_SOURCE_QUIZ_QUESTIONS = 3
QUIZ_FALLBACK_SECONDS = 150
QUIZ_BATCH_SECONDS = 90


def batch_chunks(
    chunks: list[dict],
    max_chars: int = MAX_CONTEXT_CHARS,
) -> list[list[dict]]:
    """Group chunks into bounded batches that are safe for one prompt.

    Preserves chunk ordering (already page/chunk sorted upstream) while
    keeping each group comfortably inside the LLM context window.
    """
    batches = []
    current: list[dict] = []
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


def build_grounded_context(
    chunks: list[dict],
) -> str:
    """Format chunks with full attribution so the LLM can trace claims."""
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


def build_sources_from_chunks(
    chunks: list[dict],
    limit: int = MAX_SOURCES,
) -> list[Source]:
    """Build Source objects from grounded, full-paper chunk data."""
    unique = {}

    for item in chunks:
        key = (
            item["filename"],
            item["page"],
        )

        if key not in unique:
            unique[key] = item

    return [
        Source(
            filename=item["filename"],
            page=item["page"],
            chunk_number=item["chunk_number"],
            preview=item.get("preview"),
            score=1.0,
        )
        for item in list(unique.values())[:limit]
    ]


def select_top_flashcards(
    candidates: list[dict],
    max_cards: int = MAX_FLASHCARDS,
) -> list[dict]:
    """Select a bounded, page-diverse set of flashcards.

    Candidates are dicts with question/answer/page. Each batch covers a
    different part of the paper, so we first take one card per distinct
    page (spreading coverage), then fill remaining slots in stable order.
    """
    if not candidates:
        return []

    by_page = {}
    page_order = []

    for card in candidates:
        page = card.get("page")
        if page not in by_page:
            by_page[page] = []
            page_order.append(page)
        by_page[page].append(card)

    selected = []
    used = set()

    # Round 1: one card per page so every major section is represented.
    for page in page_order:
        if len(selected) >= max_cards:
            break
        for card in by_page[page]:
            question = card.get("question", "").strip()
            if question and question not in used:
                selected.append(card)
                used.add(question)
                break

    # Round 2: fill any remaining slots from the stable candidate order.
    if len(selected) < max_cards:
        for card in candidates:
            if len(selected) >= max_cards:
                break
            question = card.get("question", "").strip()
            if question and question not in used:
                selected.append(card)
                used.add(question)

    return selected[:max_cards]


def build_context(results):

    contexts = []

    for item in results:

        contexts.append(
            f"""Document: {item['filename']}
Section: {item.get('section', 'Document')}
Page: {item['page']}

{item['text'][:1200]}
"""
        )

    return contexts


def build_sources(results, *, include_prompt_excerpt=False):

    unique = {}

    for item in results:

        key = (
            item["filename"],
            item["page"],
        )

        if key not in unique:

            unique[key] = item

    return [

        Source(
            filename=item["filename"],
            page=item["page"],
            chunk_number=item["chunk_number"],
            preview=item["text"][:1200] if include_prompt_excerpt else item["preview"],
            score=item.get("score", 1.0),
        )

        for item in list(unique.values())[:MAX_SOURCES]

    ]

async def generate_suggested_questions(
    contexts: list[str],
) -> list[str]:

    prompt = f"""
You are PaperMind AI.

Based ONLY on the research paper context below, generate exactly 3 short follow-up questions.

Rules:
- Return ONLY the questions.
- One question per line.
- Do not number them.
- Maximum 12 words each.
- Do not repeat the user's previous question.

CONTEXT

{"".join(contexts)}
"""

    response = await OllamaService.generate(prompt)

    questions = [
        line.strip("-• ").strip()
        for line in response.splitlines()
        if line.strip()
    ]

    return questions[:3]

@router.post(
    "/chat",
    response_model=ChatResponse,
)
async def chat(
    request: ChatRequest,
):

    total = time.perf_counter()

    search_start = time.perf_counter()

    results = SearchService.search(
    query=request.question,
    filename=request.filename,
    limit=CHAT_LIMIT,
)

    print("=" * 80)

    for r in results:
        print(f"""
Score: {r.get('score')}
Section: {r.get('section')}
Page: {r['page']}
Preview:
{r['preview']}
""")

    print("=" * 80)

    print(
        f"Search: {time.perf_counter() - search_start:.3f}s"
    )

    contexts = build_context(results)

    history = request.history[-MAX_HISTORY:]

    prompt = PromptBuilder.build(
        contexts=contexts,
        question=request.question,
        history=history,
    )

    print("=" * 80)
    print("Prompt length:", len(prompt))
    print("=" * 80)
    print(prompt[:1500])
    print("=" * 80)

    llm_start = time.perf_counter()

    answer = await OllamaService.generate(
        prompt
    )

    suggested_questions = await generate_suggested_questions(
    contexts
)

    print(
        f"LLM: {time.perf_counter() - llm_start:.3f}s"
    )

    print(
        f"TOTAL: {time.perf_counter() - total:.3f}s"
    )

    return ChatResponse(
    answer=answer,
    sources=build_sources(results),
    suggested_questions=suggested_questions,
)


@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
):
    print("=" * 80)
    print("=" * 80)

    results = SearchService.acronym_definition(request.question, request.filename) or SearchService.search(
    query=request.question,
    filename=request.filename,
    limit=CHAT_LIMIT,
)

    contexts = build_context(results)

    history = request.history[-MAX_HISTORY:]

    prompt = PromptBuilder.build(
        contexts=contexts,
        question=request.question,
        history=history,
    )

    sources = [

        {
            "filename": s.filename,
            "page": s.page,
            "chunk_number": s.chunk_number,
            "preview": s.preview,
            "score": s.score,
        }

        for s in build_sources(results, include_prompt_excerpt=True)

    ]

    async def event_generator():

        async for token in OllamaService.generate_stream(
            prompt
        ):

            yield (
                f"data: "
                f"{json.dumps({'token': token})}\n\n"
            )

        yield (
            f"data: "
            f"{json.dumps({'done': True, 'sources': sources})}\n\n"
        )

    return StreamingResponse(

        event_generator(),

        media_type="text/event-stream",

        headers={

            "Cache-Control": "no-cache",

            "Connection": "keep-alive",

            "X-Accel-Buffering": "no",

        },

    )

@router.post("/review")
async def review_paper(
    request: ChatRequest,
):

    total = time.perf_counter()

    if not request.filename:
        raise ValueError("No filename provided.")

    chunks = QdrantService.get_full_paper(request.filename)

    if not chunks:
        return {
            "answer": "No extractable page content is available to review.",
            "sources": [],
        }

    # Multi-batch: analyse page-bounded groups then combine into a final
    # review so the whole paper is considered without overflowing num_ctx.
    batches = batch_chunks(chunks)

    aggregate_notes = []
    failed_batches = []

    for index, batch in enumerate(batches):

        context = build_grounded_context(batch)

        try:
            data = await OllamaService.generate_json(
                PromptBuilder.build_review_extract(
                    context,
                    index,
                ),
                num_predict=1000,
                num_gpu=0,
            )
        except Exception as e:
            # Isolate a single failing batch instead of losing the whole
            # review. Record it so the final prompt does not pretend this
            # part of the paper was analyzed.
            print(
                f"WARNING: review batch {index + 1} failed: "
                f"{type(e).__name__}: {e}"
            )
            failed_batches.append(index + 1)
            continue

        if isinstance(data, dict):
            notes = data.get("notes") or data
            aggregate_notes.append(
                json.dumps(notes, ensure_ascii=False)
            )
        else:
            # Keep going even if one batch's JSON is malformed.
            aggregate_notes.append(str(data))

    if not aggregate_notes:
        raise HTTPException(502, "The local model could not read the paper for this review. Please try again.")

    combined = "\n\n---\n\n".join(aggregate_notes)

    prompt = PromptBuilder.build_review_final(
        combined,
        request.filename,
        failed_batches=failed_batches,
    )

    try:
        answer = await OllamaService.generate(prompt, num_predict=1500, num_gpu=0)
    except httpx.HTTPError as error:
        raise HTTPException(502, "The local model could not finish the review. Please try again.") from error

    print(
        f"REVIEW: {time.perf_counter() - total:.3f}s "
        f"batches={len(batches)} failed={failed_batches}"
    )

    return {
        "answer": answer,
        "sources": build_sources_from_chunks(chunks),
    }

@router.post(
    "/flashcards",
    response_model=FlashcardsResponse,
    response_model_exclude_none=True,
)
async def generate_flashcards(
    request: ChatRequest,
):

    if not request.filename:
        raise ValueError("No filename provided.")

    chunks = QdrantService.get_full_paper(request.filename)

    if not chunks:
        return FlashcardsResponse(flashcards=[])

    # Generate a bounded number of grounded candidate cards per batch,
    # then select a page-diverse capped set.
    batches = batch_chunks(chunks)

    candidates = []
    seen_questions = set()
    failed_batches = 0
    had_candidates = False

    for index, batch in enumerate(batches):

        try:
            data = await OllamaService.generate_json(
                PromptBuilder.build_flashcards_batch(
                    build_grounded_context(batch),
                    index,
                ),
                num_predict=700,
                num_gpu=0,
            )
        except Exception as e:
            failed_batches += 1
            print(
                f"WARNING: flashcards batch {index + 1} failed: "
                f"{type(e).__name__}: {e}"
            )
            continue

        items = (
            data.get("flashcards")
            if isinstance(data, dict)
            else []
        )

        if not isinstance(items, list):
            continue

        had_candidates = had_candidates or bool(items)
        for item in items:

            if not is_usable_flashcard_candidate(item, batch):
                continue

            question = item["question"].strip()
            answer = item["answer"].strip()

            if question in seen_questions:
                continue

            sources = verified_flashcard_sources(item, batch)
            if not sources:
                continue
            seen_questions.add(question)
            candidates.append({
                "question": question,
                "answer": answer,
                "page": sources[0].page,
                "sources": sources,
            })

    if batches and failed_batches == len(batches):
        raise HTTPException(
            status_code=502,
            detail="Flashcards generation failed for every batch.",
        )

    if failed_batches:
        print(
            f"WARNING: flashcards returned partial results; "
            f"{failed_batches} of {len(batches)} batches failed."
        )

    if had_candidates and len(candidates) < MIN_CITED_FLASHCARDS:
        verified = build_indexed_fact_flashcards(chunks, MAX_FLASHCARDS - len(candidates))
        candidates.extend(
            {"question": card.question, "answer": card.answer, "page": card.sources[0].page,
             "sources": card.sources}
            for card in verified
        )

    return FlashcardsResponse(
        flashcards=[
            Flashcard(
                question=card["question"],
                answer=card["answer"],
                sources=card["sources"],
            )
            for card in select_top_flashcards(candidates)
        ]
    )

quiz_logger = logging.getLogger("app.quiz")


@router.post(
    "/quiz",
    response_model=QuizResponse,
)
async def generate_quiz(request: ChatRequest, response: Response = None):
    if not request.filename or not request.filename.strip():
        raise HTTPException(status_code=422, detail="A paper filename is required to generate a quiz.")

    chunks = QdrantService.get_full_paper(request.filename)
    if not chunks:
        quiz_logger.info("Quiz finished status=no_indexed_chunks")
        return QuizResponse(questions=[])

    paper_text = quiz_paper_text(chunks)
    rejection_records = []
    questions: list[QuizQuestion] = build_source_fact_questions(
        chunks, paper_text, MAX_QUIZ_QUESTIONS, rejection_records,
    )
    quiz_logger.info("Quiz source_fact_count=%d", len(questions))
    if len(questions) >= MIN_SOURCE_QUIZ_QUESTIONS:
        save_quiz_rejections(rejection_records)
        quiz_logger.info("Quiz finished strategy=source_fact questions=%d ollama_batches=0", len(questions))
        return QuizResponse(questions=questions)

    definitions = build_source_definition_questions(
        chunks, paper_text, MAX_QUIZ_QUESTIONS - len(questions), rejection_records,
    )
    quiz_logger.info("Quiz source_definition_count=%d", len(definitions))
    questions.extend(definitions)
    if len(questions) >= MIN_SOURCE_QUIZ_QUESTIONS:
        save_quiz_rejections(rejection_records)
        quiz_logger.info("Quiz finished strategy=source_definition questions=%d ollama_batches=0", len(questions))
        return QuizResponse(questions=questions)

    seen_questions = {question.question.casefold() for question in questions}
    unusable_batches = 0
    timed_out = False
    loop = asyncio.get_running_loop()
    deadline = loop.time() + QUIZ_FALLBACK_SECONDS
    for index, batch in enumerate(batch_chunks(chunks), start=1):
        available = collect_quiz_evidence(batch)
        if not available:
            quiz_logger.info("Quiz batch=%d status=no_eligible_evidence", index)
            continue
        remaining = deadline - loop.time()
        if remaining <= 0:
            timed_out = True
            quiz_logger.warning("Quiz status=fallback_deadline next_batch=%d", index)
            break
        batch_started = loop.time()
        budget = min(QUIZ_BATCH_SECONDS, remaining)
        try:
            async with asyncio.timeout(budget):
                data = await OllamaService.generate_json(
                    PromptBuilder.build_quiz_batch(quiz_evidence_context(available), index - 1),
                    num_predict=900,
                    num_gpu=0,
                    format_schema=QUIZ_OUTPUT_SCHEMA,
                    parse_response=parse_quiz_output,
                )
            if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
                raise QuizModelOutputError("missing_questions_array")
        except TimeoutError:
            timed_out = True
            unusable_batches += 1
            quiz_logger.warning("Quiz batch=%d status=timeout budget_seconds=%.1f", index, budget)
            if remaining <= QUIZ_BATCH_SECONDS:
                break
            continue
        except QuizModelOutputError as error:
            unusable_batches += 1
            quiz_logger.warning("Quiz batch=%d status=malformed_output reason=%s", index, error)
            continue
        except Exception as error:
            unusable_batches += 1
            quiz_logger.warning("Quiz batch=%d status=model_call_failed error_type=%s", index, type(error).__name__)
            continue

        items = data["questions"]
        accepted = rejected = duplicates = 0
        for item_index, item in enumerate(items, start=1):
            reasons = []
            question = build_quiz_question(
                item, batch, available, paper_text=paper_text,
                require_model_shape=True, on_reject=reasons.append,
            )
            if question is None:
                rejected += 1
                if len(rejection_records) < MAX_QUIZ_REJECTIONS:
                    rejection_records.append(quiz_rejection(index, item_index, item, available, reasons[0]))
                quiz_logger.info(
                    "Quiz batch=%d candidate=%d status=rejected reason=%s shape=%s",
                    index, item_index, reasons[0], quiz_candidate_shape(item),
                )
                continue
            key = question.question.casefold()
            if key in seen_questions:
                duplicates += 1
                if len(rejection_records) < MAX_QUIZ_REJECTIONS:
                    rejection_records.append(quiz_rejection(index, item_index, item, available, "duplicate_question"))
                quiz_logger.info("Quiz batch=%d candidate=%d status=rejected reason=duplicate_question", index, item_index)
                continue
            seen_questions.add(key)
            questions.append(question)
            accepted += 1
            if len(questions) >= MAX_QUIZ_QUESTIONS:
                break

        if not items:
            status = "empty"
        elif accepted:
            status = "accepted"
        elif duplicates:
            status = "duplicates_only"
        else:
            status = "invalid_candidates"
            unusable_batches += 1
        quiz_logger.info(
            "Quiz batch=%d status=%s candidates=%d accepted=%d rejected=%d duplicates=%d elapsed_seconds=%.3f",
            index, status, len(items), accepted, rejected, duplicates, loop.time() - batch_started,
        )
        if len(questions) >= MAX_QUIZ_QUESTIONS:
            break

    save_quiz_rejections(rejection_records)
    if timed_out:
        quiz_logger.warning("Quiz finished status=fallback_timeout questions=%d", len(questions))
        if response is not None:
            response.headers["X-PaperMind-Quiz-Partial"] = "fallback-timeout"
        if not questions:
            raise HTTPException(
                status_code=502,
                detail="Quiz generation timed out before any usable questions were available.",
            )
    if not questions and unusable_batches:
        quiz_logger.warning("Quiz finished status=no_usable_questions unusable_batches=%d", unusable_batches)
        raise HTTPException(
            status_code=502,
            detail="Quiz generation returned no usable questions.",
        )
    return QuizResponse(questions=questions)
