"use client";

import { useEffect, useRef, useState } from "react";

import { Plus } from "lucide-react";
import AIModeMenu, {
    AIMode,
    MODES,
} from "./AIModeMenu";

import ActiveModeChip from "./ActiveModeChip";
import AutoResizeTextarea from "./AutoResizeTextarea";
import SendButton from "./SendButton";

interface Props {

    question: string;

    setQuestion: (
        value: string
    ) => void;

    loading: boolean;

    onSubmit: () => void;


    mode: AIMode;

    setMode: (
        mode: AIMode
    ) => void;

    allowEmptySubmit: boolean;

}

export default function ChatComposer({

    question,

    setQuestion,

    loading,

    onSubmit,


    mode,

    setMode,

    allowEmptySubmit,

}: Props) {

    const [open, setOpen] =
        useState(false);
    const launcher = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);

    useEffect(() => {
        if (!open) return;
        function outside(event: PointerEvent) {
            if (event.target instanceof Node && !launcher.current?.contains(event.target)) {
                setOpen(false);
            }
        }
        function escape(event: KeyboardEvent) {
            if (event.key === "Escape") {
                setOpen(false);
                trigger.current?.focus();
            }
        }
        document.addEventListener("pointerdown", outside);
        document.addEventListener("keydown", escape);
        return () => {
            document.removeEventListener("pointerdown", outside);
            document.removeEventListener("keydown", escape);
        };
    }, [open]);

    const placeholder =
        MODES.find(
            m => m.id === mode
        )?.placeholder ??
        "Ask anything...";

    return (

        <div className="relative">

            <div
                className="
                    rounded-2xl
border
border-border
bg-card
shadow-xs
transition-colors
focus-within:border-ring/60
focus-within:ring-2
focus-within:ring-ring/20
                "
            >

                <ActiveModeChip

                    mode={mode}

                    onClear={() =>
                        setMode("chat")
                    }

                />

                <AutoResizeTextarea

    value={question}

    placeholder={placeholder}

    onChange={setQuestion}

    onSubmit={onSubmit}

    disabled={loading}

    allowEmptySubmit={allowEmptySubmit}

/>

<div
    className="
        flex
        items-center
        justify-between
        px-4
        pb-3
    "
>

                    <div ref={launcher}>

                        <button

                            ref={trigger}
                            type="button"
                            aria-label="AI tools"
                            aria-expanded={open}
                            aria-controls={open ? "ai-tool-launcher" : undefined}
                            onClick={() =>
                                setOpen(
                                    previous =>
                                        !previous
                                )
                            }

                            className="
    flex
    h-9
    w-9
    items-center
    justify-center
    rounded-lg
    border
    border-border
    bg-card
    text-muted-foreground
    transition-colors
    hover:bg-muted
    hover:text-foreground
"

                        >

                            <Plus
                                className="h-4 w-4"
                            />

                        </button>

                        <AIModeMenu

                            open={open}

                            mode={mode}

                            onClose={() => {
                                setOpen(false);
                                trigger.current?.focus();
                            }}

                            onModeChange={
                                setMode
                            }

                        />

                    </div>

                    <SendButton

                        loading={loading}

                        disabled={
    loading ||
    (
        question.trim() === "" &&
        !allowEmptySubmit
    )
}

                        onClick={onSubmit}

                    />

                </div>

            </div>

        </div>

    );

}
