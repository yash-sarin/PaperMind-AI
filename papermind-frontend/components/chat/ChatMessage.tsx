"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
    Copy,
    Check,
    Bot,
    ChevronDown,
    ChevronUp,
    Download,
} from "lucide-react";

import {
    exportTextToPDF,
    exportTextToTXT,
} from "@/utils/pdf";
import { resolveResponseCitations, responseExportText } from "@/utils/responseEvidence";

import ChatAnswer from "./ChatAnswer";
import Sources from "./Sources";

import Flashcard from "./Flashcard";
import QuizCard from "./QuizCard";

import {
    Source,
    SourcePaperResolver,
} from "@/types/source";

import type {
    Flashcard as FlashcardType,
    QuizQuestion,
} from "@/types/chat";

interface Props {
    question: string;
    answer: string;
    sources: Source[];

    resolvePaper: SourcePaperResolver;

    onSelectPaper: (filepath: string, page: number) => void;

    error?: string | null;

    flashcards?: FlashcardType[];
    quizQuestions?: QuizQuestion[];
}

export default function ChatMessage({

    question,

    answer,

    sources,

    resolvePaper,

    onSelectPaper,

    error,

    flashcards,

    quizQuestions,

}: Props) {

    const [copied, setCopied] =
        useState(false);

    const [showSources, setShowSources] =
        useState(false);

    const displayAnswer = resolveResponseCitations(answer, sources);

    function openSource(filename: string, page: number): boolean {
        const filepath = resolvePaper(filename);
        if (!filepath || !Number.isSafeInteger(page) || page < 1) return false;
        onSelectPaper(filepath, page);
        return true;
    }

    async function copyAnswer() {

        if (!displayAnswer) return;

        await navigator.clipboard.writeText(displayAnswer);

        setCopied(true);

        setTimeout(() => {

            setCopied(false);

        }, 2000);

    }

    const hasTextAnswer =
        answer.trim().length > 0;

    const isStreaming =
        answer.trim().length === 0 &&
        !(flashcards && flashcards.length > 0) &&
        !quizQuestions &&
        !error;

    return (

        <motion.div
    initial={{ opacity: 0, y: 20 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{
        duration: 0.35,
        ease: "easeOut",
    }}
    className="mb-10 space-y-5"
>

            {/* USER */}

            <div className="flex justify-end">

                <div className="max-w-2xl rounded-2xl bg-primary px-4 py-3 text-primary-foreground shadow-xs">

                    <p className="whitespace-pre-wrap text-sm leading-relaxed font-normal">

                        {question}

                    </p>

                </div>

            </div>

            {/* AI */}

            {!isStreaming && !hasTextAnswer && !error
                ? null
                : (
                    <div className="
    rounded-2xl border border-border bg-card p-5 shadow-xs transition-all
">

                <div className="mb-6 flex flex-wrap items-center justify-between gap-3">

                    <div className="flex min-w-0 items-center gap-3">

                        <div className="
        flex
        h-11
        w-11
        shrink-0
        items-center
        justify-center
        rounded-full
        bg-gradient-to-br
        from-indigo-500
        to-blue-500
        shadow-md
    ">

                            <Bot className="text-white" size={20} />

                        </div>

                        <div>

                            <h3 className="font-semibold">PaperMind AI</h3>

                            <p className="flex items-center gap-2 text-xs text-emerald-600 dark:text-emerald-400">

                                <span className="h-2 w-2 rounded-full bg-emerald-500" />

                                Local AI Ready

                            </p>

                        </div>

                    </div>

                    {

                        !isStreaming && (

                            <div className="flex flex-wrap gap-2">

    <button
        onClick={() =>
            exportTextToPDF(
                "PaperMind AI Response",
                responseExportText(displayAnswer, sources),
                "PaperMind-Response.pdf"
            )
        }
        className="
    flex
    items-center
    gap-2
    rounded-xl
    border
    border-border
    bg-card
    px-2.5 py-1.5 text-xs font-medium
    text-foreground
    shadow-sm
    transition-all
    duration-200
    hover:-translate-y-0.5
    hover:border-primary/40
    hover:bg-muted
    hover:text-primary
"
    >
        <Download size={16} />
        PDF
    </button>

    <button
        onClick={() =>
            exportTextToTXT(
                responseExportText(displayAnswer, sources),
                "PaperMind-Response.txt"
            )
        }
        className="
    flex
    items-center
    gap-2
    rounded-xl
    border
    border-border
    bg-card
    px-2.5 py-1.5 text-xs font-medium
    text-foreground
    shadow-sm
    transition-all
    duration-200
    hover:-translate-y-0.5
    hover:border-primary/40
    hover:bg-muted
    hover:text-primary
"
    >
        📄 TXT
    </button>

    <button
        onClick={copyAnswer}
        className="
    flex
    items-center
    gap-2
    rounded-xl
    border
    border-border
    bg-card
    px-2.5 py-1.5 text-xs font-medium
    text-foreground
    shadow-sm
    transition-all
    duration-200
    hover:-translate-y-0.5
    hover:border-primary/40
    hover:bg-muted
    hover:text-primary
"
    >
        {copied ? <Check size={16} /> : <Copy size={16} />}
        {copied ? "Copied" : "Copy"}
    </button>

</div>
                    )
                    }
</div>

                {

                    isStreaming

                        ? (

                            <div className="flex items-center gap-3 py-8">

                                <div className="flex gap-2">

                                    <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-500" />

                                    <span
                                        className="h-2 w-2 animate-bounce rounded-full bg-indigo-500"
                                        style={{
                                            animationDelay: "0.15s",
                                        }}
                                    />

                                    <span
                                        className="h-2 w-2 animate-bounce rounded-full bg-indigo-500"
                                        style={{
                                            animationDelay: "0.3s",
                                        }}
                                    />

                                </div>

                                <span className="text-muted-foreground">

                                    Thinking...

                                </span>

                            </div>

                        )

                        : (

                            <>
    <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{
        duration: 0.4,
        delay: 0.1,
    }}
>
    <ChatAnswer
        answer={displayAnswer}
    />
</motion.div>

    {error && (
        <div className="rounded-2xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
            <p className="font-semibold">
                ⚠ Request failed
            </p>

            <p className="mt-1">
                {error}
            </p>
        </div>
    )}

    {sources.length > 0 && (
        <div className="mt-8 border-t pt-5">
            <button
                onClick={() =>
                    setShowSources(!showSources)
                }
                className="
    flex
    w-full
    items-center
    justify-between
    rounded-2xl
    border
    border-border
    bg-card
    px-5
    py-3.5
    text-left
    shadow-sm
    transition-all
    duration-200
    hover:border-primary/40
    hover:bg-muted
"
            >
                <span className="font-medium">
                    📚 Sources ({sources.length})
                </span>

                {showSources
                    ? <ChevronUp size={18} />
                    : <ChevronDown size={18} />}
            </button>

            <AnimatePresence initial={false}>
    {showSources && (
        <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{
                duration: 0.25,
                ease: "easeOut",
            }}
            className="mt-4 overflow-hidden"
        >
            <Sources
                sources={sources}
                onOpenSource={openSource}
            />
        </motion.div>
    )}
</AnimatePresence>
        </div>
    )}
</>
                        )

                }

            </div>
            )}

            {flashcards && flashcards.length > 0 && (
                <div>
                    <h2 className="mb-4 text-base font-semibold tracking-tight text-foreground">
                        📚 Flashcards
                    </h2>

                    <Flashcard cards={flashcards} resolvePaper={resolvePaper} onOpenSource={openSource} />
                </div>
            )}

            {quizQuestions && (
                <div>
                    <h2 className="mb-4 text-base font-semibold tracking-tight text-foreground">
                        📝 Quiz
                    </h2>

                    <QuizCard questions={quizQuestions} />
                </div>
            )}

        </motion.div>

    );

}
