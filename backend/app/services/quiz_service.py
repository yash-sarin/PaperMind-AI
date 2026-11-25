import json
import random
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from app.schemas.quiz import QuizQuestion


_POSITIONAL_CHOICE = re.compile(
    r"\b(?:all|none|both|neither) of (?:the )?(?:above|below)\b"
    r"|\b(?:both |neither )?[a-d] (?:and|or|nor) [a-d]\b"
    r"|\b(?:answer|option|choice)s? [a-d]\b",
    re.IGNORECASE,
)
_MARKDOWN_SYNTAX = re.compile(r"([\\`*_\[\]$<&])")
_FENCED_JSON = re.compile(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", re.I | re.S)
_SENTENCE_BREAK = re.compile(
    r"(?<!\bet al\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bFig\.)(?<!\bEq\.)(?<!\bU\.S\.)"
    r"(?<=[.!?])\s+(?=[A-Z“])"
)
_PDF_TYPOGRAPHY = str.maketrans({
    "\u00ad": None, "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
    "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
})
_MATH_SYMBOL = re.compile(r"[=≤≥≈∝√∑∈⊤]")
_ANSWER_TYPOGRAPHY = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "‐": "-", "‑": "-"})
_TRAILING_PROSE_PUNCTUATION = re.compile(r"(?<=[^\W\d_]{2})[.,:;!?]$")
_WORD = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*")
_LEADING_SCOPE = re.compile(r"^(?:For|Under|When|If|With|Without|Given|In|On)\b[^,]+,\s", re.I)
_SCOPE_CUE = re.compile(r"\b(?:without|unless|only|except|if|when|under)\b", re.I)
_NAMED_ENTITY = r"(?:[A-Z][\w†‡-]* ){1,3}(?:model|dataset|method|baseline|experiment|architecture)\b"
_NAMED_SUBJECT = re.compile(
    rf"^(?:(?:The|Our) )?{_NAMED_ENTITY}|^The [^,.;]{{1,64}}?\b(?:in|for|of|on) (?:the )?{_NAMED_ENTITY}"
)
_REFERENCE_START = re.compile(r"^(?:It|Its|They|Their|This|These|That|Those|Such)\b", re.I)
_CONFIGURED_VALUE = re.compile(r"\b(?:set (?:as|to|at)|chosen from|selected from|fixed (?:at|to))\b", re.I)
_BARE_VALUE = re.compile(r"\b(?:is|are|was|were|equals?)\s+\d", re.I)
_SETTING = re.compile(
    r"\b(?:configur\w+|train\w*|evaluat\w+|test\w*|experiment\w*|ablation\w*)\b", re.I
)
_COMPARISON = re.compile(r"\b(?:compared?|comparison|versus|unlike|alongside|vs\.)", re.I)
_SETTING_TOPICS = (
    re.compile(r"\b(?:encoders?|decoders?|attention|heads?|layers?|architectur\w+)\b", re.I),
    re.compile(r"\b(?:training|epochs?|batch|optimizers?|learning rate|dropout)\b", re.I),
    re.compile(r"\b(?:inputs?|outputs?|predictions?|forecast\w*|windows?|horizons?|sequences?)\b", re.I),
    re.compile(r"\b(?:accuracy|errors?|performance|metric\w*|scores?|loss)\b", re.I),
)
_VAGUE_SCOPE = re.compile(
    r"\b(?:this|these|that|same|above|previous|former|latter|here)\b"
    r"|^(?:for (?:example|comparison|reference|clarity)|in (?:short|summary)|on the other hand)\b", re.I
)
_SENTENCE_END = re.compile(r"(?<![.!?])[.!?]$")
_CLAUSE = re.compile(
    r"^(?:the|this|these|it|they|we|our)\b.{0,70}\b"
    r"(?:is|are|was|were|has|have|uses?|contains?|outperforms?)\b"
)
_CONTEXT_COMPONENT = re.compile(r"^(?:The (?:encoder|decoder)|Each (?:internal node|branch|leaf node))\b", re.I)
_COMPONENT_HEADING = re.compile(
    r"(?:\bFigure\s+\d+: [A-Z][\w-]+ architecture\.|^[A-Z][\w -]{2,55} [–—] How It Works\s*$)",
    re.M,
)
_OPTION_FORMAT = re.compile(r"[\x60<>\[\]]|^\s*(?:[-*•]\s|[A-D1-4][.)]\s)", re.I)
_SOURCE_CONTACT = re.compile(r"@[a-z0-9.-]+\.[a-z]{2,}\b", re.I)
_PLACEHOLDER_OPTIONS = {
    "answer", "correct answer", "correct option", "question", "questions", "option", "options",
    "source id", "evidence", "page", "chunk number", "explanation", "placeholder", "insert answer",
    "insert answer here", "example answer", "distractor", "distractors", "your answer here", "tbd", "n/a",
    "null", "none",
}
_NUMBER = re.compile(r"[+−-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?")
_QUIZ_UNIT = r"(?:points?|time steps?|epochs?|samples?|seconds?|minutes?|hours?|days?|tokens?|heads?|layers?)"
_QUANTITY = re.compile(rf"({_NUMBER.pattern})(?:\s+({_QUIZ_UNIT}))?", re.I)
_FOLLOWING_UNIT = re.compile(rf"\s+({_QUIZ_UNIT})\b", re.I)
_COORDINATED = re.compile(
    r"\s*(?:[,/]|(?:,\s*[^,.;:!?(){}\[\]]{1,32}){0,3},?\s*"
    r"(?:and/or|and|or|as well as)(?:\s+also)?)\s*",
    re.I,
)
_ANSWER_LIST = re.compile(r"\{[^{}]{1,160}\}|\[[^\[\]]{1,160}\]")

