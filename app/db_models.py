#db_models.py

from datetime import datetime
from typing import Optional

from sqlalchemy import Column
from sqlalchemy.types import Unicode, UnicodeText
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    __tablename__ = "user"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    nickname: str = Field(index=True)
    hashed_password: str
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ChatMessage(SQLModel, table=True):
    __tablename__ = "chatmessage"

    id: Optional[int] = Field(default=None, primary_key=True)

    room_id: str = Field(
        sa_column=Column(Unicode(64), nullable=False, index=True)
    )

    user_email: Optional[str] = Field(
        default=None,
        sa_column=Column(Unicode(255), nullable=True, index=True)
    )

    nickname: str = Field(
        sa_column=Column(Unicode(80), nullable=False)
    )

    text: str = Field(
        sa_column=Column(UnicodeText, nullable=False)
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)


class QuizTopic(SQLModel, table=True):
    __tablename__ = "quiztopic"

    id: Optional[int] = Field(default=None, primary_key=True)

    title: str = Field(
        sa_column=Column(Unicode(120), nullable=False, index=True)
    )

    description: Optional[str] = Field(
        default=None,
        sa_column=Column(UnicodeText, nullable=True)
    )

    is_custom: bool = Field(default=False)

    owner_email: Optional[str] = Field(
        default=None,
        sa_column=Column(Unicode(255), nullable=True, index=True)
    )

    room_id: Optional[str] = Field(
        default=None,
        sa_column=Column(Unicode(64), nullable=True, index=True)
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)


class QuizQuestion(SQLModel, table=True):
    __tablename__ = "quizquestion"

    id: Optional[int] = Field(default=None, primary_key=True)

    topic_id: int = Field(
        foreign_key="quiztopic.id",
        index=True
    )

    question_text: str = Field(
        sa_column=Column(UnicodeText, nullable=False)
    )

    option_a: str = Field(sa_column=Column(Unicode(255), nullable=False))
    option_b: str = Field(sa_column=Column(Unicode(255), nullable=False))
    option_c: str = Field(sa_column=Column(Unicode(255), nullable=False))
    option_d: str = Field(sa_column=Column(Unicode(255), nullable=False))

    correct_option: str = Field(
        sa_column=Column(Unicode(1), nullable=False)
    )

    order_index: int = Field(default=0, index=True)


class QuizResult(SQLModel, table=True):
    __tablename__ = "quizresult"

    id: Optional[int] = Field(default=None, primary_key=True)

    room_id: str = Field(
        sa_column=Column(Unicode(64), nullable=False, index=True)
    )

    topic_id: int = Field(
        foreign_key="quiztopic.id",
        index=True
    )

    player_nickname: str = Field(
        sa_column=Column(Unicode(80), nullable=False)
    )

    player_email: Optional[str] = Field(
        default=None,
        sa_column=Column(Unicode(255), nullable=True)
    )

    score: int = Field(default=0)
    total_questions: int = Field(default=0)

    created_at: datetime = Field(default_factory=datetime.utcnow)