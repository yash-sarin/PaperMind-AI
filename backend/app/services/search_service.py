import re

from app.services.embedding_service import EmbeddingService
from app.services.qdrant_service import QdrantService

try:
    from qdrant_client.models import (
        Filter,
        FieldCondition,
        MatchValue,
    )
except ImportError:
    from qdrant_client.http.models import (
        Filter,
        FieldCondition,
        MatchValue,
    )


class SearchService:

    SCORE_THRESHOLD = 0.30
    MAX_RESULTS = 8
    MAX_QDRANT_RESULTS = 40

    OVERVIEW_KEYWORDS = [
        "summary",
        "summarize",
        "overview",
        "abstract",
        "what is this paper about",
        "what does this paper do",
        "main idea",
        "research problem",
        "paper about",
    ]

    @staticmethod
    def is_overview_question(question: str):

        q = question.lower()

        return any(
            keyword in q
            for keyword in SearchService.OVERVIEW_KEYWORDS
        )

    @staticmethod
    def is_reference_chunk(
        section: str,
        text: str,
    ) -> bool:

        section_lower = section.lower().strip()
        text_lower = text.lower().strip()

        if any(
            keyword in section_lower
            for keyword in [
                "reference",
                "references",
                "bibliography",
            ]
        ):
            return True

        if (
            text_lower.startswith("references")
            or text_lower.startswith("bibliography")
        ):
            return True

        if re.search(
            r"^\s*(?:\d{4}\.\s*)?\[\d+\]",
            text_lower,
        ):
            return True

        citation_markers = [
            "doi.org",
            "arxiv:",
            "arxiv.org",
            "proceedings",
            "journal of",
            "preprint",
            "co rr abs",
            "corr abs",
        ]

        if any(
            marker in text_lower
            for marker in citation_markers
        ):
            return True

        if text_lower.count("et al.") >= 1:
            return True

        return False

    @staticmethod
    def is_low_quality_chunk(text: str) -> bool:

        text = text.strip()

        if not text:
            return True

        words = text.split()

        if len(words) < 20:
            return True

        alpha_words = sum(
            any(char.isalpha() for char in word)
            for word in words
        )

        if alpha_words / len(words) < 0.55:
            return True

        numeric_tokens = sum(
            bool(
                re.fullmatch(
                    r"[-+]?\d*\.?\d+",
                    word.strip(".,;:()[]")
                )
            )
            for word in words
        )

        if numeric_tokens / len(words) > 0.30:
            return True

        return False

    @staticmethod
    def acronym_definition(question: str, filename: str | None) -> list[dict]:
        """Find an explicit expansion for a single-paper acronym question."""
        match = re.search(r"\b(?i:what does) ([A-Z]{2,12}) (?i:stand for)\b", question)
        if not filename or not match:
            return []

        acronym = match[1]
        word = r"[^\W\d_]+(?:[-‐‑][^\W\d_]+)*"
        definition = re.compile(
            rf"(?<![\w-])((?:{word}\s+){{{len(acronym) - 1}}}{word})\s*\({acronym}\)"
        )
        matches = {}
        for chunk in QdrantService.get_document_chunks(filename):
            if chunk["filename"] != filename or SearchService.is_reference_chunk(chunk["section"], chunk["text"]):
                continue
            for entry in definition.finditer(chunk["text"][:1200]):
                words = entry[1].split()
                if "".join(part[0].upper() for part in words) == acronym:
                    key = " ".join(words).casefold()
                    matches.setdefault(key, chunk)
        return list(matches.values()) if len(matches) == 1 else []

    @staticmethod
    def search(
        query: str,
        filename: str | None = None,
        filenames: list[str] | None = None,
        limit: int = 8,
    ):

        # -----------------------------
        # OVERVIEW MODE
        # -----------------------------

        if SearchService.is_overview_question(query):

            print("Search Intent: overview")

            if filename:

                chunks = QdrantService.get_document_chunks(
                    filename
                )

                overview_chunks = []

                for chunk in chunks:
                    if (
                        chunk["page"] == 1
                        and chunk.get("section") == "Document"
                    ):
                        overview_chunks.append(chunk)
                        break

                for chunk in chunks:
                    if "abstract" in chunk.get(
                        "section",
                        ""
                    ).lower():
                        overview_chunks.append(chunk)
                        break

                for chunk in chunks:
                    if "introduction" in chunk.get(
                        "section",
                        ""
                    ).lower():
                        overview_chunks.append(chunk)
                        break

                if overview_chunks:
                    return overview_chunks

        # -----------------------------
        # VECTOR SEARCH
        # -----------------------------

        print("Search Intent: semantic")

        limit = min(
            limit,
            SearchService.MAX_RESULTS,
        )

        vector = EmbeddingService.embed_text(query)

        search_filter = None

        if filenames:

            search_filter = Filter(
                should=[
                    FieldCondition(
                        key="filename",
                        match=MatchValue(
                            value=name
                        ),
                    )
                    for name in filenames
                ]
            )

        elif filename:

            search_filter = Filter(
                must=[
                    FieldCondition(
                        key="filename",
                        match=MatchValue(
                            value=filename
                        ),
                    )
                ]
            )

        results = QdrantService.client.query_points(
            collection_name=QdrantService.collection,
            query=vector,
            query_filter=search_filter,
            limit=min(
                limit * 5,
                SearchService.MAX_QDRANT_RESULTS,
            ),
        ).points

        print(
            f"\n========== RAW RESULTS FOR {filename} =========="
        )

        for result in results:

            payload = result.payload

            print(
                f"FILE: {payload.get('filename')} | "
                f"PAGE: {payload.get('page')} | "
                f"SECTION: {payload.get('section')} | "
                f"SCORE: {float(result.score):.4f}"
            )

        print(
            "===============================================\n"
        )

        response = []
        seen = set()
        page_counts = {}

        for result in results:

            score = float(result.score)

            if score < SearchService.SCORE_THRESHOLD:
                continue

            payload = result.payload

            section = payload.get(
                "section",
                ""
            ).lower()

            text = payload.get(
                "text",
                ""
            )

            if SearchService.is_reference_chunk(
                section,
                text,
            ):
                continue

            if SearchService.is_low_quality_chunk(text):
                continue

            page_key = (
                payload["filename"],
                payload["page"],
            )

            if page_counts.get(page_key, 0) >= 2:
                continue

            key = (
                payload["filename"],
                payload["page"],
                payload["chunk_number"],
            )

            if key in seen:
                continue

            seen.add(key)

            response.append({
                "score": round(score, 4),
                "filename": payload["filename"],
                "page": payload["page"],
                "section": payload.get(
                    "section",
                    "Document"
                ),
                "chunk_number": payload["chunk_number"],
                "preview": payload["preview"],
                "text": payload["text"],
            })

            page_counts[page_key] = (
                page_counts.get(page_key, 0) + 1
            )

            if len(response) >= limit:
                break

        search_source = (
            filename
            or (
                ", ".join(filenames)
                if filenames
                else "multiple files"
            )
        )

        print(
            "SEARCHED:",
            search_source,
            "FOUND:",
            len(response),
        )

        return response