QUIZ_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "maxItems": 2,
            "items": {
                "type": "object",
                "properties": {
                    "source_id": {"type": "integer", "minimum": 1},
                    "distractors": {
                        "type": "array", "items": {"type": "string"},
                        "minItems": 3, "maxItems": 3, "uniqueItems": True,
                    },
                    "correct_answer": {"type": "string"},
                },
                "required": ["source_id", "correct_answer", "distractors"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["questions"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class QuizEvidence:
    text: str
    chunk: dict
    context: str = ""


class QuizModelOutputError(ValueError):
    """A reason code safe to log without exposing the model output."""


def parse_quiz_output(raw: str) -> dict:
    """Accept a JSON object, optionally enclosed in one complete JSON fence."""
    fence = _FENCED_JSON.fullmatch(raw.strip())
    try:
        parsed = json.loads(fence[1] if fence else raw)
    except json.JSONDecodeError as error:
        raise QuizModelOutputError("invalid_json") from error
    if not isinstance(parsed, dict) or not isinstance(parsed.get("questions"), list):
        raise QuizModelOutputError("missing_questions_array")
    return parsed


def _normalize(value: str) -> str:
    text = unicodedata.normalize("NFC", value.translate(_PDF_TYPOGRAPHY))
    return " ".join(text.split())


def _text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = _normalize(value)
    return text if text.isprintable() and "\ufffd" not in text else ""


def _choice_text(value: object) -> str:
    # Exact JSON integers can safely represent a number without changing its text.
    # Keep booleans, floats, and composite values invalid.
    if type(value) is int and abs(value) < 10**18:
        return str(value)
    return _text(value)


def _prose(value: str) -> bool:
    return len(value.split()) >= 5 and value.endswith((".", "?", "!"))


def _preceding_context(sentence: str, previous: str) -> str | None:
    """Return verified scope, empty context for independent prose, or None if uncertain."""
    leading = _LEADING_SCOPE.match(sentence)
    if _NAMED_SUBJECT.match(sentence) or (leading and not _VAGUE_SCOPE.search(leading[0])):
        return ""
    refers_back = bool(_REFERENCE_START.match(sentence) or (leading and _VAGUE_SCOPE.search(leading[0])))
    previous_scope = _LEADING_SCOPE.match(previous)
    previous_named_subject = _NAMED_SUBJECT.match(previous)
    named_setup = (
        bool(previous_named_subject)
        or bool(previous_scope and not _VAGUE_SCOPE.search(previous_scope[0]))
    ) and bool(_SETTING.search(previous) or _CONFIGURED_VALUE.search(previous) or _BARE_VALUE.search(previous))
    configured = _CONFIGURED_VALUE.search(sentence)
    topics = [topic for topic in _SETTING_TOPICS if topic.search(sentence)]
    carries_setting = bool(
        sentence.lower().startswith("the ") and topics and (
            configured or ((previous_scope or previous_named_subject) and _BARE_VALUE.search(sentence))
        )
    )
    if not (refers_back or carries_setting):
        return ""
    if (
        named_setup and any(topic.search(previous) for topic in topics)
        and len(previous) <= 240
        and not (_MATH_SYMBOL.search(previous) or _COMPARISON.search(previous))
    ):
        return previous
    return None


def _scoped_sentences(chunk: dict) -> dict[str, str | None]:
    contexts = {}
    for paragraph_index, paragraph in enumerate(re.split(r"\n[ \t]*\n", chunk["text"])):
        parts = _SENTENCE_BREAK.split(_normalize(paragraph))
        # A later chunk can start mid-word. A paragraph break resets preceding scope.
        if paragraph_index == 0 and chunk["chunk_number"] > 0:
            parts = parts[1:]
        previous = ""
        for part in parts:
            sentence = _text(part)
            if not (
                _prose(sentence) and _SENTENCE_END.search(sentence)
                and re.match(r'^[“"\(]*[^\W_]', sentence)
                and not sentence.lstrip('“"(')[0].islower()
            ):
                previous = ""
                continue
            context = _preceding_context(sentence, previous)
            # Identical sentences with conflicting contexts in one chunk cannot be disambiguated.
            if sentence in contexts and contexts[sentence] != context:
                context = None
            contexts[sentence] = context
            previous = sentence
    return contexts


def collect_quiz_evidence(batch: list[dict]) -> dict[int, QuizEvidence]:
    """Offer the model numbered prose spans with server-owned source coordinates."""
    evidence = {}
    seen = set()
    for chunk in batch:
        for sentence, context in _scoped_sentences(chunk).items():
            identity = (context, sentence)
            if context is None or identity in seen or _MATH_SYMBOL.search(sentence) or _SOURCE_CONTACT.search(sentence):
                continue
            seen.add(identity)
            evidence[len(evidence) + 1] = QuizEvidence(sentence, chunk, context)
    return evidence


def quiz_evidence_context(sources: dict[int, QuizEvidence]) -> str:
    lines = []
    for number, source in sources.items():
        lines.append(
            f"SOURCE {number} [PAGE: {source.chunk['page']}; CHUNK: {source.chunk['chunk_number']}]: {source.text}"
        )
        if source.context:
            lines.append(f"  PRECEDING CONTEXT (read only): {source.context}")
    return "\n".join(lines)


def quiz_paper_text(chunks: list[dict]) -> str:
    """Keep chunk boundaries while checking exact alternative completions."""
    return "\n".join(_normalize(chunk["text"]).translate(_ANSWER_TYPOGRAPHY).lower() for chunk in chunks)


def quiz_candidate_shape(candidate: object) -> dict:
    """Log only known field types and bounded sizes, never text or arbitrary keys."""
    if not isinstance(candidate, dict):
        return {"type": type(candidate).__name__}
    keys = ("source_id", "evidence", "page", "chunk_number", "options", "distractors", "correct_answer", "answer")
    return {
        "fields": {key: type(candidate[key]).__name__ for key in keys if key in candidate},
        "unknown_field_count": min(sum(key not in keys for key in candidate), 100),
        "option_count": min(len(candidate["options"]), 100) if isinstance(candidate.get("options"), list) else None,
        "distractor_count": min(len(candidate["distractors"]), 100) if isinstance(candidate.get("distractors"), list) else None,
        "evidence_chars": min(len(candidate["evidence"]), 10_000) if isinstance(candidate.get("evidence"), str) else None,
    }


def _term_pattern(term: str) -> str:
    return rf"(?<!\w){re.escape(term)}(?!\w)"


def _answer_term(text: str) -> str:
    """Remove presentation punctuation while preserving punctuation inside a term."""
    if not text:
        return ""
    text = _TRAILING_PROSE_PUNCTUATION.sub("", text.translate(_ANSWER_TYPOGRAPHY))
    if len(text) > 1 and text[0] in "\"'" and text[-1] == text[0]:
        text = _TRAILING_PROSE_PUNCTUATION.sub("", text[1:-1].strip())
    return text


def _answer_spans(term: str, evidence: str) -> list[tuple[int, int]]:
    # The typography substitutions are one-to-one, so spans still index the excerpt.
    # Look ahead to count overlapping occurrences. Protect technical tokens and numbers.
    text = evidence.translate(_ANSWER_TYPOGRAPHY)
    pattern = rf"(?<![\w+#−-])(?<!\w[./:])(?<!\d,)(?=({re.escape(term)})(?![\w+#†‡]|[-./:]\w|,\d))"
    spans = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        start, end = match.span(1)
        if match[1].lower() != term.lower():
            continue
        neighbors = text[start - 1:start] if start else ""
        neighbors += text[end:end + 1]
        if any(unicodedata.category(char).startswith("M") for char in neighbors):
            continue
        spans.append((start, end))
    return spans


def _numeric_choices(terms: list[str], correct_index: int, after: str) -> tuple[list[str], str]:
    quantities = [_QUANTITY.fullmatch(term) for term in terms]
    correct = quantities[correct_index]
    if correct is None:
        return terms, "inconsistent_option_type" if any(quantities) else ""
    if any(quantity is None for quantity in quantities):
        return terms, "inconsistent_option_type"

    answer_unit = (correct[2] or "").lower()
    following = _FOLLOWING_UNIT.match(after)
    visible_unit = following[1].lower() if following else ""
    rendered = []
    for term, quantity in zip(terms, quantities):
        unit = (quantity[2] or "").lower()
        if (answer_unit and unit != answer_unit) or (not answer_unit and unit and unit != visible_unit):
            return terms, "inconsistent_option_type"
        # Keep units already printed after the blank out of the selectable value.
        rendered.append(term if answer_unit else quantity[1])
    if len({Decimal(quantity[1].replace("−", "-")) for quantity in quantities}) != 4:
        return terms, "duplicate_options"
    return rendered, ""


def _same_answer_slot(term: str, evidence: str, start: int, end: int) -> str:
    answer_list = next((match.span() for match in _ANSWER_LIST.finditer(evidence)
                        if match.start() < start and end < match.end()), None)
    for left, right in _answer_spans(term, evidence):
        if left < end and start < right:
            return "overlapping_answer_choice"
        if answer_list and answer_list[0] < left and right < answer_list[1]:
            return "alternative_supported_completion"
        between = evidence[right:start] if right <= start else evidence[end:left]
        if _COORDINATED.fullmatch(between):
            return "alternative_supported_completion"
    return ""


def quiz_numeric_completions(before: str, after: str, paper_text: str) -> set[Decimal]:
    prefix = re.escape(before.translate(_ANSWER_TYPOGRAPHY).lower())
    suffix = re.escape(after.translate(_ANSWER_TYPOGRAPHY).lower())
    pattern = rf"(?<!\w){prefix}({_NUMBER.pattern.lower()}){suffix}(?!\w)"
    return {Decimal(match[1].replace("−", "-")) for match in re.finditer(pattern, paper_text)}


def _distractor_rejection(option: str, term: str, before: str, after: str, paper_text: str) -> str:
    term = term.lower()
    completion = (before + term + after).translate(_ANSWER_TYPOGRAPHY).lower()
    if re.search(_term_pattern(completion), paper_text):
        return "alternative_supported_completion"
    if _NUMBER.fullmatch(term) and Decimal(term.replace("−", "-")) in quiz_numeric_completions(before, after, paper_text):
        return "alternative_supported_completion"
    count = len(_WORD.findall(term))
    if _CLAUSE.search(term) or (
        count >= 5 and (
            _SENTENCE_END.search(option)
            or re.search(rf"(?:^|[.!?]\s+|\n){re.escape(term)}[.!?](?=\s|$)", paper_text)
        )
    ):
        return "distractor_is_statement"
    if count > 12:
        return "distractor_not_concise"
    return ""


def quiz_distractor_rejection(
    option: str, term: str, evidence: str, span: tuple[int, int], context: str, paper_text: str,
) -> str:
    start, end = span
    prefix = f"{context} " if context else ""
    return _same_answer_slot(term, evidence, start, end) or _distractor_rejection(
        option, term, prefix + evidence[:start], evidence[end:], paper_text,
    )


def quiz_source_number(value: object) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,5}", value.strip()):
        value = int(value)
    return value if type(value) is int and value > 0 else None


def _resolve_evidence(candidate, batch, sources) -> tuple[QuizEvidence | None, str]:
    if "source_id" in candidate:
        number = quiz_source_number(candidate["source_id"])
        if number is None:
            return None, "invalid_source_id"
        source = (sources or {}).get(number)
        return (source, "") if source else (None, "unknown_source_id")

    # Accept earlier structured output only if the evidence and coordinates match.
    evidence = _text(candidate.get("evidence"))
    if not _prose(evidence):
        return None, "invalid_evidence"
    page, number = candidate.get("page"), candidate.get("chunk_number")
    if type(page) is not int or page < 1 or type(number) is not int or number < 0:
        return None, "invalid_coordinates"
    matches = [chunk for chunk in batch if (chunk["page"], chunk["chunk_number"]) == (page, number)]
    if not matches:
        return None, "unknown_coordinates"
    for chunk in matches:
        # Reject damaged evidence, rather than unrelated damage elsewhere in its chunk.
        if re.search(_term_pattern(evidence), _normalize(chunk["text"])):
            return QuizEvidence(evidence, chunk), ""
    return None, "evidence_mismatch"


def quiz_choice_terms(choices: list, correct_answer: object) -> tuple[list[str], list[str], str]:
    options = [_choice_text(choice) for choice in choices]
    terms = [_answer_term(option) for option in options]
    reason = ""
    if not all(any(char.isalnum() for char in term) for term in terms):
        reason = "invalid_option_text"
    elif any(term.startswith("{") or term.endswith("}") for term in terms) or (
        _QUANTITY.fullmatch(_answer_term(_choice_text(correct_answer)))
        and any("{" in term or "}" in term for term in terms)
    ):
        reason = "structured_option"
    elif any(
        _OPTION_FORMAT.search(option)
        or re.sub(r"[_\s-]+", " ", term.lower()) in _PLACEHOLDER_OPTIONS
        for option, term in zip(options, terms)
    ):
        reason = "placeholder_option"
    elif any(_POSITIONAL_CHOICE.search(term) for term in terms):
        reason = "position_dependent_option"
    elif len({unicodedata.normalize("NFKC", term).casefold() for term in terms}) != 4:
        reason = "duplicate_options"
    return options, terms, reason


def assemble_quiz_question(prompt: str, excerpt: str, options: list[str], correct: str, source: QuizEvidence) -> QuizQuestion:
    safe_prompt = _MARKDOWN_SYNTAX.sub(r"\\\1", prompt)
    safe_excerpt = _MARKDOWN_SYNTAX.sub(r"\\\1", excerpt)
    random.shuffle(options)
    context = f"{source.context} " if source.context else ""
    return QuizQuestion(
        question=f"{safe_prompt}\n\n{safe_excerpt}",
        options=options,
        answer=options.index(correct),
        correct_answer=correct,
        explanation=f"{context}{source.text} ({source.chunk['filename']}, page {source.chunk['page']})",
    )


def build_quiz_question(
    candidate: object,
    batch: list[dict],
    sources: dict[int, QuizEvidence] | None = None,
    *,
    paper_text: str | None = None,
    require_model_shape: bool = False,
    on_reject: Callable[[str], None] | None = None,
) -> QuizQuestion | None:
    """Build an exact-text question only from locally verified evidence."""
    def reject(reason: str) -> None:
        if on_reject:
            on_reject(reason)
        return None

    if not isinstance(candidate, dict):
        return reject("malformed_candidate")

    if require_model_shape or "distractors" in candidate:
        if set(candidate) != {"source_id", "correct_answer", "distractors"}:
            return reject("invalid_model_fields")
        distractors = candidate["distractors"]
        if not isinstance(distractors, list):
            return reject("malformed_candidate")
        if len(distractors) != 3:
            return reject("wrong_option_count")
        choices = [candidate["correct_answer"], *distractors]
    else:
        # Keep the previous format available for offline replay and validation.
        choices = candidate.get("options")
        if not isinstance(choices, list):
            return reject("malformed_candidate")
        if len(choices) != 4:
            return reject("wrong_option_count")
    options, terms, reason = quiz_choice_terms(choices, candidate.get("correct_answer"))
    if reason:
        return reject(reason)
    correct_term = _answer_term(_choice_text(candidate.get("correct_answer")))

    if not correct_term:
        return reject("malformed_candidate")
    option_keys = [term.lower() for term in terms]
    if correct_term.lower() not in option_keys:
        return reject("answer_not_in_options")
    correct_index = option_keys.index(correct_term.lower())
    source, reason = _resolve_evidence(candidate, batch, sources)
    if source is None:
        return reject(reason)
    evidence = source.text
    contexts = _scoped_sentences(source.chunk)
    if evidence not in contexts:
        return reject("incomplete_excerpt")
    if _SOURCE_CONTACT.search(evidence):
        return reject("source_metadata")
    context = contexts[evidence]
    if context is None or (source.context and source.context != context):
        return reject("unresolved_scope")
    if not context and not _QUANTITY.fullmatch(correct_term) and _CONTEXT_COMPONENT.match(evidence):
        if _COMPONENT_HEADING.search(source.chunk["text"]):
            return reject("component_missing_named_scope")

    matches = _answer_spans(correct_term, evidence)
    if not matches:
        return reject("answer_not_found")
    if len(matches) > 1:
        return reject("answer_match_ambiguous")
    if context and _answer_spans(correct_term, context):
        return reject("answer_in_scope_context")
    start, end = matches[0]
    before, after = evidence[:start], evidence[end:]
    correct = evidence[start:end]
    answer_words = len(_WORD.findall(correct))
    context_words = len(_WORD.findall(before + " " + after))
    if context_words < 4 or answer_words > min(12, context_words):
        return reject("insufficient_blank_context")
    scope = _LEADING_SCOPE.match(evidence)
    if (scope and start < scope.end()) or _SCOPE_CUE.search(correct):
        return reject("blank_removes_scope")

    comparable, reason = _numeric_choices(terms, correct_index, after)
    if reason:
        return reject(reason)
    options = [new if new != old else option for new, old, option in zip(comparable, terms, options)]

    if paper_text is None:
        paper_text = quiz_paper_text(batch)
    context_prefix = f"{context} " if context else ""
    next_word = re.match(r"\s+([^\W_]+)\b", after)
    for idx, option in enumerate(options):
        if idx != correct_index:
            term = comparable[idx]
            if require_model_shape and next_word and re.search(rf"\b{re.escape(next_word[1])}$", term, re.I):
                return reject("distractor_repeats_clue_word")
            reason = quiz_distractor_rejection(
                option, term, evidence, (start, end), context, paper_text,
            )
            if reason:
                return reject(reason)

    options[correct_index] = correct
    excerpt_with_blank = context_prefix + before + "[…]" + after
    return assemble_quiz_question(
        "Which option exactly completes this excerpt from the paper?", excerpt_with_blank, options, correct,
        QuizEvidence(evidence, source.chunk, context),
    )
