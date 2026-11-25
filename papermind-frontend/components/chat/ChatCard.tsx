"use client";

import {
    useEffect,
    useRef,
    useState,
} from "react";

import { toast } from "react-hot-toast";

import ChatInput from "./ChatInput";
import ChatMessage from "./ChatMessage";
import { type AIMode, isAvailableMode } from "./AIModeMenu";

import Card from "@/components/ui/Card";

import {
    comparePapers,
    generateNotebook,
    generateSummary,
    multiPdfChat,
    generateFlashcards,
    generateQuiz,
    streamQuestion,
    reviewPaper,
} from "@/services/chat";

import type {
    ChatMessage as HistoryMessage,
    ChatRequest,
    ChatResponse,
    FlashcardsResponse,
    QuizResponse,
} from "@/types/chat";

import { DocumentInfo } from "@/types/document";
import {
    Source,
    SourcePaperResolver,
} from "@/types/source";

import {
    Conversation,
    WorkspaceStorage,
} from "@/utils/workspace";

interface Props {

    document: DocumentInfo | null;

    papers: DocumentInfo[];

    mode: AIMode;

    setMode: (mode: AIMode) => void;

    onSelectPaper: (filepath: string, page: number) => void;

}

const CHAT_LIMIT = 8;

const OTHER_LIMIT = 100;

type ChatModeResponse =
    | ChatResponse
    | FlashcardsResponse
    | QuizResponse;

/**
 * Modes that intentionally generate a default prompt from an empty
 * composer. These modes may submit empty input; every other mode
 * requires a typed question.
 */
const MODE_DEFAULT_PROMPTS: Partial<Record<AIMode, string>> = {
    summary: "Generate a complete paper summary",
    notebook: "Generate comprehensive notebook notes for the uploaded paper.",
    review: "Review this research paper.",
    flashcards: "Generate study flashcards.",
    quiz: "Generate a quiz from this paper.",
};

function getErrorMessage(error: unknown): string {

    if (!navigator.onLine) {
        return "🌐 No internet connection.";
    }

    if (error instanceof Error) {
        return error.message;
    }

    return "❌ Notebook generation failed.";
}

