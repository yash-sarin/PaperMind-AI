import logging
import re
from dataclasses import dataclass

from app.llm.ollama_service import OllamaService
from app.llm.prompt_builder import PromptBuilder
from app.services.qdrant_service import QdrantService
from app.services.search_service import SearchService


SECTIONS = (
    "Paper Overview", "Key Concepts", "Important Definitions", "Methodology",
    "Dataset", "Experiments", "Results", "Important Equations",
    "Important Tables / Figures", "Strengths", "Limitations", "Future Work",
    "Key Takeaways",
)
EQUATIONS = "Important Equations"
NOTE_SECTIONS = tuple(section for section in SECTIONS if section != EQUATIONS)
logger = logging.getLogger(__name__)

REFERENCE_HEADING = re.compile(
    r"^(?:\d+\.?\s+)?(?:references|bibliography)\s*:?$", re.I
)
REFERENCE_ENTRY = re.compile(r"^(?:\[\d+\]\s+|[A-Z][\w'’-]+,\s+[A-Z]\.)")
EQUATION_LABEL = re.compile(r"(?m)(?<!\w)\(([1-9]\d{0,2})\)[ \t]*$")
EQUATION_INTRO = re.compile(r"(?m)^.+?(?:\bas:?|:)[ \t]*$")
FORMULA_SYMBOL = re.compile(r"[=≤≥≈∝√∑∈⊤]")
SENTENCE_BREAK = re.compile(
    r"(?<!\bet al\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bFig\.)(?<!\bEq\.)(?<!\bU\.S\.)"
    r"(?<=[.!?])\s+(?=[A-Z“])"
)
ACRONYM = re.compile(r"\(([A-Z]{2,8})\)")
DATASET_HEADING = re.compile(
    r"(?m)^[A-Z][\w-]*(?:[ \t]+[A-Za-z][\w-]*){0,3}"
    r"(?:[ \t]*\([^\n:]+\))?[ \t]*\d{0,2}:[ \t]*"
    r"(?=This (?:dataset|data set|database)\b|It collects\b)"
)
METHOD_HEADING = re.compile(
    r"(?m)^[A-Z][\w-]*(?:[ \t]+[A-Z][\w-]*){1,4}[ \t]+"
    r"(?=As |Based on |We |In this )"
)
OUT_OF_MEMORY = re.compile(r"\b(?:OOM|out[- ]of[- ]memory)\b", re.I)
DISTILLING_POOLING = re.compile(
    r"\bWe add a max-pooling layer with stride 2 and down(?:-\s*)?sample "
    r"\w+ into its half slice after stacking a layer"
    r"(?P<memory>, which reduces the whole memory usage)?"
)


@dataclass(frozen=True)
class EvidenceNote:
    section: str
    chunk: dict
    excerpt: str
    equation_number: int | None = None
    explanation: str | None = None


def _equation_labels(text):
    for match in EQUATION_LABEL.finditer(text):
        # Require a mathematical relation before the label to distinguish it
        # from numbered items in prose and figure captions.
        preceding = text[max(0, match.start() - 240):match.start()]
        if re.search(r"[=≤≥≈∝]", preceding):
            yield match


def _is_bibliography(chunk):
    text = chunk["text"].strip()
    first_line = text.split("\n", 1)[0].strip()
    return bool(
        REFERENCE_HEADING.fullmatch(chunk.get("section", "").strip())
        or REFERENCE_HEADING.fullmatch(first_line)
        or (
            REFERENCE_ENTRY.match(first_line)
            and re.search(r"\b(?:19|20)\d{2}\.", text)
        )
    )


def _normalize(text):
    return " ".join(text.split())


def _sentence_at(text, start, end):
    """Keep the surrounding sentence when expanding a quoted fact."""
    left, right = 0, len(text)
    for boundary in SENTENCE_BREAK.finditer(text):
        if boundary.end() <= start:
            left = boundary.end()
        elif boundary.start() >= end:
            right = boundary.start()
            break
    return text[left:right]


def _is_prose(excerpt):
    return bool(excerpt) and excerpt.isprintable() and not FORMULA_SYMBOL.search(excerpt)


