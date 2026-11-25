"use client";

import { BookOpen, Brain, Check, ClipboardCheck, Files, FileSearch, Scale, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

export type AIMode = "chat" | "summary" | "compare" | "multi" | "notebook" | "flashcards" | "quiz" | "review";

interface AIModeItem {
    id: AIMode;
    label: string;
    icon?: ReactNode;
    placeholder: string;
}

export const MODES: AIModeItem[] = [
    { id: "chat", label: "Chat", placeholder: "Ask anything about your papers..." },
    { id: "summary", label: "Research Summary", icon: <Sparkles size={17} />, placeholder: "Generate a complete paper summary..." },
    { id: "compare", label: "Compare Papers", icon: <Scale size={17} />, placeholder: "Compare two research papers..." },
    { id: "multi", label: "Multi-PDF Chat", icon: <Files size={17} />, placeholder: "Chat across all uploaded papers..." },
    { id: "notebook", label: "Study Guide", icon: <BookOpen size={17} />, placeholder: "Generate a study guide from this paper..." },
    { id: "flashcards", label: "Flashcards", icon: <Brain size={17} />, placeholder: "Generate study flashcards from this paper..." },
    { id: "quiz", label: "Quiz", icon: <ClipboardCheck size={17} />, placeholder: "Generate a quiz from this paper..." },
    { id: "review", label: "Review Paper", icon: <FileSearch size={17} />, placeholder: "Review this research paper..." },
];

const RELEASED_TOOLS = new Set<AIMode>(["notebook", "flashcards", "quiz"]);
const TOOLS = MODES.filter(item => RELEASED_TOOLS.has(item.id));

export function isAvailableMode(mode: string | undefined): mode is AIMode {
    return mode === "chat" || TOOLS.some(tool => tool.id === mode);
}

interface Props {
    open: boolean;
    mode: AIMode;
    onClose: () => void;
    onModeChange: (mode: AIMode) => void;
}

export default function AIModeMenu({ open, mode, onClose, onModeChange }: Props) {
    if (!open) return null;

    return (
        <div id="ai-tool-launcher" role="group" aria-label="AI tools"
            className="absolute inset-x-0 bottom-full z-40 mb-2 max-h-[min(45dvh,24rem)] max-w-md overflow-y-auto rounded-xl border border-border bg-card p-2 shadow-xl">
            <p className="px-2 pb-2 pt-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">AI tools</p>
            <div className="grid grid-cols-2 gap-1.5">
                {TOOLS.map(item => (
                    <button key={item.id} type="button" aria-pressed={mode === item.id}
                        onClick={() => { onModeChange(item.id); onClose(); }}
                        className="flex min-w-0 items-center gap-2 rounded-lg border border-border/70 p-2 text-left text-sm font-medium hover:border-primary/40 hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring aria-pressed:bg-primary/10 sm:p-2.5">
                        <span className="shrink-0 text-primary" aria-hidden="true">{item.icon}</span>
                        <span className="min-w-0 flex-1 leading-tight">{item.label}</span>
                        {mode === item.id && <Check size={14} className="shrink-0 text-primary" aria-hidden="true" />}
                    </button>
                ))}
            </div>
        </div>
    );
}
