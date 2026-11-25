import type { Source } from "@/types/source";

function hasPage(source: Source): source is Source & { page: number } {
    return typeof source.page === "number" &&
        Number.isSafeInteger(source.page) && source.page > 0;
}

function normalized(text: string): string {
    return text.normalize("NFKC").toLowerCase()
        .replace(/[\s\p{Dash_Punctuation}]+/gu, " ").trim();
}

export function resolveResponseCitations(answer: string, sources: Source[]): string {
    if (sources.length === 1 && hasPage(sources[0])) {
        return answer.replace(/Page:\s*Not specified/gi, "Page: " + sources[0].page);
    }
    if (!sources.length || new Set(sources.map(source => source.filename)).size !== 1) {
        return answer;
    }

    // Resolve a missing page only when one retrieved page defines the acronym.
    return answer.replace(
        /^([ \t]*[-*]?[ \t]*Claim:[ \t]+([A-Z][A-Z0-9]{1,15}) stands for ([\p{L}\p{N}\p{Dash_Punctuation} ]+?)[.!]?[ \t]*\r?\n(?:[ \t]*[-*]?[ \t]*(?:Document|Section):[^\r\n]*\r?\n){0,2}[ \t]*[-*]?[ \t]*Page:[ \t]*)Not specified(?=[ \t]*$)/gmu,
        (original, prefix: string, acronym: string, expansion: string) => {
            const definition = normalized(expansion + " (" + acronym + ")");
            const pages = new Set(sources.filter(hasPage)
                .filter(source => normalized(source.preview ?? "").includes(definition))
                .map(source => source.page));
            return pages.size === 1 ? prefix + [...pages][0] : original;
        },
    );
}

export function responseExportText(answer: string, sources: Source[]): string {
    const entries = new Set<string>();
    for (const source of sources) {
        if (!source.filename) continue;
        const fields = [source.filename];
        if (hasPage(source)) fields.push("Page " + source.page);
        if (source.section) fields.push("Section: " + source.section);
        if (source.preview?.trim()) fields.push(source.preview.trim());
        entries.add(fields.join("\n"));
    }
    return entries.size ? answer.trimEnd() + "\n\n# Sources\n\n" + [...entries].join("\n\n") : answer;
}