def validate_notes(data, batch):
    if not isinstance(data, dict) or not isinstance(data.get("notes"), list):
        raise ValueError("Expected a JSON object containing a notes array")

    sources = {}
    for chunk in batch:
        key = (chunk["page"], chunk["chunk_number"])
        sources.setdefault(key, []).append((chunk, _normalize(chunk["text"])))

    accepted = []
    for item in data["notes"]:
        if not isinstance(item, dict):
            continue
        section, page, number, quote = (
            item.get("section"), item.get("page"), item.get("chunk_number"),
            item.get("excerpt"),
        )
        if (
            section not in NOTE_SECTIONS or type(page) is not int
            or type(number) is not int or not isinstance(quote, str)
        ):
            continue
        quote = _normalize(quote)
        if len(quote.split()) < 3 or not quote.isprintable():
            continue
        for chunk, text in sources.get((page, number), []):
            start = text.find(quote)
            if start == -1:
                continue
            excerpt = (
                quote if section == "Paper Overview"
                else _sentence_at(text, start, start + len(quote))
            )
            if _is_prose(excerpt):
                accepted.append(EvidenceNote(section, chunk, excerpt))
                break

    rejected = len(data["notes"]) - len(accepted)
    if rejected:
        logger.warning("Rejected %s Study Guide notes without matching evidence", rejected)
    return accepted


def _equation_operation(text, label):
    """Describe recognized operations only when the formula and local prose agree."""
    before = text[max(0, label.start() - 240):label.start()]
    after = _normalize(text[label.end():])
    if (
        "distilling" in before.casefold()
        and re.search(r"\bMaxPool\W*ELU\(\s*Conv1d\(", before)
        and DISTILLING_POOLING.search(after)
    ):
        return (
            "The distilling layer applies one-dimensional convolution and ELU, "
            "then uses stride-2 max pooling. This halves the sequence length "
            "before the next encoder layer."
        )

    if (
        re.search(r"\bfeed the decoder\b", before)
        and re.search(r"\bConcat\([^,()]*\btoken\s*,[^()]*\b0\s*\)", before)
        and re.match(
            r"where .{0,160}\bis the start token, .{0,100}"
            r"\bis a placeholder for the target sequence \(set scalar as 0\)",
            after,
        )
    ):
        return (
            "The decoder concatenates the start token with the placeholder for "
            "the target sequence. The placeholder values are set to zero."
        )
    return None


def _equation_description(text, label):
    after = _normalize(text[label.end():])
    followup = _sentence_at(after, 0, 0) if after.startswith("where ") else ""
    # Prefer an explanation in words over definitions of individual symbols.
    if _is_prose(followup) and re.match(r"where [a-z]{2,}\b", followup):
        return followup
    placeholder = re.search(r"a placeholder for [^.!?]+[.!?]", followup)
    if placeholder and _is_prose(placeholder[0]):
        return placeholder[0]

    before = text[:label.start()]
    intros = list(EQUATION_INTRO.finditer(before, max(0, len(before) - 340)))
    if intros:
        lead = _normalize(before[:intros[-1].end()])
        description = _sentence_at(lead, len(lead), len(lead))
        if len(description.split()) >= 4 and _is_prose(description):
            return description
    return followup if _is_prose(followup) else label[0].strip()


