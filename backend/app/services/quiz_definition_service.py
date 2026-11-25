import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from app.schemas.quiz import QuizQuestion
from app.services.quiz_diagnostics import MAX_QUIZ_REJECTIONS, quiz_rejection
from app.services.quiz_service import (
    QuizEvidence,
    _SENTENCE_BREAK,
    _normalize,
    assemble_quiz_question,
    quiz_choice_terms,
    quiz_distractor_rejection,
)


_GLOSSARY = re.compile(
    r"(?im)^[ \t]*(?P<heading>glossary|definitions|terminology|key terms|key concept summaries):?[ \t]*$"
)
_NAMED_HEADING = re.compile(r"(?m)^(?P<heading>[A-Z][\w -]{2,55} [–—] How It Works)\s*\n")
_TERM = r"[A-Z][A-Za-z0-9-]*(?: [A-Z][A-Za-z0-9-]*){0,4}"
_ENTRY = re.compile(rf"^(?P<term>{_TERM}): (?P<meaning>.+)$")
_EMBEDDED_ENTRY = re.compile(rf"\b{_TERM}:\s")
_PROSE = re.compile(
    rf"^(?:(?P<scope>(?:In|For) {_TERM}), )?(?:An? |The )?(?P<term>{_TERM}) "
    r"(?:(?P<explicit>is defined as|refers to) |is (?=an? ))(?P<meaning>.+)$"
)
_GENUS = re.compile(
    r"^(?:an? )?(?:[a-z][\w-]* ){0,5}?"
    r"(algorithm|model|method|metric|measure|technique|process|protocol|operation|function|mechanism)\b",
    re.I,
)
_LIST_HEADER = re.compile(
    r"(?im)^[ \t]*(?P<heading>Datasets):?[ \t]*\n\s*"
    r"[^:]{1,180}\bdescription of (?:the )?(?P<count>[1-9]\d?|three|four|five|six|seven|eight|nine|ten)"
    r" (?:[a-z-]+ ){0,3}datasets\s*:\s*(?=\(1\))"
)
_LIST_COUNTS = dict(zip("three four five six seven eight nine ten".split(), range(3, 11), strict=True))
_LIST_MODEL = re.compile(r"\bevaluate (?:the proposed )?([A-Z][\w-]+) on\b")
_LEADING_NAMED_SCOPE = re.compile(rf"^(?P<scope>(?:For|In) {_TERM}), ")
_NUMBERED = re.compile(r"(?:^|(?<=[.\n]))\s*\(([1-9]\d?)\)\s+")
_DATASET = re.compile(
    rf"^(?P<term>{_TERM})(?: \[\d+\])? (?P<meaning>"
    r"(?:dataset )?(?:contains?|records?|includes?|is a collection of|is recorded)\b.*)$"
)
_FOOTNOTE = re.compile(r"(.*[A-Za-z])([1-9])$")
_INVALID_TERM = {
    "a", "an", "the", "this", "these", "that", "it", "we", "figure", "section", "table",
    "examples", "example", "common types", "notes", "advantages", "disadvantages", "model", "method", "result",
}
_NONDEFINITION = re.compile(
    r"[\x00-\x1f\ufffd<>{}]|\b\w+-\s+\w+\b|\.\.\.|"
    r"^(?:this|it|they|the same|see|as above|as follows|either|a kind of)\b|"
    r"\b(?:a|an|and|by|for|in|of|the|to|with)\s*\.$|"
    r"\b(?:also known as|also called|alternatively called|short for|aka)\b",
    re.I,
)
_WORD = re.compile(r"[a-z0-9]+")
_IGNORED = {
    "a", "an", "the", "of", "in", "on", "as", "and", "are", "to", "is", "that", "for",
    "with", "by", "each", "it", "one", "from", "dataset", "contains", "records", "includes",
}


@dataclass(frozen=True)
class QuizDefinition:
    term: str
    meaning: str
    category: str
    scope: str
    evidence: QuizEvidence
    source_term: str

    @property
    def group(self) -> tuple:
        chunk = self.evidence.chunk
        # An explicit glossary is a peer set within its own indexed block.
        # Never pool same-named glossaries from unrelated sections or pages.
        location = (chunk["page"], chunk["chunk_number"]) if self.category == "glossary term" else ()
        return chunk["filename"], chunk["section"], self.category, self.scope, location


def _key(text: str) -> str:
    return " ".join(
        word.rstrip("s") if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word
        for word in _WORD.findall(text.casefold())
    )


def _mentions(term: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(_key(term))}(?!\w)", _key(text)))


