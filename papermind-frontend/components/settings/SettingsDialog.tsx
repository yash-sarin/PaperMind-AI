"use client";

import { useEffect, useRef, useState } from "react";
import { useTheme } from "next-themes";
import * as Dialog from "@radix-ui/react-dialog";
import { X, Trash2, RotateCcw } from "lucide-react";

import SelectField from "@/components/ui/SelectField";
import SliderField from "@/components/ui/SliderField";
import SwitchField from "@/components/ui/SwitchField";

import { WorkspaceStorage } from "@/utils/workspace";

interface Props {
    open: boolean;
    onOpenChange: (open: boolean) => void;
}

export default function SettingsDialog({
    open,
    onOpenChange,
}: Props) {

    const { theme, setTheme } = useTheme();

    const [model, setModel] = useState("llama3.2");

    const [temperature, setTemperature] = useState(0.3);

    const [chunks, setChunks] = useState(5);

    const [similarity, setSimilarity] = useState(0.75);

    const [streaming, setStreaming] = useState(true);

    const models = [
        {
            label: "Llama 3.2 (Recommended)",
            value: "llama3.2",
        },
        {
            label: "Mistral",
            value: "mistral",
        },
        {
            label: "Gemma 3",
            value: "gemma3",
        },
    ];

    const themes = [
        {
            label: "Light",
            value: "light",
        },
        {
            label: "Dark",
            value: "dark",
        },
        {
            label: "System",
            value: "system",
        },
    ];

const saveSettings = () => {

    const settings = {
        model,
        temperature,
        chunks,
        similarity,
        streaming,
        theme,
    };

    localStorage.setItem(
        "papermind-settings",
        JSON.stringify(settings)
    );

    onOpenChange(false);

};

/**
 * Clears every persisted chat conversation. Papers, modes and
 * selections are kept; nothing is deleted on the backend.
 */
const clearChatHistory = () => {

    const confirmed = window.confirm(
        "Clear all chat history for every paper? Uploaded papers are kept."
    );

    if (!confirmed) return;

    const workspace =
        WorkspaceStorage.load();

    workspace.chats = {};

    WorkspaceStorage.save(workspace);

    // Re-read the cleared workspace consistently.
    window.location.reload();

};

/**
 * Resets the whole local workspace (papers list, chats, modes,
 * selections). Uploaded files on the server are NOT deleted.
 */
const resetWorkspace = () => {

    const confirmed = window.confirm(
        "Reset the entire workspace? The paper library, chat history, modes and selections will be cleared. Server-side files are NOT deleted."
    );

    if (!confirmed) return;

    WorkspaceStorage.clear();

    window.location.reload();

};

// Restores persisted settings exactly once on mount.
//
// This must never re-run when the theme changes: next-themes recreates
// its `setTheme` callback on every theme state change, so an effect that
// depends on it re-runs on each switch and would immediately re-apply the
// value persisted in `papermind-settings` - silently reverting the theme
// the user just picked (the theme never appears to change).
const restoredRef = useRef(false);

useEffect(() => {

    if (restoredRef.current) return;

    const timer = setTimeout(() => {

        restoredRef.current = true;

        const saved = localStorage.getItem("papermind-settings");

        if (!saved) return;

        try {

            const settings = JSON.parse(saved);

            setModel(settings.model ?? "llama3.2");
            setTemperature(settings.temperature ?? 0.3);
            setChunks(settings.chunks ?? 5);
            setSimilarity(settings.similarity ?? 0.75);
            setStreaming(settings.streaming ?? true);
            if (settings.theme) {
                setTheme(settings.theme);
            }

        } catch (error) {

            console.error("Failed to load settings:", error);

        }

    }, 0);

    return () => clearTimeout(timer);

}, [setTheme]);

    return (
        <Dialog.Root open={open} onOpenChange={onOpenChange}>
            <Dialog.Portal>
                <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm" />

                <Dialog.Content
                    className="
fixed
left-1/2
top-1/2
z-50
w-[95vw]
max-w-3xl
max-h-[90vh]
-translate-x-1/2
-translate-y-1/2
overflow-y-auto
rounded-2xl
bg-card
border
border-border
p-8
shadow-2xl
"
                >
                    <div className="mb-6 flex items-center justify-between">
                        <Dialog.Title className="text-2xl font-bold">
                            ⚙️ Settings
                        </Dialog.Title>

                        <Dialog.Close className="rounded-lg p-2 hover:bg-muted">
                            <X size={20} />
                        </Dialog.Close>
                    </div>

                    <div className="space-y-8">

    {/* AI Configuration */}

    <section className="space-y-6">

        <div>

            <h3 className="text-lg font-semibold">
                🤖 AI Configuration
            </h3>

            <p className="mt-1 text-sm text-muted-foreground">
                Configure how PaperMind AI generates responses.
            </p>

        </div>

        <SelectField
            label="AI Model"
            description="Select the Ollama model used to answer your questions. Different models vary in speed, memory usage and reasoning quality."
            value={model}
            onChange={setModel}
            options={models}
        />

        <SliderField
            label="Temperature"
            description="Controls how creative the AI is. Lower values produce more factual answers while higher values increase creativity."
            value={temperature}
            onChange={setTemperature}
            min={0}
            max={1}
            step={0.1}
            leftLabel="Precise"
            rightLabel="Creative"
            recommended="0.2–0.3 is ideal for research papers and technical documents."
        />

        <SliderField
            label="Retrieved Chunks"
            description="Number of document chunks retrieved before the AI generates an answer."
            value={chunks}
            onChange={setChunks}
            min={1}
            max={10}
            step={1}
            recommended="5 is a good balance between speed and context."
        />

        <SliderField
            label="Similarity Threshold"
            description="Controls how relevant a document section must be before it is included in the AI context."
            value={similarity}
            onChange={setSimilarity}
            min={0.1}
            max={1}
            step={0.05}
            recommended="0.70–0.80 works well for most research tasks."
        />

        <SwitchField
            label="Stream Responses"
            description="Display answers as they are generated instead of waiting for the complete response."
            checked={streaming}
            onChange={setStreaming}
        />

        <p className="rounded-xl border border-border bg-muted p-3 text-xs leading-5 text-muted-foreground">
            Model, temperature, similarity and streaming are saved locally for convenience.
            The running backend manages the actual model and sampling parameters, so these
            preferences do not change server behavior yet. Retrieved chunks also stays a
            local preference until it is wired into chat requests.
        </p>

    </section>

    <hr />

    {/* Appearance */}

    <section className="space-y-6">

        <div>

            <h3 className="text-lg font-semibold">
                🎨 Appearance
            </h3>

            <p className="mt-1 text-sm text-muted-foreground">
                Customize how PaperMind AI looks.
            </p>

        </div>

        <SelectField
    label="Theme"
    description="Choose the appearance of the application."
    value={theme ?? "system"}
    onChange={(value) => {

        // next-themes owns the active CSS theme: calling setTheme
        // applies the DOM class immediately (light / dark / system).
        setTheme(value as "light" | "dark" | "system");

        // Keep the papermind-settings store in sync right away so a
        // reload restores this exact choice even without pressing Save.
        try {

            const saved = JSON.parse(
                localStorage.getItem("papermind-settings") ?? "{}"
            );

            localStorage.setItem(
                "papermind-settings",
                JSON.stringify({ ...saved, theme: value })
            );

        } catch {

            // Malformed persisted settings must never block the switch.

        }

    }}
    options={themes}
/>

    </section>

    <hr />

    {/* Workspace */}

    <section className="space-y-4">

        <div>

            <h3 className="text-lg font-semibold text-red-600">
                ⚠ Workspace
            </h3>

            <p className="mt-1 text-sm text-muted-foreground">
                Manage your local workspace.
            </p>

        </div>

        <button
            onClick={clearChatHistory}
            className="
                flex
                w-full
                items-center
                gap-2
                rounded-xl
                border
                border-red-200
                px-4
                py-3
                text-red-600
                transition
                hover:bg-red-50
            "
        >
            <Trash2 size={18} />

            Clear Chat History

        </button>

        <button
            onClick={resetWorkspace}
            className="
                flex
                w-full
                items-center
                gap-2
                rounded-xl
                border
                border-amber-200
                px-4
                py-3
                text-amber-700
                transition
                hover:bg-amber-50
            "
        >
            <RotateCcw size={18} />

            Reset Workspace

        </button>

    </section>

    <div className="flex justify-end gap-3 pt-4">

        <Dialog.Close asChild>

            <button
                className="
                    rounded-xl
                    border
                    px-5
                    py-2.5
                    transition
                    hover:bg-muted
                "
            >
                Cancel
            </button>

        </Dialog.Close>

        <button
    onClick={saveSettings}
    className="
        rounded-xl
        bg-indigo-600
        px-6
        py-2.5
        font-medium
        text-white
        transition
        hover:bg-indigo-700
    "
>
    Save Settings
</button>

    </div>
                    </div>
                </Dialog.Content>
            </Dialog.Portal>
        </Dialog.Root>
    );
}