"use client";

import { CheckCircle2, FileText, Loader2 } from "lucide-react";

interface Props {
    filename: string;
    size?: number;
    pages?: number;
    chunks?: number;
    characters?: number;
    progress: number;
    processing: boolean;
    completed: boolean;
    processingTime?: number;
}

function formatSize(bytes?: number) {
    if (!bytes) return "0 KB";

    const mb = bytes / 1024 / 1024;

    if (mb < 1) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }

    return `${mb.toFixed(2)} MB`;
}

export default function UploadStatus({
    filename,
    size,
    pages,
    chunks,
    characters,
    progress,
    processing,
    completed,
    processingTime,
}: Props) {
    const metaItems = [
        pages !== undefined && pages !== null ? `${pages} pages` : null,
        chunks !== undefined && chunks !== null ? `${chunks} chunks` : null,
        characters !== undefined && characters !== null
            ? `${characters.toLocaleString()} chars`
            : null,
        processingTime !== undefined && processingTime !== null
            ? `${processingTime}s`
            : null,
    ].filter((item): item is string => item !== null);

    return (
        <div
            className="
                rounded-xl
                border
                border-border
                bg-card
                p-3
                shadow-sm
                transition-all
            "
        >
            {/* Header */}

            <div className="flex items-center gap-2.5">
                <div
                    className="
                        flex
                        h-10
                        w-10
                        shrink-0
                        items-center
                        justify-center
                        rounded-lg
                        bg-primary/10
                    "
                >
                    <FileText className="h-5 w-5 text-primary" />
                </div>

                <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold leading-tight text-foreground">
                        {filename}
                    </p>
                    <p className="mt-0.5 truncate text-xs leading-tight text-muted-foreground">
                        {size !== undefined ? formatSize(size) : "Preparing..."}
                    </p>
                </div>
            </div>

            {/* Upload */}

            {!processing && !completed && (
                <div className="mt-3">
                    <div className="mb-1.5 flex justify-between text-xs text-muted-foreground">
                        <span>Uploading PDF...</span>
                        <span className="font-medium text-foreground">
                            {progress}%
                        </span>
                    </div>

                    <div className="h-1.5 rounded-full bg-muted">
                        <div
                            className="
                                h-full
                                rounded-full
                                bg-primary
                                transition-all
                                duration-300
                            "
                            style={{ width: `${progress}%` }}
                        />
                    </div>
                </div>
            )}

            {/* Processing */}

            {processing && (
                <div className="mt-3 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-foreground">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                        <span>Processing Paper...</span>
                    </div>

                    <div className="space-y-0.5 pl-5 text-xs text-muted-foreground">
                        <p>Extracting text</p>
                        <p>Splitting into chunks</p>
                        <p>Creating embeddings</p>
                        <p>Updating vector database</p>
                    </div>
                </div>
            )}

            {/* Completed */}

            {completed && (
                <div className="mt-2.5 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                        <span>Indexed</span>
                        <span className="text-muted-foreground">&middot;</span>
                        <span className="text-muted-foreground">Ready for AI</span>
                    </div>

                    {metaItems.length > 0 && (
                        <p className="pl-5 text-xs leading-relaxed text-muted-foreground">
                            {metaItems.join("  \u00b7  ")}
                        </p>
                    )}
                </div>
            )}
        </div>
    );
}