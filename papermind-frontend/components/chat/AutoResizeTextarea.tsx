"use client";

import { useEffect, useRef } from "react";

interface Props {
    value: string;
    placeholder: string;
    disabled?: boolean;
    allowEmptySubmit?: boolean;
    onChange: (value: string) => void;
    onSubmit: () => void;
}

const MAX_HEIGHT = 220;

export default function AutoResizeTextarea({
    value,
    placeholder,
    disabled,
    allowEmptySubmit,
    onChange,
    onSubmit,
}: Props) {

    const textareaRef = useRef<HTMLTextAreaElement>(null);

    useEffect(() => {

        const textarea = textareaRef.current;

        if (!textarea) return;

        textarea.style.height = "0px";

        textarea.style.height =
            Math.min(
                textarea.scrollHeight,
                MAX_HEIGHT
            ) + "px";

    }, [value]);

    function handleKeyDown(
        e: React.KeyboardEvent<HTMLTextAreaElement>
    ) {

        if (
            e.key === "Enter" &&
            !e.shiftKey &&
            !disabled
        ) {

            e.preventDefault();

            if (value.trim() || allowEmptySubmit) {
                onSubmit();
            }

        }

    }

    return (

        <div className="relative">

            <textarea
                ref={textareaRef}
                rows={1}
                value={value}
                disabled={disabled}
                placeholder={placeholder}
                onKeyDown={handleKeyDown}
                onChange={(e) =>
                    onChange(e.target.value)
                }
                spellCheck={false}
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
                className="
                    w-full
                    resize-none
                    overflow-y-auto
                    bg-transparent
                    px-4 pt-4 pb-9 text-sm leading-6
                    text-foreground
                    placeholder:text-muted-foreground
                    outline-none
                    scrollbar-thin
                "
            />

            <div
                className="
                    pointer-events-none
                    absolute
                    bottom-2.5 left-4
                    text-[11px] text-muted-foreground select-none
                "
            >
                Press <kbd className="rounded border bg-muted px-1.5 py-0.5 text-[11px]">Enter</kbd> to send • <kbd className="rounded border bg-muted px-1.5 py-0.5 text-[11px]">Shift + Enter</kbd> for a new line
            </div>

        </div>

    );

}