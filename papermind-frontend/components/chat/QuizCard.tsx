"use client";

import { useState } from "react";

import {
    ArrowRight,
    Check,
    RotateCcw,
    X,
} from "lucide-react";

import MarkdownRenderer from "@/components/markdown/MarkdownRenderer";

import type { QuizQuestion } from "@/types/chat";

interface Props {

    questions: QuizQuestion[];

}

/**
 * A self-contained quiz flow.
 *
 * All quiz state (current question, selected answers, score, completion)
 * is local to each rendered quiz instance, so multiple generated quizzes
 * in one conversation never share state.
 */
export default function QuizCard({
    questions,
}: Props) {

    const total = questions.length;

    const [index, setIndex] =
        useState(0);

    const [selected, setSelected] =
        useState<number | null>(null);

    const [score, setScore] =
        useState(0);

    const [finished, setFinished] =
        useState(false);

    const question =
        total > 0
            ? questions[
                Math.min(index, total - 1)
            ]
            : null;

    if (total === 0) {

        return (
            <div className="rounded-2xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                No quiz questions were generated.
            </div>
        );

    }

    if (finished) {

        return (
            <div className="rounded-2xl border border-border bg-card p-6 shadow-sm space-y-4">

                <h3 className="text-lg font-semibold tracking-tight text-foreground">
                    Quiz Complete
                </h3>

                <div className="text-4xl font-bold tracking-tight text-foreground">
                    {score}
                    <span className="text-muted-foreground">
                        {" "}/ {total}
                    </span>
                </div>

                <p className="text-sm text-muted-foreground">
                    {score} correct out of {total} questions
                </p>

                <button
                    type="button"
                    onClick={restart}
                    className="inline-flex items-center gap-2 rounded-lg border border-border bg-card px-3.5 py-2 text-xs font-medium text-foreground transition-colors hover:bg-muted"
                >
                    <RotateCcw size={14} />
                    Restart Quiz
                </button>

            </div>
        );

    }

    if (!question) {

        return null;

    }

    function choose(
        optionIndex: number
    ) {

        // Answers are locked once selected.
        if (selected !== null) return;

        if (question === null) return;

        if (
            optionIndex < 0 ||
            optionIndex >= question.options.length
        ) {

            return;

        }

        setSelected(optionIndex);

        if (optionIndex === question.answer) {

            setScore(
                (previous) => previous + 1
            );

        }

    }

    function nextQuestion() {

        if (index >= total - 1) {

            setFinished(true);

            return;

        }

        setIndex(index + 1);

        setSelected(null);

    }

    function restart() {

        setIndex(0);

        setSelected(null);

        setScore(0);

        setFinished(false);

    }

    const answered =
        selected !== null;

    const isCorrect =
        answered &&
        selected === question.answer;

    const progress =
        ((index + 1) / total) * 100;

    const correctAnswerText =
        question.correct_answer &&
            question.correct_answer.trim()
            ? question.correct_answer
            : (
                question.answer >= 0 &&
                question.answer < question.options.length
            )
                ? question.options[question.answer]
                : null;

    return (

        <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">

            {/* Progress */}

            <div className="flex items-center justify-between gap-3">

                <span className="text-xs font-medium text-muted-foreground">
                    Question {index + 1} of {total}
                </span>

            </div>

            <div
                role="progressbar"
                aria-valuemin={1}
                aria-valuemax={total}
                aria-valuenow={index + 1}
                aria-label="Quiz progress"
                className="h-1 w-full overflow-hidden rounded-full bg-muted"
            >
                <div
                    className="h-full bg-primary transition-all duration-300"
                    style={{
                        width: `${progress}%`,
                    }}
                />
            </div>

            {/* Question */}

            <div className="max-h-[240px] overflow-y-auto">
                <MarkdownRenderer content={question.question} />
            </div>

            {/* Choices */}

            <div className="space-y-2">
                {question.options.map((option, optionIndex) => {

                    const isKey =
                        optionIndex === question.answer;

                    const isSelectedAnswer =
                        selected === optionIndex;

                    let className =
                        "w-full rounded-xl border p-3.5 text-left text-sm transition-all";

                    if (!answered) {

                        className +=
                            " border-border bg-card cursor-pointer hover:border-primary/40 hover:bg-muted/60";

                    } else if (isKey) {

                        className +=
                            " border-emerald-500/60 bg-emerald-500/10 text-emerald-950 dark:text-emerald-200 font-medium";

                    } else if (isSelectedAnswer) {

                        className +=
                            " border-destructive/60 bg-destructive/10 text-destructive font-medium";

                    } else {

                        className += " border-border/40 bg-card/40 opacity-40";

                    }

                    return (
                        <button
                            key={optionIndex}
                            type="button"
                            disabled={answered}
                            onClick={() =>
                                choose(optionIndex)
                            }
                            aria-pressed={isSelectedAnswer}
                            aria-label={`Answer ${optionIndex + 1}: ${option}`}
                            className={className}
                        >
                            <span className="flex items-center justify-between gap-2">

                                <span className="min-w-0 break-words text-left">
                                    {option}
                                </span>

                                {answered && isKey && (
                                    <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                                        <Check size={14} />
                                        Correct
                                    </span>
                                )}

                                {answered && !isKey && isSelectedAnswer && (
                                    <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-destructive">
                                        <X size={14} />
                                        Incorrect
                                    </span>
                                )}

                            </span>
                        </button>
                    );

                })}
            </div>

            {/* Result + explanation (revealed only after answering) */}

            {answered && (
                <div className="rounded-xl border border-border bg-muted/60 p-4 text-sm" role="status">

                    <p className={
                        isCorrect
                            ? "font-semibold text-emerald-600 dark:text-emerald-400"
                            : "font-semibold text-destructive"
                    }>
                        <span className="inline-flex items-center gap-2">
                            {isCorrect ? <Check size={16} /> : <X size={16} />}
                            {isCorrect ? "Correct!" : "Incorrect"}
                        </span>
                    </p>

                    {correctAnswerText && (
                        <p className="mt-1 text-muted-foreground">
                            <strong>Correct answer:</strong>{" "}
                            {correctAnswerText}
                        </p>
                    )}

                    {question.explanation &&
                        question.explanation.trim() && (
                        <p className="mt-1 text-muted-foreground">
                            <strong>Explanation:</strong>{" "}
                            {question.explanation}
                        </p>
                    )}

                </div>
            )}

            {/* Next question */}

            {(answered || question.options.length === 0) && (
                <button
                    type="button"
                    onClick={nextQuestion}
                    className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 shadow-xs"
                >
                    {index >= total - 1
                        ? "See Results"
                        : "Next Question"}
                    <ArrowRight size={14} />
                </button>
            )}

        </div>

    );

}