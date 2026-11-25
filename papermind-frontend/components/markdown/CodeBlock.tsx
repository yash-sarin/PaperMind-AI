"use client";

import { useState } from "react";

import {
    Check,
    Copy,
} from "lucide-react";

import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";

interface Props {

    language: string;

    value: string;

}

export default function CodeBlock({

    language,
    value,

}: Props) {

    const [copied, setCopied] =
        useState(false);

    async function handleCopy() {

        await navigator.clipboard.writeText(value);

        setCopied(true);

        setTimeout(() => {

            setCopied(false);

        }, 2000);

    }

    return (

        <div
    className="
        my-8
        overflow-hidden
        rounded-3xl
        border
        border-slate-700/70
        bg-slate-900
        shadow-xl
        ring-1
        ring-white/5
    "
>

            <div
    className="
        flex
        items-center
        justify-between
        border-b
        border-slate-700/70
        bg-slate-800/90
        px-5
        py-3
        backdrop-blur-sm
    "
>

                <div className="flex items-center gap-2">
    <div className="h-2.5 w-2.5 rounded-full bg-emerald-400" />

    <span
        className="
            rounded-full
            border
            border-slate-600
            bg-slate-700/60
            px-3
            py-1
            text-[11px]
            font-semibold
            uppercase
            tracking-[0.12em]
            text-slate-200
        "
    >
        {language || "text"}
    </span>
</div>

                <button

                    onClick={handleCopy}

                    className="
    flex
    items-center
    gap-2
    rounded-xl
    border
    border-slate-600
    bg-slate-700/40
    px-3.5
    py-1.5
    text-sm
    font-medium
    text-slate-200
    transition-all
    duration-200
    hover:border-indigo-400
    hover:bg-slate-700
    hover:text-white
"

                >

                    {

                        copied

                            ?

                            <>

                                <Check size={16} />

                                Copied

                            </>

                            :

                            <>

                                <Copy size={16} />

                                Copy

                            </>

                    }

                </button>

            </div>

            <SyntaxHighlighter
    language={language}
    style={oneDark}
    PreTag="div"
    showLineNumbers
    wrapLongLines
    customStyle={{
        margin: 0,
        borderRadius: 0,
        padding: "1.5rem",
        fontSize: "0.92rem",
        lineHeight: "1.7",
        background: "transparent",
    }}
    lineNumberStyle={{
        minWidth: "2.5em",
        opacity: 0.45,
        userSelect: "none",
    }}
>

                {value}

            </SyntaxHighlighter>

        </div>

    );

}