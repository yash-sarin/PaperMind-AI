from sqlalchemy import Column
from sqlalchemy import Integer
from sqlalchemy import Text

from app.database.database import Base


class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True)

    user_message = Column(Text)

    assistant_message = Column(Text)