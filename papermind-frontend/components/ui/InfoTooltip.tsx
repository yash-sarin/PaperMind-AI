"use client";

import { Info } from "lucide-react";

interface Props {
    title: string;
    description: string;
}

export default function InfoTooltip({
    title,
    description,
}: Props) {
    return (
        <div className="group relative inline-flex">
            <Info
                size={15}
                className="cursor-help text-muted-foreground transition group-hover:text-primary"
            />

            <div
                className="
                    pointer-events-none
                    absolute
                    left-6
                    top-1/2
                    z-50
                    hidden
                    w-72
                    -translate-y-1/2
                    rounded-xl
                    border
                    border-border
                    bg-popover
                    p-4
                    text-sm
                    shadow-xl
                    group-hover:block
                "
            >
                <h4 className="mb-2 font-semibold">
                    {title}
                </h4>

                <p className="leading-6 text-muted-foreground">
                    {description}
                </p>
            </div>
        </div>
    );
}