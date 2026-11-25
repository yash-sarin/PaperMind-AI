"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeRaw from "rehype-raw";
import rehypeSlug from "rehype-slug";

import CodeBlock from "./CodeBlock";

interface Props {

    content: string;

}

export default function MarkdownRenderer({

    content,

}: Props) {

    return (

        <div
            className="
    prose
    prose-base
    prose-slate
    dark:prose-invert
    max-w-none

    prose-headings:scroll-mt-24
    prose-headings:font-semibold
    prose-headings:tracking-tight

    prose-h1:mb-4
    prose-h1:text-2xl
    prose-h2:mt-6
    prose-h2:mb-3
    prose-h2:text-xl
    prose-h3:mt-5
    prose-h3:mb-2
    prose-h3:text-lg

    prose-p:leading-7

    prose-a:font-medium
    prose-a:text-primary
    prose-a:no-underline
    hover:prose-a:underline

    prose-blockquote:border-l-2
    prose-blockquote:border-primary
    prose-blockquote:bg-muted/40
    prose-blockquote:px-4
    prose-blockquote:py-2
    prose-blockquote:rounded-r-lg
    prose-blockquote:not-italic

    prose-li:my-0.5
    prose-ul:my-3
    prose-ol:my-3

    prose-code:rounded-md
    prose-code:bg-muted
    prose-code:px-1.5
    prose-code:py-0.5
    prose-code:text-[0.875em]
    prose-code:font-mono

    prose-table:w-full
    prose-table:border-collapse
    prose-table:my-4
    prose-th:bg-muted/60
    prose-th:px-3.5
    prose-th:py-2.5
    prose-th:text-left
    prose-th:font-semibold
    prose-th:text-xs
    prose-th:uppercase
    prose-th:tracking-wider
    prose-td:border
    prose-td:border-border
    prose-td:px-3.5
    prose-td:py-2.5
    prose-td:text-sm

    prose-pre:bg-transparent
    prose-pre:p-0
            "
        >

            <ReactMarkdown

                remarkPlugins={[
                    remarkGfm,
                ]}

                rehypePlugins={[
                    rehypeRaw,
                    rehypeSlug,
                ]}

                components={{

                    code({
                        className,
                        children,
                     }) { 

                        const match =
                            /language-(\w+)/.exec(
                                className || ""
                            );

                        if (match) {

                            return (

                                <CodeBlock
                                    language={match[1]}
                                    value={String(children).replace(/\n$/, "")}
                                />

                            );

                        }

                        return (

                            <code
                                className={className}
                            >

                                {children}

                            </code>

                        );

                    },

                }}

            >

                {content}

            </ReactMarkdown>

        </div>

    );

}