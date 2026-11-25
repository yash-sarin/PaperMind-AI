from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingService:

    model = SentenceTransformer(
        settings.EMBEDDING_MODEL,
        local_files_only=True,
    )

    @classmethod
    def embed_text(cls, text: str):

        return cls.model.encode(
            text,
            normalize_embeddings=True
        ).tolist()

    @classmethod
    def embed_chunks(cls, chunks: list[dict]):

        # Extract only the text for embedding
        texts = [
            chunk["text"]
            for chunk in chunks
        ]

        vectors = cls.model.encode(
            texts,
            normalize_embeddings=True
        ).tolist()

        embedded_chunks = []

        for chunk, vector in zip(chunks, vectors):

            embedded_chunks.append(
    {
        "page": chunk["page"],
        "section": chunk.get("section", "Document"),
        "chunk_number": chunk["chunk_number"],
        "text": chunk["text"],
        "preview": chunk["preview"],
        "vector": vector,
    }
)

        return embedded_chunks

