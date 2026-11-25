import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from app.schemas.flashcards import FlashcardSource

_EQUATION_MARKER = re.compile(r"[=\u2211\u03a3\u221a\u222b\u2248\u2264\u2265^]")
_EQUATION_INTENT = re.compile(
    r"\b(?:equation|formula|function|expression)\b"
    r"|\bmeasurement\b.{0,50}\bdefined\b"
    r"|\bdefined\s+as\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"\b[A-Za-z]{2,}\b")
_FUNCTION_ANCHOR = re.compile(
    r"(?<!\w)[A-Za-z][A-Za-z0-9_]{0,7}\s*\([^()\n]{1,60}\)"
)
_VISIBLE_EXTRACTION_ARTIFACT = re.compile(
    r"\ufffd|[\ue000-\uf8ff]"
    r"|\bPLK\b"
    r"|\bL[Kk]\s+X\s+j\s*=\s*1\b"
    r"|\b[A-Za-z0-9]\s*\?\s*[A-Za-z0-9]"
    r"|=\s*\?\s*[A-Za-z0-9]",
    re.IGNORECASE,
)
_PROSE_TYPOGRAPHY = str.maketrans({
    "\u00ad": None, "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
    "−": "-", "‐": "-", "‑": "-", "’": "'",
})
_CLAUSE_BREAK = re.compile(r"(?<=[.!?;])\s+|,\s+(?:and|but|while)\s+|\s+and\s+(?=(?:the|its)\s+)", re.I)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_NAMED_SCOPE = re.compile(r"^For ([\w'’-]+(?: [\w'’-]+){0,3}),\s+", re.I)
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?!\w|\.\d)", re.I)
_QUESTION_WORDS = {
    "about", "are", "can", "could", "describe", "did", "does", "given", "has", "have",
    "how", "indicate", "into", "many", "mean", "name", "paper", "reported", "research",
    "specify", "study", "than", "that", "the", "their", "these", "they", "this", "was",
    "were", "what", "when", "where", "which", "who", "why", "with", "would", "used",
}


def _citation_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text.translate(_PROSE_TYPOGRAPHY)).split())


def _citation_words(text: str) -> set[str]:
    words = re.findall(r"\b[^\W\d_][^\W_]{2,}\b", text.casefold())
    return {
        word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word
        for word in words if word not in _QUESTION_WORDS
    }


def _excerpt_supports_card(excerpt: str, question: str, answer: str) -> bool:
    # Require the answer itself and the question's subject in the same clause.
    # For scalar answers, competing quantities in that clause make attribution unsafe.
    answer = _citation_text(answer).strip(" .!?")
    anchors = _citation_words(question) - _citation_words(answer)
    if not answer or not anchors:
        return False
    pattern = re.compile(rf"(?<!\w){re.escape(answer)}(?!\w)", re.I)
    for sentence in _SENTENCE_BREAK.split(excerpt):
        for clause in _CLAUSE_BREAK.split(sentence):
            if not pattern.search(clause) or not anchors <= _citation_words(clause):
                continue
            if re.search(r"\b(?:no|not|never|neither|cannot|false|except|unless|instead of|rather than)\b", clause, re.I):
                continue
            if _NUMBER.fullmatch(answer) and {n.lower() for n in _NUMBER.findall(clause)} != {answer.lower()}:
                continue
            return True
    return False


def _indexed_quote(chunk_text: str, chunk_number: int, quote: str, question: str, answer: str) -> str | None:
    pattern = re.compile(rf"(?<!\w){re.escape(quote)}(?!\w)", re.I)
    for paragraph_number, paragraph in enumerate(re.split(r"\n[ \t]*\n", chunk_text)):
        passages = _SENTENCE_BREAK.split(_citation_text(paragraph))
        for index, passage in enumerate(passages):
            match = pattern.search(passage)
            if not match or _VISIBLE_EXTRACTION_ARTIFACT.search(passage):
                continue
            if paragraph_number == 0 and index == 0 and chunk_number > 0 and passage[0].islower():
                # A clipped first sentence can hide the model or study condition.
                continue
            previous = passages[index - 1] if index else ""
            scope = _NAMED_SCOPE.match(passage) or _NAMED_SCOPE.match(previous)
            if scope and not _citation_words(scope[1]) <= _citation_words(question):
                continue
            # A copied fragment can omit a negation or condition elsewhere in
            # its indexed sentence. Check both the visible quote and its context.
            if _excerpt_supports_card(match[0], question, answer) and _excerpt_supports_card(passage, question, answer):
                return match[0]
    return None


