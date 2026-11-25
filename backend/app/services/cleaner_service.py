import re


class CleanerService:

    @staticmethod
    def clean(text: str) -> str:
        """
        Clean extracted PDF text.
        """

        # Remove multiple spaces
        text = re.sub(r"[ \t]+", " ", text)

        # Remove excessive newlines
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Remove page numbers that appear alone
        text = re.sub(r"\n\d+\n", "\n", text)

        # Remove extra spaces
        text = text.strip()

        return text