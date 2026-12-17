import os
import shutil
from pathlib import Path

from fastapi import HTTPException

from app.services.pdf_parser_service import PDFParserService

UPLOAD_DIR = "uploads"

Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)


class UploadService:

    @staticmethod
    def save_file(file):

        # Treat the client-supplied name as untrusted input. Keep the
        # existing filename-based document identity, but reject path
        # components and characters that can escape or confuse the
        # uploads directory on Windows or POSIX systems.
        filename = file.filename
        if (
            not filename
            or filename in {".", ".."}
            or Path(filename).name != filename
            or "/" in filename
            or "\\" in filename
            or any(char in filename for char in ':*?"<>|')
            or any(ord(char) < 32 for char in filename)
            or Path(filename).suffix.lower() != ".pdf"
        ):
            raise HTTPException(400, "Invalid PDF filename.")

        upload_root = Path(UPLOAD_DIR).resolve()
        file_path = (upload_root / filename).resolve()

        if file_path.parent != upload_root:
            raise HTTPException(400, "Invalid PDF filename.")

        # Exclusive creation prevents silently overwriting an existing
        # document and refuses an existing symlink at this path.
        try:
            with file_path.open("xb") as buffer:
                shutil.copyfileobj(file.file, buffer)
        except FileExistsError as error:
            raise HTTPException(409, "A PDF with this filename already exists.") from error

        parser_data = PDFParserService.extract_text(
            str(file_path)
        )

        upload_data = {

            "filename": filename,

            "filepath": str(file_path),

            "file_url":
                f"http://127.0.0.1:8000/uploads/{filename}",

            "size": os.path.getsize(
                file_path
            ),

            "pages": parser_data["pages"],

            "characters": parser_data["characters"],

            "chunk_count": parser_data["chunk_count"],

            "preview": parser_data["preview"],

            "text": parser_data["text"],

            "page_texts": parser_data["page_texts"],

        }

        return {

            "upload": upload_data,

            "parser": parser_data,

        }
