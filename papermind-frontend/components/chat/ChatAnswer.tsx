"use client";

import { useEffect, useState } from "react";

import MarkdownRenderer from "@/components/markdown/MarkdownRenderer";

interface Props {

    answer: string;

}

export default function ChatAnswer({

    answer,

}: Props) {

    const [renderMarkdown,
        setRenderMarkdown] =
        useState(false);

    useEffect(() => {

        const resetTimer =
            setTimeout(() => {

                setRenderMarkdown(false);

            }, 0);

        const markdownTimer =
            setTimeout(() => {

                setRenderMarkdown(true);

            }, 250);

        return () => {

            clearTimeout(resetTimer);

            clearTimeout(markdownTimer);

        };

    }, [answer]);

    if (!answer) return null;

    return (
    <div className="w-full"> 

        {/* Answer */}

        <div className="px-8 py-7 lg:px-10 lg:py-8">

            {
                renderMarkdown ?

                    <MarkdownRenderer
                        content={answer}
                    />

                :

                    <pre
                        className="
                            whitespace-pre-wrap
                            break-words
                            font-sans
                            text-[15px]
                            leading-8
                            text-foreground
                        "
                    >

                        {answer}

                        <span className="animate-pulse">
                            ▌
                        </span>

                    </pre>
            }

        </div>

    </div>
);

}