import api from "./api";

export async function deleteDocument(filename: string): Promise<void> {
    await api.delete("/documents/" + encodeURIComponent(filename));
}

export async function uploadDocument(
    file: File,
    onProgress?: (progress: number) => void
) {

    const formData = new FormData();

    formData.append("file", file);

    try {

        const response = await api.post(

            "/upload",

            formData,

            {

                headers: {

                    "Content-Type": "multipart/form-data",

                },

                onUploadProgress: (event) => {

                    if (!event.total) return;

                    const progress = Math.round(

                        (event.loaded * 100) /

                        event.total

                    );

                    onProgress?.(progress);

                },

            }

        );

        console.log(
            "📄 Upload Response:",
            response.data
        );

        return response.data;

    }

    catch (error) {

        console.error(
            "❌ Upload Failed:",
            error
        );

        throw error;

    }

}
