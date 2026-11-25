import axios from "axios";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

/**
 * Single source of truth for the API origin.
 *
 * Used for the axios client, the streaming chat URL, and PDF file URL
 * host remapping so every request to the backend derives from one value.
 */
export function getApiUrl(): string {
    return API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";
}

const api = axios.create({
    baseURL: getApiUrl(),
    headers: {
        "Content-Type": "application/json",
    },
    // Finite ceiling for the non-streaming AI modes (summary, notebook,
    // review, quiz, flashcards, compare, multi-chat). These are long CPU
    // inference calls, so this must stay generous enough to let a real
    // generation finish; it exists so a wedged request surfaces an error
    // instead of holding a socket until the browser's per-host connection
    // pool is exhausted. Streaming chat uses fetch directly and is
    // unaffected by this value.
    timeout: 30 * 60 * 1000,
});

api.interceptors.response.use(

    (response) => response,

    (error) => {

        if (!error.response) {

            return Promise.reject(
                new Error(
                    "🔌 Cannot connect to the backend server."
                )
            );

        }

        const detail =
            error.response.data?.detail;

        if (detail) {

            return Promise.reject(
                new Error(detail)
            );

        }

        return Promise.reject(
            new Error(
                `Server Error (${error.response.status})`
            )
        );

    }

);

export default api;