def _definition(match: re.Match, excerpt: str, chunk: dict, category: str, scope: str,
                context: str = "", term: str | None = None) -> QuizDefinition | None:
    source_term = match["term"]
    label = term or source_term
    meaning = match["meaning"]
    if (
        _key(label) in _INVALID_TERM or len(_WORD.findall(meaning.lower())) < 5
        or len(excerpt) > 430 or not meaning.endswith(".")
        or _NONDEFINITION.search(meaning) or _EMBEDDED_ENTRY.search(meaning)
        or not re.search(r"(?<!\w)" + re.escape(excerpt) + r"(?!\w)", _normalize(chunk["text"]))
    ):
        return None
    # A definition may spell out a dataset acronym in the same sentence.
    # Use that verified expansion in the clue and keep the source quote intact.
    if category == "dataset":
        acronym = re.search(rf"([A-Za-z -]{{3,64}})\s*\({re.escape(label)}\)", meaning)
        if acronym:
            preceding = acronym[1].split()
            for count in range(1, len(preceding) + 1):
                expansion = " ".join(preceding[-count:])
                if "".join(word[0] for word in re.findall(r"[A-Za-z]+", expansion)).upper() == label:
                    meaning = re.sub(rf"\s*\({re.escape(label)}\)", "", meaning)
                    meaning = re.sub(rf"\b{re.escape(label)}\b", expansion, meaning)
                    break
        # Lowercase descriptive words such as "exchange rates" are part of
        # the definition, distinct from reprinting the named choice "Exchange".
        circular = bool(re.search(rf"\b{re.escape(label)}\b", meaning))
    else:
        circular = _mentions(label, meaning)
    if circular:
        return None
    return QuizDefinition(label, meaning, category, scope, QuizEvidence(excerpt, chunk, context), source_term)


def _first_sentence(text: str) -> str:
    return _SENTENCE_BREAK.split(_normalize(text), maxsplit=1)[0]


def collect_quiz_definitions(chunks: list[dict]) -> list[QuizDefinition]:
    definitions = []
    dataset_scope = None
    dataset_anchor = None
    for chunk in chunks:
        raw = chunk["text"]
        glossary = _GLOSSARY.search(raw)
        if glossary:
            heading = glossary["heading"]
            # A blank paragraph boundary ends the explicit glossary.
            text = re.split(r"\n\s*\n", raw[glossary.end():].lstrip("\n"), maxsplit=1)[0]
            for excerpt in _SENTENCE_BREAK.split(_normalize(text)):
                match = _ENTRY.fullmatch(excerpt)
                if match and (entry := _definition(match, excerpt, chunk, "glossary term", heading, heading + ":")):
                    definitions.append(entry)

        for i, paragraph in enumerate(re.split(r"\n\s*\n", raw)):
            local_heading = _NAMED_HEADING.search(paragraph)
            block = paragraph[local_heading.end():] if local_heading else paragraph
            has_boundary = bool(i or local_heading or chunk["chunk_number"] == 0)
            sentences = _SENTENCE_BREAK.split(_normalize(block))
            for index, excerpt in enumerate(sentences):
                match = _PROSE.fullmatch(excerpt)
                if not match or not (index or has_boundary or match["scope"]):
                    continue
                genus = _GENUS.match(match["meaning"])
                if not genus:
                    # Explicit glossary entries can stand on their declared
                    # role. Free prose also needs a recognizable term category.
                    continue
                scope = match["scope"] or (local_heading["heading"] if local_heading else "")
                context = local_heading["heading"] if local_heading else ""
                if not scope and index:
                    previous = sentences[index - 1]
                    inherited = _LEADING_NAMED_SCOPE.match(previous)
                    if inherited and _mentions(match["term"], previous) and len(previous) <= 240:
                        scope = inherited["scope"]
                        context = previous
                if not scope and chunk["section"] not in ("", "Document"):
                    scope = chunk["section"]
                if entry := _definition(match, excerpt, chunk, genus[1].lower(), scope, context):
                    definitions.append(entry)

        list_header = _LIST_HEADER.search(raw)
        if list_header:
            # Keep the local introduction as the evidence for a named scope.
            intro = _first_sentence(raw[:list_header.start()].split("\n\n")[-1].removeprefix("Experiments\n"))
            model = _LIST_MODEL.search(intro)
            dataset_scope = f"{model[1]} experiments" if model else list_header["heading"]
            count = list_header["count"].lower()
            last_number = int(count) if count.isdecimal() else _LIST_COUNTS[count]
            dataset_anchor = (chunk["filename"], chunk["page"], intro if model else "", chunk["section"], last_number)
        if not dataset_anchor:
            continue
        filename, anchor_page, context, section, last_number = dataset_anchor
        if filename != chunk["filename"] or not anchor_page <= chunk["page"] <= anchor_page + 1 or section != chunk["section"]:
            dataset_anchor = None
            continue
        list_text = raw[list_header.end():] if list_header else raw
        # PDF extraction may wrap the numbered list to the next page. A
        # candidate must still be complete in one indexed chunk.
        markers = list(_NUMBERED.finditer(list_text))
        for index, marker in enumerate(markers):
            if int(marker[1]) > last_number:
                break
            end = markers[index + 1].start() if index + 1 < len(markers) else len(list_text)
            excerpt = _first_sentence(list_text[marker.end():end])
            match = _DATASET.fullmatch(excerpt)
            if not match:
                continue
            label = match["term"]
            footnote = _FOOTNOTE.fullmatch(label)
            if footnote:
                basename = footnote[1]
                if not any(
                    item["filename"] == filename and item["page"] == chunk["page"] and item["section"] == section
                    and re.search(rf"(?m)^[ \t]*{footnote[2]}[ \t]*https?://", item["text"])
                    for item in chunks
                ):
                    continue
                label = basename
            cited_context = f"{context} ({filename}, page {anchor_page})" if context else ""
            if entry := _definition(match, excerpt, chunk, "dataset", dataset_scope, cited_context, label):
                definitions.append(entry)
                if int(marker[1]) == last_number:
                    dataset_anchor = None
                    break
    unique = {}
    for entry in definitions:
        unique.setdefault((entry.term, entry.meaning, entry.group), entry)
    return list(unique.values())


