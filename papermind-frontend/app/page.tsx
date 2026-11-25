"use client";

import {
    useEffect,
    useRef,
    useState,
} from "react";

import dynamic from "next/dynamic";

import Header from "@/components/layout/Header";
import PaperSidebar from "@/components/papers/PaperSidebar";
import ChatCard from "@/components/chat/ChatCard";
import { AIMode } from "@/components/chat/AIModeMenu";

import { DocumentInfo } from "@/types/document";

import {
    WorkspaceStorage,
} from "@/utils/workspace";

const PDFViewer = dynamic(
    () => import("@/components/pdf/PDFViewer"),
    {
        ssr: false,
    }
);

const PANELS = ["Library", "Chat", "PDF"] as const;

export default function Home() {

    const [papers, setPapers] =
        useState<DocumentInfo[]>([]);

    const [activePaper, setActivePaper] =
        useState(0);

    const [mode, setMode] =
        useState<AIMode>("chat");

    const [panel, setPanel] = useState<(typeof PANELS)[number]>("Chat");
    const [pdfPage, setPdfPage] = useState(1);

    const fileInputRef =
        useRef<HTMLInputElement>(null);

    // Set once the persisted workspace has been applied on mount.
    const hydratedRef =
        useRef(false);

    const activeDocument =
        papers[activePaper] ?? null;

    /*
    -----------------------------------------
    Restore Workspace
    -----------------------------------------
    */

    useEffect(() => {

        const workspace =
            WorkspaceStorage.load();

        const timer = setTimeout(() => {

            hydratedRef.current = true;

            setPapers(
                workspace.papers
            );

            setActivePaper(
                workspace.activePaper
            );

        }, 0);

        return () => clearTimeout(timer);

    }, []);

    /*
    -----------------------------------------
    Save Workspace
    -----------------------------------------
    */

    useEffect(() => {

        // Do not persist before the persisted workspace has been applied
        // on mount (a fresh mount must never clobber stored papers with an
        // empty initial state).
        if (!hydratedRef.current) return;

        const workspace =
            WorkspaceStorage.load();

        WorkspaceStorage.save({

            ...workspace,

            papers,

            activePaper,

        });

    }, [

        papers,

        activePaper,

    ]);

    function openUploadPicker() {

        fileInputRef.current?.click();

    }

    function handleUpload(
        document: DocumentInfo
    ) {

        setPdfPage(1);

        setPapers(previous => {

            const updated = [

                ...previous,

                document,

            ];

            setActivePaper(
                updated.length - 1
            );

            return updated;

        });

    }

    function handleDelete(
        filepath: string
    ) {

        // Identity-based removal (never array indexes).
        const index =
            papers.findIndex(
                (paper) =>
                    paper.filepath === filepath
            );

        if (index === -1) return;

        const updated =
            papers.filter(
                (paper) =>
                    paper.filepath !== filepath
            );

        // Active-paper correction based on the pre-delete index:
        // deleting the active paper selects the next one (or the new
        // last); deleting a paper before the active one shifts it back.
        let nextActive = activePaper;

        if (updated.length === 0) {

            nextActive = 0;

            setPdfPage(1);

        } else if (index < activePaper) {

            nextActive = activePaper - 1;

        } else if (index === activePaper) {

            setPdfPage(1);

            nextActive = Math.min(
                activePaper,
                updated.length - 1
            );

        }

        setPapers(updated);

        setActivePaper(nextActive);

        // Authoritative cleanup: orphaned chats, modes and selected-paper
        // memberships for the removed filepath are pruned here.
        WorkspaceStorage.prunePapers(updated);

    }

    function selectLibraryPaper(index: number) {
        if (index !== activePaper) setPdfPage(1);
        setActivePaper(index);
    }

    function openPaperSource(filepath: string, page: number) {
        const index = papers.findIndex(paper => paper.filepath === filepath);
        if (index < 0) return;
        setActivePaper(index);
        setPdfPage(page);
        setPanel("PDF");
    }

    return (
        <>
            <Header />

            <main className="flex h-[calc(100dvh-56px)] flex-col gap-2 overflow-hidden bg-muted/40 p-2 sm:p-3 dark:bg-background">
                <nav aria-label="Workspace panels" className="grid shrink-0 grid-cols-3 gap-1 rounded-xl border border-border bg-card p-1 lg:hidden">
                    {PANELS.map(name => (
                        <button key={name} type="button" aria-pressed={panel === name}
                            onClick={() => setPanel(name)}
                            className="rounded-lg px-2 py-1.5 text-sm font-medium text-muted-foreground hover:bg-muted aria-pressed:bg-primary/10 aria-pressed:text-primary">
                            {name}
                        </button>
                    ))}
                </nav>

                <div className="grid min-h-0 min-w-0 flex-1 grid-rows-[minmax(0,1fr)] gap-2.5 lg:grid-cols-[minmax(160px,1fr)_minmax(0,1.85fr)_minmax(0,1.65fr)]">

                    {/* Paper Library */}

                    <section aria-label="Library workspace" className={`min-h-0 min-w-0 ${panel === "Library" ? "block" : "hidden"} lg:block`}>

                        <PaperSidebar
                            papers={papers}
                            activePaper={activePaper}
                            onSelect={selectLibraryPaper}
                            onDelete={handleDelete}
                            onUpload={handleUpload}
                            fileInputRef={fileInputRef}
                            openUploadPicker={openUploadPicker}
                        />

                    </section>

                    {/* Center: Workspace — large central canvas */}
                    <section aria-label="Chat workspace" className={`min-h-0 min-w-0 ${panel === "Chat" ? "block" : "hidden"} lg:block`}>

                        <ChatCard
                            document={activeDocument}
                            papers={papers}
                            mode={mode}
                            setMode={setMode}
                            onSelectPaper={openPaperSource}
                        />

                    </section>

                    <section aria-label="PDF workspace" className={`min-h-0 min-w-0 ${panel === "PDF" ? "block" : "hidden"} lg:block`}>
                        <PDFViewer
                            key={activeDocument?.filepath}
                            filename={activeDocument?.filename}
                            fileUrl={activeDocument?.file_url ?? null}
                            page={pdfPage}
                            onPageChange={setPdfPage}
                        />
                    </section>

                </div>

            </main>

        </>
    );

}
