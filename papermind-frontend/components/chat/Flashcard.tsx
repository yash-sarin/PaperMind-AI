"use client";

import { useState } from "react";

import {
    ArrowLeft,
    ArrowRight,
    RotateCcw,
    Shuffle,
} from "lucide-react";

import MarkdownRenderer from "@/components/markdown/MarkdownRenderer";
import type { SourcePaperResolver } from "@/types/source";

import type {
    Flashcard as FlashcardType,
} from "@/types/chat";

interface Props {

    cards: FlashcardType[];
    resolvePaper: SourcePaperResolver;
    onOpenSource: (filename: string, page: number) => boolean;

}

/**
 * Fisher-Yates shuffle over card positions. Lives at module scope so the
 * render-time purity rules are not triggered by the RNG.
 */
function makeShuffledOrder(
    count: number
): number[] {

    const ids: number[] =
        Array.from(
            { length: count },
            (_, i) => i
        );

    for (let i = ids.length - 1; i > 0; i--) {

        const j =
            Math.floor(
                Math.random() * (i + 1)
            );

        const swap = ids[i];

        ids[i] = ids[j];

        ids[j] = swap;

    }

    return ids;

}

/**
 * A self-contained flashcard deck.
 *
 * All deck state (ordering, current card, flip state) is local to each
 * rendered deck instance, so multiple generated decks in one conversation
 * never share state.
 */
export default function Flashcard({
    cards,
    resolvePaper,
    onOpenSource,
}: Props) {

    const count = cards.length;

    const [order, setOrder] = useState<number[]>(
        () =>
            Array.from(
                { length: count },
                (_, i) => i
            )
    );

    const [index, setIndex] =
        useState(0);

    const [flipped, setFlipped] =
        useState(false);

    const safeIndex =
        Math.min(index, order.length - 1);

    const card =
        count > 0 && safeIndex >= 0
            ? cards[order[safeIndex]]
            : null;

    if (count === 0) {

        return (
            <div className="rounded-2xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                No flashcards were generated.
            </div>
        );

    }

    function toggleFlip() {

        setFlipped((previous) => !previous);

    }

    function goPrev() {

        if (index <= 0) return;

        setIndex(index - 1);

        setFlipped(false);

    }

    function goNext() {

        if (index >= order.length - 1) return;

        setIndex(index + 1);

        setFlipped(false);

    }

    function restart() {

        setOrder(
            Array.from(
                { length: count },
                (_, i) => i
            )
        );

        setIndex(0);

        setFlipped(false);

    }

    function shuffle() {

        setOrder(makeShuffledOrder(count));

        setIndex(0);

        setFlipped(false);

    }

    function handleKeyDown(
        event: React.KeyboardEvent<HTMLDivElement>
    ) {

        const selfFocused =
            event.target === event.currentTarget;

        if (
            (event.key === " " || event.key === "Enter") &&
            selfFocused
        ) {

            event.preventDefault();

            toggleFlip();

            return;

        }

        if (event.key === "ArrowLeft") {

            event.preventDefault();

            goPrev();

        } else if (event.key === "ArrowRight") {

            event.preventDefault();

            goNext();

        }

    }

    const progress =
        ((safeIndex + 1) / count) * 100;

    const side =
        flipped ? "Answer" : "Question";

    const content =
        card
            ? (flipped
                ? card.answer
                : card.question)
            : "";
    const sources = Array.isArray(card?.sources) ? card.sources.filter(source =>
        source?.filename && Number.isSafeInteger(source.page) && source.page > 0 &&
        typeof source.excerpt === "string" && source.excerpt.trim()
    ) : [];

    return (

        <div
            tabIndex={0}
            onKeyDown={handleKeyDown}
            role="group"
            aria-label="Flashcard deck"
            className="flex flex-col gap-4"
        >

            {/* Counter + actions */}

            <div className="flex items-center justify-between gap-3">

                <span className="text-sm font-medium text-muted-foreground">
                    Card {safeIndex + 1} of {count}
                </span>

                <div className="flex gap-2">

                    <button
                        type="button"
                        onClick={restart}
                        aria-label="Restart flashcards"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                        <RotateCcw size={14} />
                        Restart
                    </button>

                    <button
                        type="button"
                        onClick={shuffle}
                        aria-label="Shuffle flashcards"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                        <Shuffle size={14} />
                        Shuffle
                    </button>

                </div>

            </div>

            {/* Progress */}

            <div
                role="progressbar"
                aria-valuemin={1}
                aria-valuemax={count}
                aria-valuenow={safeIndex + 1}
                aria-label="Flashcard progress"
                className="h-1 w-full overflow-hidden rounded-full bg-muted"
            >
                <div
                    className="h-full bg-primary transition-all duration-300"
                    style={{
                        width: `${progress}%`,
                    }}
                />
            </div>

            {/* Card + navigation */}

            <div className="flex items-center justify-between gap-3">

                <button
                    type="button"
                    onClick={goPrev}
                    disabled={safeIndex <= 0}
                    aria-label="Previous card"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
                >
                    <ArrowLeft size={16} />
                </button>

                <button
                    type="button"
                    onClick={toggleFlip}
                    aria-pressed={flipped}
                    className="min-h-[200px] w-full rounded-xl border border-border bg-card p-5 text-left shadow-xs transition-all hover:border-primary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
                >

                    <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-primary">
                        {side}
                    </span>

                    <span className="mt-2 block max-h-[240px] overflow-y-auto">
                        <MarkdownRenderer content={content || "—"} />
                    </span>

                </button>

                <button
                    type="button"
                    onClick={goNext}
                    disabled={safeIndex >= order.length - 1}
                    aria-label="Next card"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
                >
                    <ArrowRight size={16} />
                </button>

            </div>

            <div className="px-12 text-xs text-muted-foreground" key={order[safeIndex]}>
                {sources.length ? (
                    <ul className="space-y-2">
                        {sources.map(source => {
                            const isAvailable = Boolean(resolvePaper(source.filename));
                            return (
                                <li key={JSON.stringify([source.filename, source.page, source.chunk_number, source.excerpt])}>
                                    {isAvailable ? (
                                        <button type="button" onClick={() => onOpenSource(source.filename, source.page)}
                                            className="text-left underline">
                                            {source.filename}, page {source.page}
                                        </button>
                                    ) : (
                                        <span>{source.filename}, page {source.page}</span>
                                    )}
                                    <details className="mt-1">
                                        <summary className="cursor-pointer">Supporting excerpt</summary>
                                        <blockquote className="mt-1 leading-relaxed">{source.excerpt}</blockquote>
                                    </details>
                                </li>
                            );
                        })}
                    </ul>
                ) : "Source citation unavailable."}
            </div>

            <p className="text-[11px] text-muted-foreground">
                Tip: Press Space or Enter to flip • Arrow keys to navigate
            </p>

        </div>

    );

}
