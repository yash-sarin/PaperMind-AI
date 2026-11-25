from pydantic import BaseModel


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    answer: int
    correct_answer: str
    explanation: str


class QuizResponse(BaseModel):
    questions: list[QuizQuestion]