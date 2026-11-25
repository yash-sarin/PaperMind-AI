import uuid

from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Text
from sqlalchemy.sql import func

from app.database.database import Base


class Document(Base):

    __tablename__ = "documents"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )

    filename = Column(
        String,
        nullable=False,
    )

    filepath = Column(
        String,
        nullable=False,
    )

    filesize = Column(
        Integer,
        nullable=False,
    )

    pages = Column(
        Integer,
        nullable=False,
    )

    characters = Column(
        Integer,
        nullable=False,
        default=0,
    )

    chunk_count = Column(
        Integer,
        nullable=False,
    )

    preview = Column(
        Text,
        nullable=True,
    )

    full_text = Column(
        Text,
        nullable=False,
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )