from langchain_text_splitters import RecursiveCharacterTextSplitter


class ChunkService:

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=150,
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            ""
        ]
    )

    @classmethod
    def create_chunks(cls, text: str):

        chunks = cls.splitter.split_text(text)

        return chunks