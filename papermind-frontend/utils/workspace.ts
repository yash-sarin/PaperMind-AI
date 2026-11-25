import { DocumentInfo } from "@/types/document";
import { Source } from "@/types/source";

import type {
    Flashcard,
    QuizQuestion,
} from "@/types/chat";

export interface Conversation {
    question: string;
    answer: string;
    sources: Source[];

    flashcards?: Flashcard[];
    quizQuestions?: QuizQuestion[];
}

export interface Workspace {

    version: 1;

    papers: DocumentInfo[];

    activePaper: number;

    chats: Record<string, Conversation[]>;

    modes: Record<string, string>;

    selectedPapers: Record<string, string[]>;

}

const STORAGE_KEY = "papermind-workspace";

const NO_DOCUMENT_KEY = "__no_document__";

const DEFAULT_WORKSPACE: Workspace = {

    version: 1,

    papers: [],

    activePaper: 0,

    chats: {},

    modes: {},

    selectedPapers: {},

};

export class WorkspaceStorage {

    static load(): Workspace {

        if (typeof window === "undefined") {

            return DEFAULT_WORKSPACE;

        }

        try {

            const raw = localStorage.getItem(
                STORAGE_KEY
            );

            if (!raw) {

                return DEFAULT_WORKSPACE;

            }

            const workspace = JSON.parse(raw);

            return {

                ...DEFAULT_WORKSPACE,

                ...workspace,

            };

        }

        catch {

            return DEFAULT_WORKSPACE;

        }

    }

    static save(
        workspace: Workspace
    ) {

        if (typeof window === "undefined") {

            return;

        }

        localStorage.setItem(

            STORAGE_KEY,

            JSON.stringify(workspace)

        );

    }

    static clear() {

        localStorage.removeItem(
            STORAGE_KEY
        );

    }

    static getPaperKey(
        paper: DocumentInfo | null
    ) {

        if (!paper) {

            return NO_DOCUMENT_KEY;

        }

        return paper.filepath;

    }

    /**
     * Clear chat for only the selected paper
     */
    static clearChat(
        paper: DocumentInfo | null
    ) {

        if (typeof window === "undefined") {

            return;

        }

        const workspace = this.load();

        const key = this.getPaperKey(paper);

        delete workspace.chats[key];

        this.save(workspace);

    }

    /**
     * Remove persisted chats, modes, and selected-paper entries for papers
     * that no longer exist in the given list.
     *
     * The reserved no-document chat is never touched.
     */
    static prunePapers(
        papers: DocumentInfo[]
    ): void {

        if (typeof window === "undefined") {

            return;

        }

        const workspace = this.load();

        const validKeys = new Set(
            papers.map(
                (paper) => this.getPaperKey(paper)
            )
        );

        for (const key of Object.keys(workspace.chats)) {

            if (
                key !== NO_DOCUMENT_KEY &&
                !validKeys.has(key)
            ) {

                delete workspace.chats[key];

            }

        }

        for (const key of Object.keys(workspace.modes)) {

            if (
                key !== NO_DOCUMENT_KEY &&
                !validKeys.has(key)
            ) {

                delete workspace.modes[key];

            }

        }

        const validPaths = new Set(
            papers.map((paper) => paper.filepath)
        );

        for (const mode of Object.keys(workspace.selectedPapers)) {

            const filtered = workspace.selectedPapers[mode].filter(
                (filepath) => validPaths.has(filepath)
            );

            if (filtered.length === 0) {

                delete workspace.selectedPapers[mode];

            } else {

                workspace.selectedPapers[mode] = filtered;

            }

        }

        this.save(workspace);

    }

    /**
     * Load the persisted multi-paper selection for a mode
     * (e.g. "compare" or "multi").
     *
     * Entries are paper filepaths (WorkspaceStorage.getPaperKey values) and
     * are resolved back to documents by the caller.
     */
    static getSelectedPapers(
        mode: string
    ): string[] {

        if (typeof window === "undefined") {

            return [];

        }

        const workspace = this.load();

        return workspace.selectedPapers[mode] ?? [];

    }

    /**
     * Persist the multi-paper selection for a mode
     * (e.g. "compare" or "multi").
     *
     * Accepts paper filepaths so the stored selection survives restarts
     * and stays aligned with the persisted papers list.
     */
    static setSelectedPapers(
        mode: string,
        filepaths: string[]
    ): void {

        if (typeof window === "undefined") {

            return;

        }

        const workspace = this.load();

        workspace.selectedPapers[mode] =
            Array.from(new Set(filepaths));

        this.save(workspace);

    }

}