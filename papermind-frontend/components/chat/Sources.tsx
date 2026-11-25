"use client";

import { useMemo } from "react";
import {
    FileText,
    Star,
    BookOpen,
} from "lucide-react";

import { toast } from "react-hot-toast";

import type { Source } from "@/types/source";

interface Props {
    sources: Source[];
    onOpenSource: (filename: string, page: number) => boolean;
}

interface GroupedSource {
    filename: string;
    pages: number[];
    bestScore: number;
    previews: string[];
    sections: string[];
}

export default function Sources({ sources, onOpenSource }: Props) {
    function handleOpenSource(filename: string, page: number) {
        if (!onOpenSource(filename, page)) {
            toast.error("Source document or page not found.");
        }
    }

    const groupedSources = useMemo(() => {

        const map = new Map<string, GroupedSource>();

        for (const source of sources) {

            const key = source.filename;

            if (!map.has(key)) {

                map.set(key, {
                    filename: source.filename,
                    pages: [],
                    bestScore: source.score,
                    previews: [],
                    sections: [],
                });

            }

            const item = map.get(key)!;
            const page = source.page;

            if (page !== undefined && !item.pages.includes(page)) {
                item.pages.push(page);
            }

            item.bestScore = Math.max(
                item.bestScore,
                source.score
            );

            const preview = source.preview;
            if (
                preview &&
                !item.previews.includes(preview)
            ) {

                item.previews.push(preview);

            }

            const section = source.section;
            if (
    section &&
    !item.sections.includes(section)
) {
    item.sections.push(section);
}

        }

        return Array.from(map.values()).map((item) => ({
            ...item,
            pages: item.pages.sort((a, b) => a - b),
        }));

    }, [sources]);

    if (groupedSources.length === 0) return null;

    return (

        <div className="grid gap-4">

            {

                groupedSources.map((doc) => (

                    <div
                        key={doc.filename}
                        className="
                            group
                            rounded-2xl
                            border
                            border-border
                            bg-card
                            p-5
                            transition-all
                            duration-200
                            hover:-translate-y-1
                            hover:border-primary/40
                            hover:shadow-lg
                        "
                    >

                        <div className="flex items-start justify-between gap-4">

                            <div className="flex flex-1 gap-4">

                                <div
                                    className="
                                        flex
                                        h-12
                                        w-12
                                        items-center
                                        justify-center
                                        rounded-xl
                                        bg-primary/10
                                    "
                                >

                                    <FileText
                                        className="text-primary"
                                        size={22}
                                    />

                                </div>

                                <div className="flex-1">

                                    <h3 className="font-semibold text-foreground break-all">

                                        {doc.filename}

                                    </h3>

                                    {doc.sections.length > 0 && (
    <div className="mt-2 flex flex-wrap gap-2">

        {doc.sections.map(section => (

            <span
                key={section}
                className="
                    rounded-full
                    bg-primary/10
                    px-3
                    py-1
                    text-xs
                    font-medium
                    text-primary
                "
            >
                {section}
            </span>

        ))}

    </div>
)}

                                    {

                                        doc.pages.length > 0 && (

                                            <div className="mt-2 flex flex-wrap gap-2">

                                                {

                                                    doc.pages.map(page => (

                                                        <button

                                                            key={page}

                                                            onClick={() =>
                                                                handleOpenSource(
                                                                    doc.filename,
                                                                    page
                                                                )
                                                            }

                                                            className="
                                                                rounded-full
                                                                border
                                                                border-border
                                                                px-3
                                                                py-1
                                                                text-xs
                                                                transition
                                                                hover:border-primary/40
                                                                hover:bg-muted
                                                            "

                                                        >

                                                            Page {page}

                                                        </button>

                                                    ))

                                                }

                                            </div>

                                        )

                                    }

                                </div>

                            </div>

                            <div
                                className={`
    flex
    items-center
    gap-1
    rounded-full
    px-3
    py-1.5
    text-sm
    font-semibold
    ${
        doc.bestScore >= 0.80
            ? "bg-green-100 text-green-700 dark:bg-green-500/15 dark:text-green-300"
            : doc.bestScore >= 0.60
            ? "bg-yellow-100 text-yellow-700 dark:bg-yellow-500/15 dark:text-yellow-300"
            : "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300"
    }
`}
                            >

                                <Star
                                    size={15}
                                    className="fill-current"
                                />

                                {(doc.bestScore * 100).toFixed(0)}%

                            </div>

                        </div>

                        {
    doc.previews.length > 0 && (

        <div className="mt-5 rounded-xl bg-muted/50 p-4">

            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Preview
            </p>

            <p className="text-sm leading-7 text-muted-foreground line-clamp-4">

                {doc.previews[0]}

            </p>

        </div>

    )

}

                        {

                            doc.pages.length > 0 && (

                                <div className="mt-5">

                                    <button

                                        onClick={() =>
                                            handleOpenSource(
                                                doc.filename,
                                                doc.pages[0]
                                            )
                                        }

                                        className="
                                            inline-flex
                                            items-center
                                            gap-2
                                            rounded-xl
                                            bg-indigo-600
                                            px-4
                                            py-2.5
                                            text-sm
                                            font-medium
                                            text-white
                                            transition
                                            hover:bg-indigo-700
                                        "

                                    >

                                        <BookOpen size={16} />

                                         Open PDF (Page {doc.pages[0]})


                                    </button>

                                </div>

                            )

                        }

                    </div>

                ))

            }

        </div>

    );

}
