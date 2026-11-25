"use client";

import { useState } from "react";
import {
    Sparkles,
    Settings,
    User,
    AlertCircle,
    Loader2,
} from "lucide-react";

import SettingsDialog from "@/components/settings/SettingsDialog";
import { useHealth } from "@/hooks/useHealth";

export default function Header() {
    const [settingsOpen, setSettingsOpen] = useState(false);

    const {
        data: health,
        isFetching,
        isError,
    } = useHealth();

    const checking = isFetching && health === undefined && !isError;
    const healthy = health?.status === "healthy";

    return (
        <>
            <header className="sticky top-0 z-50 h-14 border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
                <div className="mx-auto flex h-full max-w-[1700px] items-center justify-between gap-4 px-4 sm:px-6">
                    {/* Brand */}
                    <div className="flex items-center gap-2.5">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-none">
                            <Sparkles size={16} />
                        </div>
                        <div className="flex items-baseline gap-2">
                            <span className="text-sm font-semibold tracking-tight text-foreground">
                                PaperMind
                            </span>
                            <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary">
                                AI
                            </span>
                        </div>
                    </div>

                    {/* Status & Actions */}
                    <div className="flex items-center gap-2 sm:gap-3">
                        {/* Backend Status indicator */}
                        <div className="hidden items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground sm:flex">
                            {checking ? (
                                <>
                                    <Loader2 size={12} className="animate-spin text-amber-500" />
                                    <span>Connecting...</span>
                                </>
                            ) : healthy ? (
                                <>
                                    <span className="relative flex h-2 w-2">
                                        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                                        <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
                                    </span>
                                    <span className="text-[11px] font-medium text-foreground">
                                        Ollama Ready
                                    </span>
                                </>
                            ) : (
                                <>
                                    <AlertCircle size={12} className="text-destructive" />
                                    <span className="text-[11px] font-medium text-destructive">
                                        Offline
                                    </span>
                                </>
                            )}
                        </div>

                        {/* Settings Button */}
                        <button
                            type="button"
                            onClick={() => setSettingsOpen(true)}
                            aria-label="Open settings"
                            className="flex h-8 w-8 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        >
                            <Settings size={15} />
                        </button>

                        {/* User pill */}
                        <div className="flex items-center gap-2 rounded-md border border-border bg-card px-2 py-1">
                            <div className="flex h-6 w-6 items-center justify-center rounded-full bg-muted text-muted-foreground">
                                <User size={13} />
                            </div>
                            <span className="hidden text-xs font-medium text-foreground sm:inline">
                                Researcher
                            </span>
                        </div>
                    </div>
                </div>
            </header>

            <SettingsDialog
                open={settingsOpen}
                onOpenChange={setSettingsOpen}
            />
        </>
    );
}
