from fastapi import APIRouter, HTTPException
import time
import json
import httpx

from app.core.logger import logger

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Source,
)

from app.services.search_service import SearchService
from app.llm.prompt_builder import PromptBuilder
from app.llm.ollama_service import OllamaService

router = APIRouter()


@router.post(
    "/multi-chat",
    response_model=ChatResponse,
)
async def multi_chat(
    request: ChatRequest,
):

    total = time.perf_counter()

    results = []

    for filename in request.filenames:
        paper_results = SearchService.search(
            query=request.question,
            filename=filename,
            limit=8,
        )
        results.extend(paper_results)

    grouped_contexts = {}

    for filename in request.filenames:
        grouped_contexts[filename] = []

    for item in results:
        filename = item["filename"]

        grouped_contexts.setdefault(
            filename,
            []
        ).append(
            f"""
    SOURCE FILE: {filename}
    PAGE: {item.get("page")}
    SECTION: {item.get("section", "Document")}

    EXCERPT:
    {item["text"]}

    END EXCERPT FROM: {filename}
    """.strip()
        )
    
    document_analyses = []

    for filename in request.filenames:

        document_content = "\n\n---\n\n".join(
            grouped_contexts.get(filename, [])
        )

        if not document_content:
            document_content = (
                "NO RELEVANT EXCERPTS RETRIEVED FOR THIS DOCUMENT."
            )

        analysis_prompt = PromptBuilder.build_document_analysis(
            filename=filename,
            context=document_content,
            question=f"""
Analyze ONLY {filename}.

Extract all information from this document that is relevant
to the following comparison topic:

{request.question}

Do NOT compare {filename} with another document.
Do NOT mention another filename.
Only explain what {filename} itself says about the requested topic.
""".strip(),
        )

        try:
            analysis_data = await OllamaService.generate_json(
                analysis_prompt,
                num_predict=1100,
                num_gpu=0,
            )
        except Exception as e:
            # Isolate a failing document analysis; do not lose the whole
            # multi-paper comparison because one paper could not be parsed.
            logger.warning("Multi-PDF document analysis failed (%s)", type(e).__name__)
            document_analyses.append(
                {
                    "filename": filename,
                    "findings": [],
                }
            )
            continue

        document_analyses.append(
            analysis_data
        )

# ========================================
# BUILD FINDINGS BY FILE
# ========================================

    findings_by_file = {}

    for filename, analysis in zip(
        request.filenames,
        document_analyses,
    ):
        findings_by_file[filename] = analysis.get(
            "findings",
            []
        )


# ========================================
# GROUP FINDINGS BY PRECISE PROPERTY
# ========================================

    findings_by_property = {}

    for filename, findings in findings_by_file.items():

        for finding in findings:

            prop = (
                finding.get("property")
                or finding.get("aspect")
                or "other"
            ).strip().lower()

            findings_by_property.setdefault(
                prop,
                {}
            )

            findings_by_property[prop].setdefault(
                filename,
                []
            )

            findings_by_property[prop][filename].append(
                finding
            )


# ========================================
# KEEP ONLY PROPERTIES PRESENT IN >=2 FILES
# ========================================

    matching_properties = {}

    for prop, documents in findings_by_property.items():

        participating_documents = [
            filename
            for filename in request.filenames
            if filename in documents
        ]

        if len(participating_documents) >= 2:

            matching_properties[prop] = {
                filename: documents[filename]
                for filename in participating_documents
            }


# ========================================
# BUILD FINAL COMPARISON CONTEXT
# ========================================

    comparison_context = json.dumps(
        {
            "documents": document_analyses,
            "matching_properties": matching_properties,
        },
        indent=2,
    )

    prompt = PromptBuilder.build_multi_chat(
        comparison_context,
        request.question,
        request.filenames,
    )

    try:
        answer = await OllamaService.generate(prompt, num_gpu=0)
    except httpx.HTTPError as error:
        raise HTTPException(502, "The local model could not answer the multi-paper question. Please try again.") from error

    logger.info("Multi-PDF Chat completed in %.3fs", time.perf_counter() - total)

    sources = [
        Source(
            filename=item["filename"],
            page=item.get("page"),
            chunk_number=item["chunk_number"],
            preview=item.get("preview"),
            score=round(item.get("score", 1.0), 4),
        )
        for item in results
    ]

    return ChatResponse(
        answer=answer,
        sources=sources,
    )
