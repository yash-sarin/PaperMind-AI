import fitz

from app.services.cleaner_service import CleanerService
from app.services.chunk_service import ChunkService


class PDFParserService:

    @staticmethod
    def extract_text(pdf_path: str):

        document = fitz.open(pdf_path)

        full_text = ""

        all_chunks = []

        total_characters = 0

        page_texts = []

        for page_number, page in enumerate(
            document,
            start=1,
        ):

            page_text = page.get_text()

            page_text = CleanerService.clean(
                page_text
            )

            if page_number == 1:
                print("=" * 80)
                print("=" * 80)

            total_characters += len(
                page_text
            )

            full_text += page_text + "\n"

            page_texts.append({

                "page": page_number,

                "text": page_text,

            })

            page_chunks = ChunkService.create_chunks(
                page_text
            )

            for chunk_index, chunk in enumerate(page_chunks):

                all_chunks.append({

        "page": page_number,

        "chunk_number": chunk_index,

        "text": chunk,

        "preview": chunk[:200],

    })

        document.close()

        return {

            "pages": len(page_texts),

            "characters": total_characters,

            "text": full_text,

            "page_texts": page_texts,

            "preview": full_text[:500],

            "chunks": all_chunks,

            "chunk_count": len(all_chunks),

            "average_chunk_size":

                round(

                    total_characters
                    / max(
                        len(all_chunks),
                        1,
                    ),

                    2,

                ),

            "average_page_length":

                round(

                    total_characters
                    / max(
                        len(page_texts),
                        1,
                    ),

                    2,

                ),

        }
