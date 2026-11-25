from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter
from fastapi import File
from fastapi import HTTPException
from fastapi import Response
from fastapi import UploadFile

from app.core.logger import logger
from app.services.document_pipeline_service import DocumentPipelineService
from app.services.qdrant_service import QdrantService
from app.services.upload_service import UPLOAD_DIR

router = APIRouter()


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...)
):

    data = DocumentPipelineService.process_document(file)

    return {
        "message": "Document indexed successfully",
        "data": data
    }


@router.delete("/documents/{filename}", status_code=204)
async def delete_document(filename: str) -> Response:
    if (
        Path(filename).suffix.lower() != ".pdf"
        or any(char in filename for char in '/\\:*?"<>|')
        or any(ord(char) < 32 for char in filename)
    ):
        raise HTTPException(400, "Invalid PDF filename.")

    upload_dir = Path(UPLOAD_DIR).resolve()
    # Use the actual directory-entry spelling, so Windows aliases and
    # case-insensitive paths cannot select another document's indexed records.
    source = next(
        (path for path in upload_dir.iterdir() if path.name == filename and not path.is_symlink()),
        None,
    )
    if source is None or not source.is_file():
        raise HTTPException(404, "PDF not found.")

    staged = upload_dir.parent / f".papermind-delete-{uuid4().hex}"
    try:
        source.rename(staged)
    except OSError as error:
        raise HTTPException(503, "Could not remove the PDF. Please try again.") from error

    try:
        QdrantService.delete_document_chunks(filename)
    except Exception as error:
        try:
            staged.rename(source)
        except OSError:
            logger.exception("Could not restore PDF after index deletion failed. Kept backup at %s", staged)
        raise HTTPException(503, "Could not remove the PDF from the index. Please try again.") from error

    try:
        staged.unlink()
    except OSError:
        # The document is gone from the Library and the index. Keep a private
        # backup if Windows prevents immediate removal of the staged file.
        logger.exception("Could not discard the staged PDF at %s", staged)
    return Response(status_code=204)
