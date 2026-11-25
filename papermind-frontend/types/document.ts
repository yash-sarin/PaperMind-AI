export interface DocumentInfo {

    filename: string;

    filepath: string;

    file_url: string;

    size: number;

    pages: number;

    characters: number;

    chunk_count: number;

    preview: string;

    processing_time?: number;

    indexed?: boolean;

}