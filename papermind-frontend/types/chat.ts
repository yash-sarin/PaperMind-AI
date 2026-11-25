import { Source } from "./source";

export interface ChatMessage {

    role: "user" | "assistant";

    content: string;

}

export interface ChatRequest {

    question: string;

    limit: number;

    history?: ChatMessage[];

    filename?: string;

    filenames?: string[];

}

export interface ChatResponse {

    answer: string;

    sources: Source[];

    suggested_questions: string[];

}

export interface FlashcardSource {
    filename: string;
    page: number;
    chunk_number: number;
    excerpt: string;
}

export interface Flashcard {

    question: string;

    answer: string;
    sources?: FlashcardSource[] | null;

}

export interface FlashcardsResponse {

    flashcards: Flashcard[];

}

export interface QuizQuestion {
    question: string;
    options: string[];
    answer: number;
    correct_answer?: string;
    explanation: string;
}

export interface QuizResponse {
    questions: QuizQuestion[];
}
