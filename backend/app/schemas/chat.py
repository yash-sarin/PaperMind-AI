from pydantic import BaseModel, Field

from app.schemas.flashcards import Flashcard

class FlashcardsResponse(BaseModel):

    flashcards: list[Flashcard]


class Source(BaseModel):

    filename: str

    page: int | None = None

    section: str | None = None

    chunk_number: int

    preview: str | None = None

    score: float


class ChatMessage(BaseModel):

    role: str = Field(
        description="user or assistant"
    )

    content: str


class ChatRequest(BaseModel):

    question: str

    limit: int = 3

    history: list[ChatMessage] = Field(
        default_factory=list
    )
    filename: str | None = None

    filenames: list[str] = Field(
        default_factory=list
    )


class ChatResponse(BaseModel):

    answer: str

    sources: list[Source]

    suggested_questions: list[str] = []