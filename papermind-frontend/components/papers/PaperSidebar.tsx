"use client";

import {
    RefObject,
    useState,
} from "react";

import {
    FileText,
    Plus,
    Trash2,
    CheckCircle2,
} from "lucide-react";

import { toast } from "react-hot-toast";

import UploadStatus from "@/components/upload/UploadStatus";

import { deleteDocument, uploadDocument } from "@/services/upload";

import { DocumentInfo } from "@/types/document";

interface Props {
    papers: DocumentInfo[];
    activePaper: number;
    onSelect: (index: number) => void;
    onDelete: (filepath: string) => void;
    onUpload: (document: DocumentInfo) => void;
    fileInputRef: RefObject<HTMLInputElement | null>;
    openUploadPicker: () => void;
}

export default function PaperSidebar({
    papers,
    activePaper,
    onSelect,
    onDelete,
    onUpload,
    fileInputRef,
    openUploadPicker,
}: Props) {

    const [uploading, setUploading] = useState(false);
    const [processing, setProcessing] = useState(false);
    const [progress, setProgress] = useState(0);
    const [deleting, setDeleting] = useState(false);
    const [uploadData, setUploadData] = useState<DocumentInfo | null>(null);

    const selectedPaper = papers[activePaper] ?? null;

    async function handleDelete(paper: DocumentInfo) {
        if (deleting || uploading || processing) return;
        if (!window.confirm(`Delete "${paper.filename}" and remove it from the index?`)) return;

        setDeleting(true);
        try {
            await deleteDocument(paper.filename);
            onDelete(paper.filepath);
            toast.success("PDF deleted.");
        } catch (error) {
            toast.error(error instanceof Error ? error.message : "Could not delete the PDF.");
        } finally {
            setDeleting(false);
        }
    }

    async function handleFile(file: File) {

        try {

            setUploading(true);
            setProcessing(false);
            setProgress(0);
            setUploadData(null);

            const result = await uploadDocument(
                file,
                (percent) => setProgress(percent)
            );

            setUploading(false);
            setProcessing(true);

            setUploadData(result.data);

            onUpload(result.data);

            setProcessing(false);

            toast.success("Paper uploaded successfully!");

        } catch (error) {

            console.error(error);

            toast.error("Upload failed.");

            setUploading(false);
            setProcessing(false);

        }

    }

    return (

        <aside
            className="
                flex
                h-full
                flex-col
                overflow-hidden
                rounded-2xl
                border
                border-border
                bg-card
                shadow-sm
            "
        >

            <input
                hidden
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                disabled={deleting}
                onChange={(e) => {

                    const file = e.target.files?.[0];

                    if (file) {

                        handleFile(file);

                    }

                    e.target.value = "";

                }}
            />

            {/* Header */}

            <div className="flex items-center justify-between border-b border-border px-3.5 py-2.5">

                <div className="flex items-center gap-2">

                    <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        Library
                    </h2>

                    <span className="rounded-md bg-muted px-1.5 py-0.5 text-[10px] font-semibold text-foreground">
                        {papers.length}
                    </span>

                </div>

                <button
                    onClick={openUploadPicker}
                    className="
                        inline-flex
                        items-center
                        gap-1
                        rounded-md
                        bg-primary
                        px-2.5
                        py-1
                        text-xs
                        font-medium
                        text-primary-foreground
                        shadow-xs
                        transition-colors
                        hover:bg-primary/90
                    "
                >
                    <Plus size={13} />
                    <span>Upload</span>
                </button>

            </div>

            {/* Upload Status */}

            {(uploading || processing || uploadData) && (

                <div className="border-b border-border p-4">

                    <UploadStatus
                        filename={
                            selectedPaper?.filename ?? uploadData?.filename ??
                            "Uploading..."
                        }
                        size={selectedPaper?.size ?? uploadData?.size}
                        pages={selectedPaper?.pages ?? uploadData?.pages}
                        chunks={selectedPaper?.chunk_count ?? uploadData?.chunk_count}
                        characters={selectedPaper?.characters ?? uploadData?.characters}
                        progress={progress}
                        processing={processing}
                        completed={
                            !!uploadData &&
                            !processing &&
                            progress === 100
                        }
                        processingTime={
                            selectedPaper?.processing_time ?? uploadData?.processing_time
                        }
                    />

                </div>

            )}

            {/* Library */}

            <div className="flex-1 overflow-y-auto p-3 space-y-1.5">

                {

                    papers.length === 0 && (

                        <div
                            className="
                                rounded-2xl
                                border-2
                                border-dashed
                                border-border
                                bg-muted/40
                                p-6
                                text-center
                            "
                        >

                            <FileText
                                className="mx-auto mb-3 text-muted-foreground"
                                size={36}
                            />

                            <h3 className="text-sm font-semibold text-foreground">

                                No papers yet

                            </h3>

                            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">

                                Upload a paper to start researching.

                            </p>

                        </div>

                    )

                }

                {

                    papers.map((paper, index) => {

                        const active = activePaper === index;

                        return (

                            <div
                                key={index}
                                onClick={() => onSelect(index)}
                                className={`
                                    cursor-pointer
                                    rounded-lg
                                    border
                                    p-3
                                    transition-colors
                                    duration-150

                                    ${
                                        active
                                            ? "border-primary bg-primary/10 shadow-sm"
                                            : "border-border hover:border-primary/40 hover:bg-muted"
                                    }
                                `}
                            >

                                <div className="flex justify-between gap-2">

                                    <div className="flex min-w-0 gap-2">

                                        <div
                                            className="
                                                flex
                                                h-12
                                                w-12
                                                items-center
                                                justify-center
                                                rounded-lg
                                                bg-primary/10
                                            "
                                        >

                                            <FileText
                                                className="text-primary"
                                                size={22}
                                            />

                                        </div>

                                        <div className="min-w-0">

                                            <h3 className="truncate font-semibold">

                                                {paper.filename}

                                            </h3>

                                            <p className="mt-1 text-sm text-muted-foreground">

                                                {paper.pages} pages

                                            </p>

                                            <div className="mt-3 flex items-center gap-2 text-xs text-emerald-600 dark:text-emerald-400">

                                                <CheckCircle2 size={14} />

                                                Indexed

                                            </div>

                                        </div>

                                    </div>

                                    <button
                                        type="button"
                                        aria-label={`Delete ${paper.filename}`}
                                        disabled={deleting || uploading || processing}
                                        onClick={(e) => {

                                            e.stopPropagation();

                                            void handleDelete(paper);

                                        }}
                                        className="
                                            rounded-lg
                                            p-2
                                            text-muted-foreground
                                            transition
                                            hover:bg-destructive/10
                                            hover:text-destructive
                                            disabled:opacity-50
                                        "
                                    >

                                        <Trash2 size={16} />

                                    </button>

                                </div>

                            </div>

                        );

                    })

                }

            </div>

        </aside>

    );

}
