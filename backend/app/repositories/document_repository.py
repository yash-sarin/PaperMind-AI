from sqlalchemy.orm import Session

from app.models.document import Document


class DocumentRepository:

    @staticmethod
    def create(
        db: Session,
        data: dict,
    ) -> Document:

        document = Document(

            filename=data["filename"],

            filepath=data["filepath"],

            filesize=data["size"],

            pages=data["pages"],

            characters=data["characters"],

            chunk_count=data["chunk_count"],

            preview=data["preview"],

            full_text=data["text"],

        )

        db.add(document)

        db.commit()

        db.refresh(document)

        return document

    @staticmethod
    def get(
        db: Session,
        document_id: str,
    ):

        return (

            db.query(Document)

            .filter(
                Document.id == document_id
            )

            .first()

        )

    @staticmethod
    def get_by_filename(
        db: Session,
        filename: str,
    ):

        return (

            db.query(Document)

            .filter(
                Document.filename == filename
            )

            .first()

        )

    @staticmethod
    def list_all(
        db: Session,
    ):

        return (

            db.query(Document)

            .order_by(
                Document.created_at.desc()
            )

            .all()

        )

    @staticmethod
    def update(
        db: Session,
        document: Document,
        data: dict,
    ):

        for key, value in data.items():

            setattr(
                document,
                key,
                value,
            )

        db.commit()

        db.refresh(document)

        return document

    @staticmethod
    def delete(
        db: Session,
        document: Document,
    ):

        db.delete(document)

        db.commit()