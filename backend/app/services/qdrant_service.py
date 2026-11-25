import uuid

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance
from qdrant_client.http.models import Filter
from qdrant_client.http.models import FieldCondition
from qdrant_client.http.models import FilterSelector
from qdrant_client.http.models import MatchValue
from qdrant_client.http.models import PointStruct
from qdrant_client.http.models import VectorParams

from app.core.config import settings


class QdrantService:

    client = QdrantClient(
        url=settings.QDRANT_URL
    )

    collection = settings.QDRANT_COLLECTION

    VECTOR_SIZE = 384

    @classmethod
    def create_collection(cls):

        collections = cls.client.get_collections().collections

        collection_names = [
            collection.name
            for collection in collections
        ]

        if cls.collection in collection_names:
            return

        cls.client.create_collection(
            collection_name=cls.collection,
            vectors_config=VectorParams(
                size=cls.VECTOR_SIZE,
                distance=Distance.COSINE,
            ),
        )

    @classmethod
    def insert_chunks(
        cls,
        embedded_chunks: list[dict],
        filename: str,
    ):

        if not embedded_chunks:
            print(
                f"WARNING: No chunks to insert for {filename}"
            )
            return 0

        points = []

        for chunk in embedded_chunks:

            points.append(

                PointStruct(

                    id=uuid.uuid4().hex,

                    vector=chunk["vector"],

                    payload={
                                "filename": filename,
                                "page": chunk["page"],
                                "section": chunk.get("section", "Document"),
                                "chunk_number": chunk["chunk_number"],
                                "preview": chunk["preview"],
                                "text": chunk["text"],
},

                )

            )

        cls.client.upsert(

            collection_name=cls.collection,

            points=points,

        )

        return len(points)

    @classmethod
    def search(
        cls,
        query_vector,
        limit: int = 5,
    ):

        return cls.client.search(

            collection_name=cls.collection,

            query_vector=query_vector,

            limit=limit,

        )

    @classmethod
    def delete_document_chunks(cls, filename: str) -> None:
        cls.client.delete(
            collection_name=cls.collection,
            points_selector=FilterSelector(
                filter=Filter(must=[FieldCondition(key="filename", match=MatchValue(value=filename))]),
            ),
            wait=True,
        )

    @classmethod
    def get_document_chunks(
        cls,
        filename: str,
    ):

        points, _ = cls.client.scroll(

            collection_name=cls.collection,

            scroll_filter=Filter(

                must=[

                    FieldCondition(

                        key="filename",

                        match=MatchValue(
                            value=filename
                        ),

                    )

                ]

            ),

            limit=10000,

            with_payload=True,

            with_vectors=False,

            timeout=120,

        )

        chunks = []

        for point in points:

            payload = point.payload

            chunks.append(

                {
                                "filename": payload["filename"],
                                "page": payload["page"],
                                "section": payload.get("section", "Document"),
                                "chunk_number": payload["chunk_number"],
                                "preview": payload["preview"],
                                "text": payload["text"],
}

            )

        chunks.sort(

            key=lambda x: (

                x["page"],

                x["chunk_number"],

            )

        )

        return chunks

    @classmethod
    def get_full_paper(
        cls,
        filename: str,
    ):
        """Return the filtered, page-ordered chunks for a single paper.

        This provides a bounded, grounded source of the *whole* paper for
        modes that need more than a few topically-relevant snippets
        (summary, notebook, review, flashcards, quiz).

        Uses the same reference / low-quality chunk filtering applied by
        SearchService so these modes never summarize bibliographies.
        """
        # Local import avoids a circular import at module load time.
        from app.services.search_service import SearchService

        chunks = cls.get_document_chunks(filename)

        filtered = []
        seen_chunks = set()

        for chunk in chunks:
            section = chunk["section"]
            text = chunk["text"]

            if SearchService.is_reference_chunk(
                section,
                text,
            ):
                continue

            if SearchService.is_low_quality_chunk(text):
                continue

            identity = (
                chunk["filename"],
                chunk["page"],
                chunk["section"],
                chunk["chunk_number"],
                chunk["preview"],
                text,
            )

            if identity in seen_chunks:
                continue

            seen_chunks.add(identity)

            filtered.append(chunk)

        filtered.sort(
            key=lambda x: (
                x["page"],
                x["chunk_number"],
            )
        )

        return filtered

    @classmethod
    def list_filenames(cls) -> list[str]:
        """Return the sorted, distinct filenames indexed in Qdrant."""
        points, _ = cls.client.scroll(
            collection_name=cls.collection,
            limit=10000,
            with_payload=True,
            with_vectors=False,
            timeout=120,
        )

        names = set()

        for point in points:
            name = point.payload.get("filename")
            if name:
                names.add(name)

        return sorted(names)