def verified_flashcard_sources(
    candidate: Mapping[str, Any],
    source_chunks: Sequence[Mapping[str, Any]],
) -> list[FlashcardSource]:
    """Resolve each proposed quote against the specific indexed chunk given to the model."""
    additional = candidate.get("additional_sources")
    references = [candidate, *(additional[:3] if isinstance(additional, list) else [])]
    citations = []
    seen = set()
    for reference in references:
        if not isinstance(reference, Mapping):
            continue
        if any(isinstance(value, str) and not re.fullmatch(r"[0-9]{1,9}", value)
               for value in (reference.get("page"), reference.get("chunk_number"))):
            continue
        page = _coerce_int(reference.get("page"))
        number = _coerce_int(reference.get("chunk_number"))
        quote = reference.get("supporting_excerpt")
        if not page or page < 1 or number is None or number < 0 or not isinstance(quote, str):
            continue
        quote = _citation_text(quote)
        if not 20 <= len(quote) <= 500 or _VISIBLE_EXTRACTION_ARTIFACT.search(quote):
            continue
        for chunk in source_chunks:
            if (
                type(chunk.get("page")) is not int or type(chunk.get("chunk_number")) is not int
                or (chunk["page"], chunk["chunk_number"]) != (page, number)
            ):
                continue
            filename, text = chunk.get("filename"), chunk.get("text")
            if not isinstance(filename, str) or not filename or not isinstance(text, str):
                continue
            if "filename" in reference and reference["filename"] != filename:
                continue
            source = _indexed_quote(text, number, quote, candidate["question"], candidate["answer"])
            if source is None:
                continue
            key = filename, page, source.casefold()
            if key not in seen:
                citations.append(FlashcardSource(
                    filename=filename, page=chunk["page"], chunk_number=chunk["chunk_number"], excerpt=source,
                ))
                seen.add(key)
            break
    return citations


def is_usable_flashcard_candidate(
    candidate: Any,
    source_chunks: Sequence[Mapping[str, Any]] | None,
) -> bool:
    """Keep valid cards, excluding equations backed by visibly damaged text."""
    if not isinstance(candidate, Mapping):
        return False

    question = candidate.get("question")
    answer = candidate.get("answer")
    if (
        not isinstance(question, str)
        or not question.strip()
        or not isinstance(answer, str)
        or not answer.strip()
    ):
        return False

    if _EQUATION_MARKER.search(answer) and _VISIBLE_EXTRACTION_ARTIFACT.search(answer):
        return False

    if not _is_equation_focused(question, answer):
        return True

    matching_sources = _matching_source_chunks(candidate, source_chunks)
    return not any(
        _source_equation_is_damaged(question, answer, source.get("text"))
        for source in matching_sources
    )


def _is_equation_focused(question: str, answer: str) -> bool:
    combined = f"{question}\n{answer}"
    if not _EQUATION_MARKER.search(combined):
        return False

    if _EQUATION_INTENT.search(question):
        return True

    # A short, mostly symbolic answer is equation-focused even if the
    # question does not explicitly call it a formula or equation.
    return len(_WORD.findall(answer)) <= 6


def _matching_source_chunks(
    candidate: Mapping[str, Any],
    source_chunks: Sequence[Mapping[str, Any]] | None,
) -> list[Mapping[str, Any]]:
    if not isinstance(source_chunks, Sequence) or isinstance(
        source_chunks, (str, bytes)
    ):
        return []

    page = _coerce_int(candidate.get("page"))
    chunk_number = _coerce_int(candidate.get("chunk_number"))
    page_chunks = [
        chunk
        for chunk in source_chunks
        if isinstance(chunk, Mapping)
        and (page is None or _coerce_int(chunk.get("page")) == page)
    ]

    exact = []
    if page is not None and chunk_number is not None:
        exact = [
            chunk
            for chunk in page_chunks
            if _coerce_int(chunk.get("chunk_number")) == chunk_number
        ]

    anchors = _function_anchors(
        f"{candidate.get('question', '')}\n{candidate.get('answer', '')}"
    )
    if anchors:
        # Page/chunk values come from the model. Trust them only when the
        # matched source also contains the card's equation anchor.
        for possible_sources in (exact, page_chunks, list(source_chunks)):
            anchor_matches = [
                chunk
                for chunk in possible_sources
                if isinstance(chunk, Mapping)
                and any(
                    _contains_anchor(str(chunk.get("text", "")), anchor)
                    for anchor in anchors
                )
            ]
            if anchor_matches:
                return anchor_matches

    return exact


def _function_anchors(text: str) -> list[str]:
    return [match.group(0) for match in _FUNCTION_ANCHOR.finditer(text)]


def _contains_anchor(source_text: str, anchor: str) -> bool:
    parts = [part for part in re.split(r"\s+", anchor.strip()) if part]
    pattern = r"\s*".join(re.escape(part) for part in parts)
    return bool(re.search(pattern, source_text, re.IGNORECASE))


def _source_equation_is_damaged(
    question: str,
    answer: str,
    source_text: Any,
) -> bool:
    if not isinstance(source_text, str) or not source_text:
        return False

    normalized_source = re.sub(r"\s+", " ", source_text)
    anchors = _function_anchors(f"{question}\n{answer}")
    expression_start = None
    for anchor in anchors:
        parts = [part for part in re.split(r"\s+", anchor.strip()) if part]
        pattern = r"\s*".join(re.escape(part) for part in parts)
        match = re.search(pattern, normalized_source, re.IGNORECASE)
        if match:
            expression_start = match.end()
            break

    if expression_start is None:
        assignment = re.search(r"=", normalized_source)
        if not assignment:
            return False
        expression_start = assignment.start()

    expression_window = normalized_source[
        expression_start : expression_start + 420
    ]
    return bool(_VISIBLE_EXTRACTION_ARTIFACT.search(expression_window))


def _coerce_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None