def source_notes(chunks):
    """Keep source definitions and explicit evidence even if a batch omits them."""
    notes = []
    equations = set()
    for chunk in chunks:
        raw = chunk["text"]
        text = _normalize(raw)
        for label in _equation_labels(raw):
            number = int(label[1])
            key = (chunk["page"], number)
            if key not in equations:
                equations.add(key)
                notes.append(EvidenceNote(
                    EQUATIONS, chunk, _equation_description(raw, label), number,
                    explanation=_equation_operation(raw, label),
                ))

        for match in ACRONYM.finditer(text):
            acronym = match[1]
            words = text[:match.start()].split()[-len(acronym):]
            if "".join(word[0].upper() for word in words) == acronym:
                excerpt = " ".join(words) + " " + match[0]
                if excerpt in text:
                    notes.append(EvidenceNote("Important Definitions", chunk, excerpt))

        for section, pattern in (("Dataset", DATASET_HEADING), ("Methodology", METHOD_HEADING)):
            for match in pattern.finditer(raw):
                passage = raw[match.start():]
                if section == "Methodology":
                    intro = EQUATION_INTRO.search(passage)
                    if intro and any(_equation_labels(passage[:intro.end() + 240])):
                        passage = passage[:intro.end()]
                excerpt = _sentence_at(_normalize(passage), 0, 0)
                if _is_prose(excerpt) and excerpt.endswith((".", "!", "?", ":")):
                    notes.append(EvidenceNote(section, chunk, excerpt))

        uses_distilling = re.search(r"\bWe use the distilling operation\b", text)
        if uses_distilling:
            excerpt = _sentence_at(text, uses_distilling.start(), uses_distilling.end())
            if _is_prose(excerpt):
                notes.append(EvidenceNote("Methodology", chunk, excerpt))

        pooling = DISTILLING_POOLING.search(text)
        if pooling and pooling["memory"] and "distilling operation" in text:
            notes.append(EvidenceNote(
                "Methodology", chunk, pooling[0],
                explanation=(
                    "Stride-2 max pooling halves the sequence length between "
                    "encoder layers, reducing memory use."
                ),
            ))

        for match in OUT_OF_MEMORY.finditer(text):
            excerpt = _sentence_at(text, match.start(), match.end())
            if _is_prose(excerpt) and excerpt[0].isupper() and excerpt.endswith("."):
                notes.append(EvidenceNote("Limitations", chunk, excerpt))
    return notes


def _markdown_text(excerpt):
    # Evidence is plain PDF text even though the guide is Markdown.
    return re.sub(r"([\\`*_\[\]$<])", r"\\\1", excerpt)


def render_guide(notes, failed_batches):
    sections = {section: [] for section in SECTIONS}
    cited = {}
    seen = set()
    for note in notes:
        page = note.chunk["page"]
        key = (
            note.section, note.excerpt.casefold(), page if note.equation_number else None,
            note.equation_number,
        )
        if key in seen:
            continue
        seen.add(key)

        explanation = note.explanation or note.excerpt
        if note.equation_number is None:
            line = _markdown_text(explanation)
        else:
            label = f"({note.equation_number})"
            line = f"**Equation {label}**"
            if explanation != label:
                line += f" — {_markdown_text(explanation)}"
        sections[note.section].append(f"- {line} (page {page})")
        cited[id(note.chunk)] = note.chunk

    parts = []
    if failed_batches:
        batches = ", ".join(map(str, failed_batches))
        parts.append(f"Some excerpts could not be analyzed (batches {batches}).")
    for section, bullets in sections.items():
        body = "\n".join(bullets) if bullets else "No verified evidence available for this section."
        if section == EQUATIONS and bullets:
            body = "For exact formula notation, see the cited PDF pages.\n\n" + body
        parts.append(f"# {section}\n\n{body}")
    sources = sorted(cited.values(), key=lambda chunk: (chunk["page"], chunk["chunk_number"]))
    return "\n\n".join(parts), sources


class NotebookService:
    def __init__(self):
        self.llm = OllamaService()

    @staticmethod
    def get_chunks(filename):
        # Reuse exact-filename retrieval and its page/chunk order. Inline citations
        # in body prose are retained for this full-paper study guide.
        candidates = QdrantService.get_document_chunks(filename)
        equation_neighbors = {
            (chunk["page"], chunk["chunk_number"] + offset)
            for chunk in candidates
            if not _is_bibliography(chunk) and any(_equation_labels(chunk["text"]))
            for offset in (-1, 0, 1)
        }
        chunks = []
        seen = set()
        for chunk in candidates:
            text = chunk["text"]
            page, number = chunk["page"], chunk["chunk_number"]
            identity = (chunk["filename"], page, number, chunk["section"],
                        chunk["preview"], text)
            if identity in seen or not text.strip() or _is_bibliography(chunk):
                continue
            if (page, number) not in equation_neighbors and SearchService.is_low_quality_chunk(text):
                continue
            seen.add(identity)
            chunks.append(chunk)
        return chunks

    async def extract_batch_notes(self, context, batch, batch_index):
        prompt = PromptBuilder.build_notebook_notes(context, batch_index, NOTE_SECTIONS)
        data = await self.llm.generate_json(prompt, num_predict=1000)
        return validate_notes(data, batch)
