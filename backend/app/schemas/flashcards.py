from pydantic import BaseModel


class FlashcardSource(BaseModel):
    filename: str
    page: int
    chunk_number: int
    excerpt: str


class Flashcard(BaseModel):

    question: str

    answer: str
    sources: list[FlashcardSource] | None = None


class FlashcardsResponse(BaseModel):

    flashcards: list[Flashcard]
