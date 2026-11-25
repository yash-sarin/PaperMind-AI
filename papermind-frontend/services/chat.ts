import api, { getApiUrl } from "./api";

import {
    ChatRequest,
    ChatResponse,
    FlashcardsResponse,
    QuizResponse,
} from "@/types/chat";

import { Source } from "@/types/source";

/* ------------------------------------------
   Chat
------------------------------------------- */

export async function askQuestion(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/chat",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Summary
------------------------------------------- */

export async function generateSummary(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/summary",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Compare Papers
------------------------------------------- */

export async function comparePapers(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/compare",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Multi PDF Chat
------------------------------------------- */

export async function multiPdfChat(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/multi-chat",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Notebook
------------------------------------------- */

export async function generateNotebook(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/notebook",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Flashcards
------------------------------------------- */

export async function generateFlashcards(
    request: ChatRequest
): Promise<FlashcardsResponse> {

    const response = await api.post(
        "/flashcards",
        request
    );

    return response.data;

}

/* ------------------------------------------
   Quiz
------------------------------------------- */

export async function generateQuiz(
    request: ChatRequest
): Promise<QuizResponse> {

    const response = await api.post(
        "/quiz",
        request
    );

    return response.data;
}

/* ------------------------------------------
Review Paper
------------------------------------------- */

export async function reviewPaper(
    request: ChatRequest
): Promise<ChatResponse> {

    const response = await api.post(
        "/review",
        request
    );

    return response.data;
}

/* ------------------------------------------
   Streaming Chat
------------------------------------------- */

interface StreamEvent {

    token?: string;

    done?: boolean;

    sources?: unknown;

}

function parseStreamEvent(
    event: string
): StreamEvent | null {

    try {

        return JSON.parse(

            event
                .replace(
                    "data:",
                    ""
                )
                .trim()

        ) as StreamEvent;

    } catch {

        return null;

    }

}

export interface StreamQuestionOptions {

    /**
     * Optional abort signal. When aborted, the underlying fetch/read is
     * cancelled and the error propagates to the caller.
     */
    signal?: AbortSignal;

}

export async function streamQuestion(

    request: ChatRequest,

    onToken: (text: string) => void,

    onComplete: (
        sources: Source[]
    ) => void,

    options?: StreamQuestionOptions,

) {

    // Derive the stream URL from the shared API origin helper.
    const streamUrl =
        `${getApiUrl().replace(/\/+$/, "")}/chat/stream`;

    const response = await fetch(

        streamUrl,

        {

            method: "POST",

            headers: {

                "Content-Type":
                    "application/json",

            },

            body: JSON.stringify(
                request
            ),

            signal: options?.signal,

        }

    );

    if (!response.ok) {

        // Preserve the FastAPI error detail when available.
        let detail: string | null = null;

        try {

            const data = await response.json();

            if (typeof data?.detail === "string") {

                detail = data.detail;

            }

        } catch {

            // The error body is not JSON; use the generic message below.

        }

        throw new Error(
            detail ?? "Streaming request failed."
        );

    }

    const reader =
        response.body?.getReader();

    if (!reader) {

        throw new Error(
            "No response body."
        );

    }

    const decoder =
        new TextDecoder();

    let buffer = "";

    let pendingText = "";

    let completed = false;

    let flushTimer:
        ReturnType<typeof setInterval> | null = null;

    const flush = () => {

        if (!pendingText) return;

        onToken(
            pendingText
        );

        pendingText = "";

    };

    flushTimer = setInterval(

        flush,

        35

    );

    try {

        while (true) {

            let result: ReadableStreamReadResult<Uint8Array>;

            try {

                result = await reader.read();

            } catch (error) {

                // Let the caller handle cancellation without showing a
                // generation failure; normalize other read failures.
                if (options?.signal?.aborted) {

                    throw error;

                }

                throw new Error(
                    "The response stream was interrupted. Please try again."
                );

            }

            const {

                done,

                value,

            } = result;

            if (done) {

                break;

            }

            buffer += decoder.decode(

                value,

                {

                    stream: true,

                }

            );

            // Normalize CRLF transport newlines before splitting events.
            const events =
                buffer
                    .replace("\r\n", "\n")
                    .split("\n\n");

            buffer =
                events.pop() ?? "";

            for (const event of events) {

                if (
                    !event.startsWith(
                        "data:"
                    )
                ) {

                    continue;

                }

                const payload =
                    parseStreamEvent(event);

                if (!payload) {

                    continue;

                }

                if (payload.token) {

                    pendingText +=
                        payload.token;

                }

                if (payload.done) {

                    flush();

                    completed = true;

                    const sources: Source[] =
                        Array.isArray(payload.sources)
                            ? (payload.sources as Source[])
                            : [];

                    onComplete(
                        sources
                    );

                    break;

                }

            }

            if (completed) {

                break;

            }

        }

        if (!completed) {

            // The server closed the stream without the final `done` event.
            // Deliver any remaining tokens, then surface an interruption.
            flush();

            throw new Error(
                "The response stream ended before completion. Please try again."
            );

        }

    } finally {

        // Always stop the flush timer so no work continues after the
        // stream ends, errors, or is aborted.
        if (flushTimer) {

            clearInterval(
                flushTimer
            );

            flushTimer = null;

        }

    }

}