def _content(text: str) -> set[str]:
    return set(_key(text).split()) - _IGNORED


def _similar(first: str, second: str) -> bool:
    a, b = _content(first), _content(second)
    return bool(a and b and len(a & b) / min(len(a), len(b)) >= 0.8)


def _alias(first: str, second: str, paper_text: str) -> bool:
    a, b = _key(first), _key(second)
    if a == b or _mentions(first, second) or _mentions(second, first):
        return True
    # An acronym may be another spelling of the same choice.
    if "".join(word[0] for word in a.split()) == b or "".join(word[0] for word in b.split()) == a:
        return True
    pairs = ((first.casefold(), second.casefold()), (second.casefold(), first.casefold()))
    return any(re.search(
        rf"(?<!\w){re.escape(left)}(?:\s*\(\s*|,?\s+(?:also known as|also called|aka)\s+){re.escape(right)}(?!\w)",
        paper_text,
    ) for left, right in pairs)


def _record_rejection(rejections: list[dict], number: int, definition: QuizDefinition,
                      reason: str, distractors: tuple[str, ...] = ()) -> None:
    if len(rejections) >= MAX_QUIZ_REJECTIONS:
        return
    candidate = {"source_id": number, "correct_answer": definition.term, "distractors": list(distractors)}
    record = quiz_rejection(0, number, candidate, {number: definition.evidence}, reason)
    record["strategy"] = "source_definition"
    rejections.append(record)


def build_source_definition_questions(
    chunks: list[dict], paper_text: str, limit: int, rejections: list[dict],
) -> list[QuizQuestion]:
    if limit <= 0:
        return []
    definitions = collect_quiz_definitions(chunks)
    by_term = defaultdict(set)
    for entry in definitions:
        by_term[_key(entry.term)].add(_key(entry.meaning))
    questions = []
    for number, target in enumerate(definitions, 1):
        if len(by_term[_key(target.term)]) > 1:
            _record_rejection(rejections, number, target, "competing_definitions")
            continue
        if any(
            other.evidence.chunk["filename"] == target.evidence.chunk["filename"]
            and _key(other.term) != _key(target.term)
            and (_alias(target.term, other.term, paper_text) or (
                other.category == target.category and _similar(target.meaning, other.meaning)
            ))
            for other in definitions
        ):
            _record_rejection(rejections, number, target, "ambiguous_definition_label")
            continue
        term_start = target.evidence.text.find(target.source_term)
        span = term_start, term_start + len(target.source_term)
        eligible = {}
        for other in definitions:
            if (
                other is target or target.group != other.group
                or len(by_term[_key(other.term)]) > 1
                or _alias(target.term, other.term, paper_text)
                or _similar(target.meaning, other.meaning)
                or quiz_distractor_rejection(
                    other.term, other.term, target.evidence.text, span, "", paper_text,
                )
            ):
                continue
            if _mentions(other.term, target.scope):
                continue
            eligible.setdefault(_key(other.term), other)
        for alternatives in combinations(list(eligible.values())[:12], 3):
            if any(
                _alias(a.term, b.term, paper_text) or _similar(a.meaning, b.meaning)
                for a, b in combinations(alternatives, 2)
            ):
                continue
            if _mentions(target.term, target.scope):
                continue
            choices = [entry.term for entry in alternatives]
            options, _, reason = quiz_choice_terms([target.term, *choices], target.term)
            if reason:
                continue
            category = "term" if target.category == "glossary term" else target.category
            scope = f" {target.scope}" if target.scope.startswith(("For ", "In ")) else (
                f" in {target.scope}" if target.scope else " in this paper"
            )
            questions.append(assemble_quiz_question(
                f"Which {category}{scope} matches this description?", target.meaning,
                options, target.term, target.evidence,
            ))
            break
        else:
            _record_rejection(rejections, number, target, "insufficient_verified_definition_choices")
        if len(questions) >= limit:
            break
    return questions
