from app.schemas.flashcards import Flashcard, FlashcardSource
from app.schemas.quiz import QuizQuestion
from app.services.flashcard_validation_service import _citation_text, is_usable_flashcard_candidate
from app.services.quiz_fact_service import build_source_fact_questions
from app.services.quiz_service import QuizEvidence, quiz_paper_text


def build_indexed_fact_flashcards(chunks: list[dict], limit: int) -> list[Flashcard]:
    """Use verified source facts to supplement model cards short of usable citations."""
    cards = []

    def retain_fact(question: QuizQuestion, evidence: QuizEvidence) -> None:
        chunk = evidence.chunk
        filename, page, number = chunk.get("filename"), chunk.get("page"), chunk.get("chunk_number")
        if not filename or type(page) is not int or page < 1 or type(number) is not int or number < 0:
            return
        excerpt = _citation_text(f"{evidence.context} {evidence.text}")
        if excerpt not in _citation_text(chunk["text"]):
            return
        # The verified fact builder already preserved the exact answer and scope.
        statement = question.question.split("\n\n", 1)[1]
        card = {"question": f"Complete the statement from the paper.\n\n{statement}",
                "answer": question.correct_answer}
        if is_usable_flashcard_candidate(card, [chunk]):
            cards.append(Flashcard(**card, sources=[FlashcardSource(
                filename=filename, page=page, chunk_number=number, excerpt=excerpt,
            )]))

    build_source_fact_questions(chunks, quiz_paper_text(chunks), limit, [], on_verified_fact=retain_fact)
    return cards
