import os
import shutil
from pathlib import Path

from app.services.pdf_parser_service import PDFParserService

UPLOAD_DIR = "uploads"

Path(UPLOAD_DIR).mkdir(exist_ok=True)


class UploadService:

    @staticmethod
    def save_file(file):

        file_path = os.path.join(
            UPLOAD_DIR,
            file.filename,
        )

        with open(
            file_path,
            "wb",
        ) as buffer:

            shutil.copyfileobj(
                file.file,
                buffer,
            )

        parser_data = PDFParserService.extract_text(
            file_path
        )

        upload_data = {

            "filename": file.filename,

            "filepath": file_path,

            "file_url":
                f"http://127.0.0.1:8000/uploads/{file.filename}",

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