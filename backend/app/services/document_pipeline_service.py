import time

from app.services.upload_service import UploadService
from app.services.embedding_service import EmbeddingService
from app.services.qdrant_service import QdrantService


class DocumentPipelineService:

    @staticmethod
    def process_document(file):

        start = time.perf_counter()

        # ------------------------
        # Upload + Parse
        # ------------------------
        result = UploadService.save_file(file)

        upload = result["upload"]
        parser = result["parser"]

        # Check if the PDF had extractable text
        if not parser["chunks"]:
            upload["indexed"] = False
            upload["vectors"] = 0
            upload["processing_time"] = round(
                time.perf_counter() - start,
                2,
            )
            upload["error"] = (
                "No extractable text found in the PDF. "
                "It may be a scanned document or image-based PDF."
            )
            return upload

        # ------------------------
        # Generate Embeddings
        # ------------------------
        embedded_chunks = EmbeddingService.embed_chunks(
            parser["chunks"]
        )

        # ------------------------
        # Store in Qdrant
        # ------------------------
        QdrantService.create_collection()

        QdrantService.insert_chunks(
            embedded_chunks=embedded_chunks,
            filename=upload["filename"],
        )

        # ------------------------
        # Upload Summary
        # ------------------------
        upload["indexed"] = True

        upload["vectors"] = len(embedded_chunks)

        upload["processing_time"] = round(
            time.perf_counter() - start,
            2,
        )

        return upload
