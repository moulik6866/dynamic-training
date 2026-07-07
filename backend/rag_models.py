"""SQLModel tables for RAG — stores retrievable knowledge for the Ask AI feature.

Requires the pgvector PostgreSQL extension installed on the database.
"""

import json
from datetime import datetime, timezone
from typing import Any, Optional

from pgvector.sqlalchemy import Vector
from sqlmodel import Column as SAColumn
from sqlmodel import Field, SQLModel


class QaEmbedding(SQLModel, table=True):
    """Past Q&A pairs stored as vector embeddings for cross-session retrieval.

    When a user asks a question, we embed it and search here for similar
    past Q&A pairs. This lets the AI "remember" insights across sessions.
    """

    __tablename__ = "qa_embeddings"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", nullable=False, index=True)

    question: str = Field(nullable=False)
    answer: str = Field(nullable=False)

    # 768-dim embeddings from text-embedding-004 (Google Gemini)
    question_embedding: Any = Field(
        default=None, sa_column=SAColumn(Vector(768), nullable=True)
    )
    answer_embedding: Any = Field(
        default=None, sa_column=SAColumn(Vector(768), nullable=True)
    )

    dataset_id: Optional[int] = Field(default=None, foreign_key="datasets.id")
    run_id: Optional[int] = Field(default=None, foreign_key="runs.id")

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ColumnDescription(SQLModel, table=True):
    """User-annotated business descriptions for dataset columns.

    Each description is embedded so the RAG system can retrieve the most
    relevant column context for any given question about the data.
    """

    __tablename__ = "column_descriptions"

    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="datasets.id", nullable=False, index=True)
    column_name: str = Field(nullable=False)
    description: str = Field(nullable=False)

    # 768-dim embedding of the description + column_name
    embedding: Any = Field(
        default=None, sa_column=SAColumn(Vector(768), nullable=True)
    )

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RunNote(SQLModel, table=True):
    """Experiment notes attached to a training run.

    Users can record what worked, what didn't, and any observations.
    These are embedded and retrievable during future Q&A about the model.
    """

    __tablename__ = "run_notes"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id", nullable=False, index=True)
    content: str = Field(nullable=False)

    # 768-dim embedding of the note content
    embedding: Any = Field(
        default=None, sa_column=SAColumn(Vector(768), nullable=True)
    )

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
