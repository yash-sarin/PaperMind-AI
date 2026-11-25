export interface Source {
    filename: string;
    page?: number;
    section?: string;
    chunk_number: number;
    preview?: string;
    score: number;
}

/**
 * Resolves a backend source `filename` to the filepath identity of a
 * loaded paper, or undefined when no loaded paper matches.
 *
 * Lets the Sources component route a source click to the correct uploaded
 * document via the existing paper registry, without exposing the full
 * registry or using array indexes as document identity.
 */
export type SourcePaperResolver = (
    filename: string
) => string | undefined;