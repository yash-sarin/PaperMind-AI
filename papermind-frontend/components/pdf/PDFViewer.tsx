"use client";

import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import { ChevronLeft, ChevronRight, FileText, Loader2, ZoomIn, ZoomOut } from "lucide-react";

import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { getApiUrl } from "@/services/api";

pdfjs.GlobalWorkerOptions.workerSrc = `/pdf-worker.mjs?v=${pdfjs.version}`;

interface Props {
    filename?: string;
    fileUrl: string | null;
    page: number;
    onPageChange: (page: number) => void;
}

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 3;
const ZOOM_STEP = 0.1;
// The measured viewport already excludes padding. Reserve the paper wrapper's padding.
const PAGE_PADDING = 16;
const CONTROL = "inline-flex shrink-0 items-center justify-center rounded-lg border border-border bg-card px-2 py-1.5 text-sm font-medium hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-40";

function resolvePdfFileUrl(fileUrl: string): string {
    try {
        const base = new URL(getApiUrl());
        const url = new URL(fileUrl, base);
        return url.pathname.startsWith("/uploads/")
            ? new URL(url.pathname + url.search, base.origin).toString()
            : url.toString();
    } catch {
        return fileUrl;
    }
}

function clampScale(scale: number): number {
    return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, scale));
}

export default function PDFViewer({ filename, fileUrl, page, onPageChange }: Props) {
    const [numPages, setNumPages] = useState(0);
    const [loadError, setLoadError] = useState(false);
    const [zoomMode, setZoomMode] = useState<"width" | "page" | "manual">("width");
    const [manualZoom, setManualZoom] = useState(1);
    const [pageSize, setPageSize] = useState({ width: 0, height: 0 });
    const [viewport, setViewport] = useState({ width: 0, height: 0 });
    const viewportRef = useRef<HTMLDivElement>(null);
    const currentPage = Math.min(page, numPages || page);

    useEffect(() => {
        const node = viewportRef.current;
        if (!node) return;
        const observer = new ResizeObserver(entries => {
            const { width, height } = entries[0].contentRect;
            if (width > 0 && height > 0) setViewport({ width, height });
        });
        observer.observe(node);
        return () => observer.disconnect();
    }, []);

    useEffect(() => {
        if (viewportRef.current) viewportRef.current.scrollTop = 0;
    }, [currentPage]);

    const widthScale = viewport.width > 0 && pageSize.width > 0
        ? (viewport.width - PAGE_PADDING) / pageSize.width : 1;
    const heightScale = viewport.height > 0 && pageSize.height > 0
        ? (viewport.height - PAGE_PADDING) / pageSize.height : 1;
    const scale = zoomMode === "manual" ? manualZoom
        : clampScale(zoomMode === "page" ? Math.min(widthScale, heightScale) : widthScale);

    function stepZoom(delta: number) {
        setManualZoom(clampScale(Math.round((scale + delta) * 100) / 100));
        setZoomMode("manual");
    }

    const panel = "flex h-full min-h-0 min-w-0 flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm";

    if (!fileUrl) {
        return (
            <div className={panel}>
                <h2 className="border-b border-border px-3 py-2.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">PDF</h2>
                <div className="flex flex-1 flex-col items-center justify-center gap-3 px-4 text-center">
                    <FileText size={30} className="text-primary" aria-hidden="true" />
                    <p className="text-sm text-muted-foreground">Select a PDF in the Library.</p>
                </div>
            </div>
        );
    }

    return (
        <div className={panel}>
            <div className="shrink-0 border-b border-border px-2.5 py-2.5 sm:px-3">
                <div className="flex min-w-0 items-center gap-2">
                    <FileText size={16} className="shrink-0 text-primary" aria-hidden="true" />
                    <h2 className="shrink-0 text-xs font-semibold uppercase tracking-wide text-muted-foreground">PDF</h2>
                    <span className="min-w-0 truncate text-sm font-medium" title={filename}>{filename}</span>
                </div>
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1" aria-label="PDF page navigation">
                        <button type="button" className={CONTROL} aria-label="Previous page" title="Previous page"
                            disabled={currentPage <= 1 || !numPages} onClick={() => onPageChange(currentPage - 1)}>
                            <ChevronLeft size={16} aria-hidden="true" />
                        </button>
                        <span aria-live="polite" className="whitespace-nowrap px-1 text-xs tabular-nums">Page {currentPage} of {numPages || "–"}</span>
                        <button type="button" className={CONTROL} aria-label="Next page" title="Next page"
                            disabled={currentPage >= numPages} onClick={() => onPageChange(currentPage + 1)}>
                            <ChevronRight size={16} aria-hidden="true" />
                        </button>
                    </div>
                    <div className="flex items-center gap-1" aria-label="PDF zoom controls">
                        <button type="button" className={CONTROL} title="Zoom out" aria-label="Zoom out"
                            disabled={!numPages || scale <= MIN_ZOOM} onClick={() => stepZoom(-ZOOM_STEP)}>
                            <ZoomOut size={16} aria-hidden="true" />
                        </button>
                        <span className="w-9 text-center text-xs tabular-nums">{Math.round(scale * 100)}%</span>
                        <button type="button" className={CONTROL} title="Zoom in" aria-label="Zoom in"
                            disabled={!numPages || scale >= MAX_ZOOM} onClick={() => stepZoom(ZOOM_STEP)}>
                            <ZoomIn size={16} aria-hidden="true" />
                        </button>
                        <button type="button" className={CONTROL} disabled={!numPages}
                            onClick={() => setZoomMode(zoomMode === "page" ? "width" : "page")}>
                            {zoomMode === "page" ? "Fit width" : "Fit page"}
                        </button>
                    </div>
                </div>
            </div>
            <div ref={viewportRef} role="region" aria-label="PDF pages" tabIndex={0}
                className="min-h-0 flex-1 overflow-auto bg-muted/40 p-2">
                {loadError ? (
                    <p role="alert" className="p-4 text-center text-sm text-destructive">Couldn’t load this PDF.</p>
                ) : (
                    <Document file={resolvePdfFileUrl(fileUrl)}
                        className="flex w-max min-w-full justify-center"
                        loading={<p className="flex items-center gap-2 p-4 text-sm text-muted-foreground"><Loader2 size={16} className="animate-spin" /> Loading PDF…</p>}
                        onLoadError={() => setLoadError(true)}
                        onLoadSuccess={document => setNumPages(document.numPages)}>
                        <div className="h-fit rounded-xl bg-white p-2 shadow-md">
                            <Page pageNumber={currentPage} scale={scale} onLoadSuccess={loadedPage => {
                                const { originalWidth: width, originalHeight: height } = loadedPage;
                                setPageSize(previous => previous.width === width && previous.height === height ? previous : { width, height });
                            }} />
                        </div>
                    </Document>
                )}
            </div>
        </div>
    );
}