export default function ChatCard({

    document,

    papers,

    mode,

    setMode,

    onSelectPaper,

}: Props) {

    const [question, setQuestion] =
        useState("");

    const [loading, setLoading] =
        useState(false);

    const [messages, setMessages] =
        useState<Conversation[]>([]);

    const [activeError, setActiveError] =
        useState<string | null>(null);

    // Multi-paper selections (filepaths) for Compare and Multi-Chat,
    // persisted through the Phase-1 workspace APIs on every toggle.
    const [selectedCompare, setSelectedCompare] =
        useState<string[]>([]);

    const [selectedMulti, setSelectedMulti] =
        useState<string[]>([]);

    // Session-once defaults: seed an empty persisted selection the first
    // time a multi-paper mode is entered.
    const compareDefaultedRef =
        useRef(false);

    const multiDefaultedRef =
        useRef(false);

    // Per-request abort controller; never reused across requests.
    const abortRef =
        useRef<AbortController | null>(null);

    // Set once the persisted workspace has been applied after mount.
    const hydratedRef =
        useRef(false);

    const bottomRef =
        useRef<HTMLDivElement>(null);

    const paperKey =
        WorkspaceStorage.getPaperKey(
            document
        );

    // Resolve a source filename back to the paper registry's filepath
    // identity. The resolver closes over the existing papers array (the
    // single source of truth) and supports any number of papers.
    const resolvePaper: SourcePaperResolver = (
        filename
    ) =>

        papers.find(
            (paper) =>
                paper.filename === filename
        )?.filepath;

    /*
    ---------------------------------------
    Restore Workspace
    ---------------------------------------
    */

    useEffect(() => {

        const workspace =
            WorkspaceStorage.load();

        const timer = setTimeout(() => {

            hydratedRef.current = true;

            setMessages(

                workspace.chats[
                    paperKey
                ] ?? []

            );

            const restoredMode = workspace.modes[paperKey];
            setMode(isAvailableMode(restoredMode) ? restoredMode : "chat");

        }, 0);

        return () => clearTimeout(timer);

    }, [

        paperKey,

        setMode,

    ]);

    useEffect(() => {

        // Switching papers cancels any in-flight request so its tokens can
        // never land in another paper's conversation. Loading/error state
        // is reset by the request catch path (or by the next request).
        if (abortRef.current) {

            abortRef.current.abort();

            abortRef.current = null;

        }

    }, [

        paperKey,

    ]);

    /**
     * Keep multi-paper selections reconciled with the living papers
     * registry (deletions / uploads). Deferred with a timer so the
     * setState calls are not flagged as set-state-in-effect (matches the
     * existing ChatCard restore-effect pattern).
     */
    useEffect(() => {

        const timer = setTimeout(() => {

            const validFilepaths = new Set(
                papers.map(
                    (paper) => paper.filepath
                )
            );

            setSelectedCompare((previous) =>
                previous.filter(
                    (filepath) =>
                        validFilepaths.has(filepath)
                )
            );

            setSelectedMulti((previous) =>
                previous.filter(
                    (filepath) =>
                        validFilepaths.has(filepath)
                )
            );

        }, 0);

        return () => {

            clearTimeout(timer);

        };

    }, [papers]);

    /**
     * Session-once sensible defaults when a multi-paper mode is first
     * entered with no persisted selection. Compare defaults to the full
     * visible library (backward compatible with the previous behavior),
     * Multi-Chat defaults to the active paper only. Deferred with a timer
     * for the same lint reason as above.
     */
    useEffect(() => {

        const timer = setTimeout(() => {

            if (
                mode === "compare" &&
                !compareDefaultedRef.current
            ) {

                compareDefaultedRef.current = true;

                const stored =
                    WorkspaceStorage
                        .getSelectedPapers("compare")
                        .filter(
                            (filepath) =>
                                papers.some(
                                    (paper) =>
                                        paper.filepath ===
                                        filepath
                                )
                        );

                setSelectedCompare(
                    stored.length > 0
                        ? stored
                        : papers.map(
                            (paper) => paper.filepath
                        )
                );

            }

            if (
                mode === "multi" &&
                !multiDefaultedRef.current
            ) {

                multiDefaultedRef.current = true;

                const stored =
                    WorkspaceStorage
                        .getSelectedPapers("multi")
                        .filter(
                            (filepath) =>
                                papers.some(
                                    (paper) =>
                                        paper.filepath ===
                                        filepath
                                )
                        );

                setSelectedMulti(
                    stored.length > 0
                        ? stored
                        : document
                            ? [document.filepath]
                            : []
                );

            }

        }, 0);

        return () => {

            clearTimeout(timer);

        };

    }, [mode, papers, document]);
    

    /*
    ---------------------------------------
    Save Chat
    ---------------------------------------
    */

    useEffect(() => {

        // Do not persist before the persisted workspace has been applied
        // on mount (a fresh mount must never clobber stored chats with an
        // empty initial state).
        if (!hydratedRef.current) return;

        // Never write localStorage per streaming token: partial tokens and
        // transient banners must not enter persisted history. Persist only
        // once the request finishes (loading -> false).
        if (loading) return;

        const workspace =
            WorkspaceStorage.load();

        workspace.chats[
            paperKey
        ] = messages;

        WorkspaceStorage.save(workspace);

    }, [

        messages,

        paperKey,

        loading,

    ]);

    /*
    ---------------------------------------
    Save Mode
    ---------------------------------------
    */

    useEffect(() => {

        const workspace =
            WorkspaceStorage.load();

        workspace.modes[
            paperKey
        ] = mode;

        WorkspaceStorage.save(
            workspace
        );

    }, [

        mode,

        paperKey,

    ]);

    /*
    ---------------------------------------
    Auto Scroll
    ---------------------------------------
    */

    useEffect(() => {

        // Scroll on structural changes (a new message, or a request
        // finishing) instead of on every streaming token, so the user is
        // not forced away from earlier content while tokens arrive.
        if (!bottomRef.current) return;

        bottomRef.current.scrollIntoView({

            behavior: "smooth",

        });

    }, [

        messages.length,

        loading,

    ]);

    /*
    ---------------------------------------
    Conversation History
    ---------------------------------------
    */

    function buildHistory(): HistoryMessage[] {

        return messages.flatMap(

            (message) => {

                // Only completed turns enter LLM history. Empty answers
                // (requests in flight, failures, and structured
                // Flashcard/Quiz responses) are never included.
                if (

                    !message.answer ||
                    !message.answer.trim()

                ) {

                    return [];

                }

                return [

                    {

                        role: "user",

                        content: message.question,

                    },

                    {

                        role: "assistant",

                        content: message.answer,

                    },

                ];

            }

        );

    }

    /*
    ---------------------------------------
    Update Last Message
    ---------------------------------------
    */

    function updateLastMessage(
    updater: (
        message: Conversation
    ) => Conversation
) {

    setMessages(previous => {

        if (previous.length === 0) {
            return previous;
        }

        const updated = [...previous];

        const lastIndex =
            updated.length - 1;

        updated[lastIndex] =
            updater(
                updated[lastIndex]
            );

        return updated;

    });

}
     /*
    ---------------------------------------
    Send Non-Streaming Request
    ---------------------------------------
    */

    

function clearCurrentChat() {

    if (!document) return;

    if (!window.confirm("Clear chat for this paper?")) return;

    setMessages([]);

    setActiveError(null);

    WorkspaceStorage.clearChat(document);

    toast.success("Chat cleared successfully.");
}

/**
 * Attach a completed non-streaming response to its conversation entry.
 *
 * Flashcard/Quiz payloads are kept as structured UI state with an empty
 * `answer`: no synthetic filler text is ever written into the
 * conversation (and therefore never into LLM history).
 */
function attachResponse(
    message: Conversation,
    response: ChatModeResponse
): Conversation {

    if ("flashcards" in response) {

        return {
            ...message,
            answer: "",
            sources: [],
            flashcards: response.flashcards,
        };

    }

    if ("questions" in response) {

        return {
            ...message,
            answer: "",
            sources: [],
            quizQuestions: response.questions,
        };

    }

    const chat = response as ChatResponse;

    return {
        ...message,
        answer: chat.answer,
        sources: chat.sources,
    };

}

/**
 * Resolve the backend call for the current non-chat mode. Chat mode is
 * handled by the streaming path and is not included here.
 */
    function toggleSelected(
        filepath: string
    ) {

        const current =
            mode === "compare"
                ? selectedCompare
                : selectedMulti;

        const next =
            current.includes(filepath)
                ? current.filter(
                    (item) => item !== filepath
                )
                : [...current, filepath];

        if (mode === "compare") {

            setSelectedCompare(next);

            WorkspaceStorage.setSelectedPapers(
                "compare",
                next
            );

        } else if (mode === "multi") {

            setSelectedMulti(next);

            WorkspaceStorage.setSelectedPapers(
                "multi",
                next
            );

        }

    }

    /**
     * Resolve selected filepaths against the ONE authoritative papers
     * registry into filenames for Compare / Multi-Chat requests. Stale
     * filepaths are dropped; the full library is never substituted.
     */
    function resolveFilenames(
        filepaths: string[]
    ): string[] {

        const filenames: string[] = [];

        const seen = new Set<string>();

        for (const filepath of filepaths) {

            const paper =
                papers.find(
                    (entry) =>
                        entry.filepath === filepath
                );

            if (!paper) continue;

            if (seen.has(paper.filename)) continue;

            seen.add(paper.filename);

            filenames.push(paper.filename);

        }

        return filenames;

    }

function modeRequest():
    | {
        action: (
            request: ChatRequest
        ) => Promise<ChatModeResponse>;
        limit: number;
        filenames?: string[];
    }
    | null {

    switch (mode) {

        case "summary":
            return { action: generateSummary, limit: OTHER_LIMIT };

        case "notebook":
            return { action: generateNotebook, limit: OTHER_LIMIT };

        case "review":
            return { action: reviewPaper, limit: OTHER_LIMIT };

        case "compare":
            return {
                action: comparePapers,
                limit: OTHER_LIMIT,
                filenames: resolveFilenames(
                    selectedCompare
                ),
            };

        case "multi":
            return {
                action: multiPdfChat,
                limit: OTHER_LIMIT,
                filenames: resolveFilenames(
                    selectedMulti
                ),
            };

        case "flashcards":
            return { action: generateFlashcards, limit: OTHER_LIMIT };

        case "quiz":
            return { action: generateQuiz, limit: OTHER_LIMIT };

        default:
            return null;

    }

}

    /*
    ---------------------------------------
    Ask AI
    ---------------------------------------
    */

    async function handleAsk() {

        // Hard guard: never start a second request while one is in flight.
        // `loading` covers post-render clicks; the abort ref is assigned
        // synchronously before any await, so even two clicks inside the
        // same render cycle cannot slip through.
        const hasInFlightRequest =
            abortRef.current !== null;

        if (loading || hasInFlightRequest) {

            return;

        }

        const currentQuestion = question.trim();

        const finalQuestion =

            currentQuestion ||
            MODE_DEFAULT_PROMPTS[mode] ||
            "";

        if (!finalQuestion) {

            return;

        }

        if (!document) {

            setActiveError(
                "Please upload a paper first."
            );

            return;

        }

        // Multi-paper modes require an explicit, valid selection.
        if (mode === "compare") {

            if (resolveFilenames(selectedCompare).length < 2) {

                setActiveError(
                    "Compare requires at least 2 selected papers. Check the papers to compare above."
                );

                return;

            }

        }

        if (mode === "multi") {

            if (resolveFilenames(selectedMulti).length < 1) {

                setActiveError(
                    "Multi-Chat requires at least 1 selected paper. Check the papers to chat with above."
                );

                return;

            }

        }

        // A fresh abort controller per request; never reused.
        const controller =
            new AbortController();

        if (abortRef.current) {

            abortRef.current.abort();

        }

        abortRef.current = controller;

        const signal = controller.signal;

        const filename = document.filename;

        setLoading(true);

        setActiveError(null);

        setQuestion("");

        // Build history once, before the new turn is pushed.
        const history =
            buildHistory();

        // The user message is pushed once and persisted once. Chat mode
        // attaches streamed tokens to this same entry; every other mode
        // attaches the finished response.
        setMessages(

            (previous) => [

                ...previous,

                {
                    question: finalQuestion,
                    answer: "",
                    sources: [],
                },

            ]

        );

        try {

            if (mode === "chat") {

                await streamQuestion(

                    {
                        question: finalQuestion,
                        limit: CHAT_LIMIT,
                        history,
                        filename,
                    },

                    (token) => {

                        if (signal.aborted) return;

                        updateLastMessage(
                            (message) => ({

                                ...message,

                                answer:

                                    message.answer +
                                    token,

                            })
                        );

                    },

                    (sources: Source[]) => {

                        if (signal.aborted) return;

                        updateLastMessage(
                            (message) => ({

                                ...message,

                                sources,

                            })
                        );

                    },

                    { signal }

                );

                return;

            }

            const config = modeRequest();

            if (!config) {

                return;

            }

            const response =
                await config.action({

                    question: finalQuestion,
                    limit: config.limit,
                    history,
                    filename,
                    filenames: config.filenames,
                });

            // A cancellation that arrived while the request was in flight
            // (e.g. the paper switched) discards the stale response.
            if (signal.aborted) {

                setActiveError(null);

                return;

            }

            updateLastMessage(
                (message) =>
                    attachResponse(
                        message,
                        response
                    )
            );

        } catch (error) {

            if (signal.aborted) {

                // Cancelled (paper switch / unmount): keep any partial
                // answer, clear loading and any stale error banner.
                setLoading(false);

                setActiveError(null);

                return;

            }

            const errorMessage =
                getErrorMessage(error);

            toast.error(errorMessage);

            // The partial streaming answer is preserved in the entry; the
            // error itself is transient UI state and is never written into
            // persisted history.
            setActiveError(errorMessage);

            // A failed request that produced no answer text leaves a
            // dangling empty user turn. Drop it so a question-only entry
            // is never persisted (or rendered as a stranded turn). Entries
            // with any answer content (e.g. partial streams) are kept.
            setMessages((previous) => {

                if (previous.length === 0) {

                    return previous;

                }

                const last =
                    previous[previous.length - 1];

                if (
                    last.answer &&
                    last.answer.trim()
                ) {

                    return previous;

                }

                return previous.slice(
                    0,
                    previous.length - 1
                );

            });

        } finally {

            if (
                abortRef.current === controller
            ) {

                abortRef.current = null;

            }

            setLoading(false);

        }

    }

    const isMultiPaperMode =
        mode === "compare" || mode === "multi";

    const selectedFilepaths =
        mode === "compare"
            ? selectedCompare
            : mode === "multi"
                ? selectedMulti
                : [];

           return (

        <Card
    title="💬 PaperMind AI"
    action={
    <button
        onClick={clearCurrentChat}
        className="bg-red-600 text-white px-4 py-2 rounded hover:bg-red-700"
    >
        🗑 Clear Chat
    </button>
}

>

            <div className="flex h-full flex-col">

                {isMultiPaperMode && (

                    <div className="border-b px-4 py-3">

                        <div className="mb-2 flex items-center justify-between gap-2">

                            <h4 className="text-sm font-semibold text-foreground">
                                {mode === "compare"
                                    ? "Papers to Compare"
                                    : "Multi-Chat Papers"}
                            </h4>

                            <span className="text-xs font-medium text-muted-foreground">
                                {selectedFilepaths.length} selected
                            </span>

                        </div>

                        {papers.length === 0 ? (

                            <p className="text-xs text-amber-700">
                                No papers available. Upload a paper first.
                            </p>

                        ) : (

                            <div className="flex flex-wrap gap-2">

                                {papers.map((paper) => {

                                    const checked =
                                        selectedFilepaths.includes(
                                            paper.filepath
                                        );

                                    const isActive =
                                        document?.filepath ===
                                        paper.filepath;

                                    return (
                                        <label
                                            key={paper.filepath}
                                            className={
                                                `inline-flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-1.5 text-sm transition ${
                                                    checked
                                                        ? "border-indigo-400 bg-indigo-50"
                                                        : "border-border bg-card hover:bg-muted"
                                                }`
                                            }
                                        >
                                            <input
                                                type="checkbox"
                                                checked={checked}
                                                onChange={() =>
                                                    toggleSelected(
                                                        paper.filepath
                                                    )
                                                }
                                            />

                                            <span className="max-w-[160px] truncate">
                                                {paper.filename}
                                            </span>

                                            {isActive && (
                                                <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-700">
                                                    Active
                                                </span>
                                            )}
                                        </label>
                                    );

                                })}

                            </div>

                        )}

                        <p className="mt-2 text-xs text-muted-foreground">
                            {mode === "compare"
                                ? "Select 2 or more papers to compare."
                                : "Multi-Chat uses exactly the papers you select."}
                        </p>

                    </div>

                )}

                <div className="flex-1 overflow-y-auto space-y-4 p-4">

                    {messages.length === 0 && (

                        <div className="flex h-full items-center justify-center">

                            <div className="max-w-lg text-center text-gray-500">

                                <h3 className="mb-3 text-2xl font-semibold">

                                    Welcome to PaperMind AI

                                </h3>

                                <p className="leading-7">

                                    Upload a research paper and ask questions,
                                    generate summaries, compare multiple papers,
                                    create notebook notes, or chat with your PDFs
                                    using AI.

                                </p>

                            </div>

                        </div>

                    )}

                    {messages.map(

                        (

                            message,

                            index

                        ) => (

                            <ChatMessage
    key={index}
    question={message.question}
    answer={message.answer}
    sources={message.sources}
    resolvePaper={resolvePaper}
    onSelectPaper={onSelectPaper}
    flashcards={message.flashcards}
    quizQuestions={message.quizQuestions}
    error={
        index === messages.length - 1
            ? activeError
            : undefined
    }
/>

                        )

                    )}


                    
                    <div ref={bottomRef} />
</div>

{messages.length === 0 && activeError && (
    <p role="alert" className="rounded-2xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
        {activeError}
    </p>
)}

<ChatInput
    question={question}
    setQuestion={setQuestion}
    onSubmit={handleAsk}
    loading={loading}
    mode={mode}
    setMode={setMode}
    allowEmptySubmit={
        MODE_DEFAULT_PROMPTS[mode] !== undefined
    }
/>

</div>

</Card>

);
}
