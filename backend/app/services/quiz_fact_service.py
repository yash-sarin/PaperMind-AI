import re
from collections.abc import Callable
from decimal import Decimal, ROUND_HALF_UP

from app.schemas.quiz import QuizQuestion
from app.services.quiz_diagnostics import MAX_QUIZ_REJECTIONS, quiz_rejection
from app.services.quiz_service import (
    QuizEvidence,
    build_quiz_question,
    collect_quiz_evidence,
    quiz_distractor_rejection,
    quiz_numeric_completions,
)


# Match a single stated value in a recognizable factual role. Lists, citation
# numbers, figure labels, arbitrary tokens and approximate values are not slots.
_SCALAR = r"[+−-]?\d{1,9}(?:\.\d{1,4})?(?![\w/–−-]|\.\w|,\s*\d|\s+(?:and|or|to)\s+\d)"
_FACT = re.compile(
    r"\b(?:(?:prediction|sequence|input|window) length (?:is greater than|exceeds)\s+"
    rf"(?P<threshold>{_SCALAR})(?=\s+(?:points?|samples?|tokens?|time steps?)\b)|"
    r"(?:total number of epochs|sample size|batch size|number of (?:runs|trials|participants)|standard deviation|"
    r"dimension of [\w’' -]{1,70}?output) (?:is set (?:as|to|at)|is|was)\s+"
    rf"(?P<setting>{_SCALAR})(?=\s|[.,;)!]|$))",
    re.I,
)
_WRAPPED_WORD = re.compile(r"\b(\w+)-\s+([a-z]{2,})\b", re.I)
_BROKEN_PROSE = re.compile(r"[<>±≈≤≥]|\.{3}|\ufffd")
_RANGE_TAIL = re.compile(r"^\s*(?:(?:points?|samples?|tokens?|time steps?)\s+)?(?:and|or|to)\s+\d", re.I)
_RATIOS = tuple(map(Decimal, ("0.5", "0.75", "1.25", "1.5", "2", "0.25")))


def _numeric_alternatives(answer: str) -> list[str]:
    """Generate comparison values in the same precision and sign as the source."""
    value = Decimal(answer.replace("−", "-"))
    quantum = Decimal(1).scaleb(value.as_tuple().exponent)
    candidates = [
        (value * ratio).quantize(quantum, rounding=ROUND_HALF_UP)
        for ratio in _RATIOS
    ]
    toward_nonzero = -1 if value < 0 else 1
    candidates.extend(value + toward_nonzero * quantum * offset for offset in (1, 2, 3, 4))
    return [
        format(candidate, "f").replace("-", "−") if "−" in answer else format(candidate, "f")
        for candidate in dict.fromkeys(candidates)
        if candidate != value and (value == 0 or candidate * value > 0)
    ]


def _readable_scope(scope: str, paper_text: str) -> str:
    def unwrap(match: re.Match) -> str:
        left, right = match.groups()
        joined = re.escape((left + right).lower())
        hyphenated = re.escape(f"{left}-{right}".lower())
        if re.search(rf"\b{joined}\b", paper_text) and not re.search(rf"\b{hyphenated}\b", paper_text):
            return left + right
        return match[0]

    return _WRAPPED_WORD.sub(unwrap, scope)


def build_source_fact_questions(
    chunks: list[dict], paper_text: str, limit: int, rejections: list[dict],
    *, on_verified_fact: Callable[[QuizQuestion, QuizEvidence], None] | None = None,
) -> list[QuizQuestion]:
    """Extract the answer first, verify alternatives, then assemble Quiz choices."""
    available = collect_quiz_evidence(chunks)
    questions = []
    seen = set()
    for source_id, evidence in available.items():
        fact = _FACT.search(evidence.text)
        if fact is None or _WRAPPED_WORD.search(evidence.text) or _BROKEN_PROSE.search(evidence.text):
            continue
        slot = "threshold" if fact["threshold"] is not None else "setting"
        answer = fact[slot]
        identity = (evidence.context.casefold(), evidence.text.casefold())
        if identity in seen:
            continue
        seen.add(identity)
        span = fact.span(slot)
        start, end = span
        if _RANGE_TAIL.match(evidence.text[end:]):
            continue
        scope = f"{evidence.context} " if evidence.context else ""
        readable_scope = _readable_scope(evidence.context, paper_text)
        supported = quiz_numeric_completions(scope + evidence.text[:start], evidence.text[end:], paper_text)

        distractors = []
        candidate = {"source_id": source_id, "correct_answer": answer, "distractors": distractors}
        reason = "unresolved_numeric_fact"
        if supported == {Decimal(answer.replace("−", "-"))} and not _WRAPPED_WORD.search(readable_scope):
            for alternative in _numeric_alternatives(answer):
                if not quiz_distractor_rejection(
                    alternative, alternative, evidence.text, span, evidence.context, paper_text,
                ):
                    distractors.append(alternative)
                if len(distractors) == 3:
                    break
            reason = "not_enough_verified_alternatives"
            if len(distractors) == 3:
                reasons = []
                question = build_quiz_question(
                    candidate, chunks, available, paper_text=paper_text,
                    require_model_shape=True, on_reject=reasons.append,
                )
                if question is not None:
                    if readable_scope != evidence.context:
                        question = question.model_copy(update={
                            "question": _readable_scope(question.question, paper_text),
                            "explanation": question.explanation.replace(evidence.context, readable_scope, 1),
                        })
                    questions.append(question)
                    if on_verified_fact is not None:
                        on_verified_fact(question, evidence)
                    if len(questions) >= limit:
                        break
                    continue
                reason = reasons[0]
        if len(rejections) < MAX_QUIZ_REJECTIONS:
            record = quiz_rejection(0, source_id, candidate, available, reason)
            record["strategy"] = "source_fact"
            rejections.append(record)
    return questions
