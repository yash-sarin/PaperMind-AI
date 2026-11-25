import json
import logging
import math
import re
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, gettempdir

from app.services.quiz_service import QuizEvidence, quiz_candidate_shape, quiz_source_number


logger = logging.getLogger("app.quiz")
MAX_QUIZ_REJECTIONS = 24
_MAX_TEXT = 160
_SENSITIVE = re.compile(
    r"\b(?:bearer|authorization|passwords?|credentials?|private[ _-]?key|"
    r"api[ _-]?keys?|access[ _-]?tokens?|client[ _-]?secret)\b|"
    r"https?://|\b[^\s@]+@[^\s@]+\.[^\s@]+\b|"
    r"\b(?:sk-|gh[pousr]_|xox[baprs]-|AIza|AKIA|eyJ)|[A-Za-z0-9_+/=-]{32,}",
    re.IGNORECASE,
)
_RAW_FIELDS = ("correct_answer", "answer", "options", "distractors")


def _bounded_value(value: object) -> dict:
    field = {"type": type(value).__name__}
    if isinstance(value, str):
        sensitive = _SENSITIVE.search(value)
        field["value"] = "[redacted]" if sensitive else value[:_MAX_TEXT]
        field["truncated"] = not sensitive and len(value) > _MAX_TEXT
    elif (
        value is None or type(value) is bool
        or (type(value) is int and abs(value) < 10**18)
        or (type(value) is float and math.isfinite(value))
    ):
        field["value"] = value
    return field


def quiz_rejection(
    batch_number: int, candidate_number: int, candidate: object,
    sources: dict[int, QuizEvidence], reason: str,
) -> dict:
    fields = candidate if isinstance(candidate, dict) else {}
    source_id = quiz_source_number(fields.get("source_id"))
    source = sources.get(source_id) if source_id is not None else None
    raw = {}
    for key in _RAW_FIELDS:
        if key not in fields:
            continue
        value = fields[key]
        raw[key] = _bounded_value(value)
        if isinstance(value, list):
            raw[key]["items"] = [_bounded_value(item) for item in value[:4]]
            raw[key]["truncated"] = len(value) > 4
    return {
        "batch": batch_number,
        "candidate": candidate_number,
        "reason": reason,
        "shape": quiz_candidate_shape(candidate),
        "source_id": _bounded_value(fields.get("source_id")) if "source_id" in fields else None,
        "selected_page": source.chunk["page"] if source else None,
        "selected_chunk": source.chunk["chunk_number"] if source else None,
        "raw_choices": raw,
    }


def save_quiz_rejections(rejections: list[dict]) -> None:
    if not rejections:
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        directory = Path(gettempdir()) / "papermind-direct-api-verification"
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory,
            prefix=f"quiz-candidate-rejections-{stamp}-", suffix=".json", delete=False,
        ) as artifact:
            json.dump({"rejections": rejections[:MAX_QUIZ_REJECTIONS]}, artifact, indent=2)
        logger.info("Quiz rejection artifact=%s", Path(artifact.name).name)
    except OSError as error:
        logger.warning("Quiz rejection artifact could not be saved error_type=%s", type(error).__name__)
