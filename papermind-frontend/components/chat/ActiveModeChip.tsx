"use client";

import { X } from "lucide-react";

import { AIMode, MODES } from "./AIModeMenu";

interface Props {

    mode: AIMode;

    onClear: () => void;

}

export default function ActiveModeChip({

    mode,

    onClear,

}: Props) {

    if (mode === "chat") {

        return null;

    }

    const current =
        MODES.find(
            item => item.id === mode
        );

    if (!current) {

        return null;

    }

    // Clarify multi-paper selection requirements in the mode chip.
    const selectionRequirement =
        mode === "compare"
            ? "2+ papers selected"
            : mode === "multi"
                ? "1+ papers selected"
                : null;

    return (

        <div
            className="
                flex
                items-center
                justify-between
                border-b
                px-4
                py-3
            "
        >

            <div
                className="
                    inline-flex
                    items-center
                    gap-2
                    rounded-full
                    bg-primary/10
                    px-3
                    py-1
                    text-sm
                    font-medium
                    text-primary
                "
            >

                {current.icon}

                <span>

                    {current.label}

                </span>

                {selectionRequirement && (
                    <span className="rounded-full bg-primary/5 px-2.5 py-0.5 text-[10px] font-semibold text-primary">
                        {selectionRequirement}
                    </span>
                )}

            </div>

            <button
                type="button"
                aria-label={`Clear ${current.label} mode`}
                onClick={onClear}
                className="
                    rounded-full
                    p-1
                    transition
                    hover:bg-muted
                "
            >

                <X className="h-4 w-4" />

            </button>

        </div>

    );

}
