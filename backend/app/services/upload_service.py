import os
from pathlib import Path

from fastapi import HTTPException

from app.services.pdf_parser_service import PDFParserService

UPLOAD_DIR = "uploads"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024

Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)


class UploadService:

    @staticmethod
    def save_file(file):

        # Treat the client-supplied name as untrusted input. Reject path
        # components and characters that are unsafe on Windows and POSIX.
        filename = file.filename
        if (
            not filename
            or filename in {".", ".."}
            or Path(filename).name != filename
            or "/" in filename
            or "\\" in filename
            or any(char in filename for char in ':*?"<>|')
            or any(ord(char) < 32 for char in filename)
            or filename.endswith((" ", "."))
            or Path(filename).suffix.lower() != ".pdf"
        ):
            raise HTTPException(400, "Invalid PDF filename.")

        upload_root = Path(UPLOAD_DIR).resolve()
        file_path = (upload_root / filename).resolve()

        if file_path.parent != upload_root:
            raise HTTPException(400, "Invalid PDF filename.")

        # Exclusive creation prevents overwriting an existing document.
        try:
            with file_path.open("xb") as buffer:
                total_bytes = 0
                while True:
                    chunk = file.file.read(1024 * 1024)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            413,
                            "PDF exceeds the 50 MB upload limit.",
                        )
                    buffer.write(chunk)

            if total_bytes == 0:
                raise HTTPException(400, "The uploaded PDF is empty.")

            # Parse before indexing; remove the stored file if it is not a
            # readable PDF or parsing otherwise fails.
            parser_data = PDFParserService.extract_text(str(file_path))

        except FileExistsError as error:
            raise HTTPException(
                409,
                "A PDF with this filename already exists.",
            ) from error
        except Exception as error:
            try:
                file_path.unlink(missing_ok=True)
            except OSError:
                pass
            if isinstance(error, HTTPException):
                raise
            raise HTTPException(400, "Unable to read a valid PDF.") from error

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
