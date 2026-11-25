import { ReactNode } from "react";

interface CardProps {
    title: string;
    children: ReactNode;
    action?: ReactNode;
}

export default function Card({
    title,
    children,
    action,
}: CardProps) {

    return (

        <div className="flex h-full flex-col rounded-2xl border border-border bg-card shadow-sm">

            <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">

                <h2 className="truncate text-base font-semibold tracking-tight">
                    {title}
                </h2>

                {action && (
                    <div className="shrink-0">
                        {action}
                    </div>
                )}

            </div>

            <div className="min-h-0 flex-1 p-4">

                {children}

            </div>

        </div>

    );

}