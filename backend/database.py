"""Database engine and session management (PostgreSQL only).

Also handles pgvector extension setup for RAG vector search.
"""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text
from sqlmodel import SQLModel, Session, create_engine

logger = logging.getLogger(__name__)

# Load .env from the config directory (project root /config)
_dotenv_path = Path(__file__).resolve().parent.parent / "config" / ".env"
if not _dotenv_path.exists():
    # Fallback: try root .env (for backward compatibility)
    _dotenv_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_dotenv_path, override=True)

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL environment variable is not set. "
        "Create a .env file with DATABASE_URL=postgresql://user:password@host:port/dbname"
    )

engine = create_engine(DATABASE_URL, echo=False)


def get_session():
    """Yield a SQLModel session — use as FastAPI Dependency."""
    with Session(engine) as session:
        yield session


def _enable_pgvector():
    """Enable the pgvector extension and create vector indexes.

    Called once on startup.  Safe to re-run (IF NOT EXISTS / IF NOT EXISTS).
    """
    try:
        with Session(engine) as session:
            # 1. Enable the extension
            session.exec(text("CREATE EXTENSION IF NOT EXISTS vector"))
            session.commit()

            # 2. Create vector indexes for similarity search performance
            # IVFFlat with 100 centroids is a good default for ~10K rows+
            index_queries = [
                text(
                    "CREATE INDEX IF NOT EXISTS idx_qa_q_embedding "
                    "ON qa_embeddings USING ivfflat (question_embedding vector_cosine_ops) "
                    "WITH (lists = 100)"
                ),
                text(
                    "CREATE INDEX IF NOT EXISTS idx_col_desc_embedding "
                    "ON column_descriptions USING ivfflat (embedding vector_cosine_ops) "
                    "WITH (lists = 100)"
                ),
                text(
                    "CREATE INDEX IF NOT EXISTS idx_run_notes_embedding "
                    "ON run_notes USING ivfflat (embedding vector_cosine_ops) "
                    "WITH (lists = 100)"
                ),
            ]
            for q in index_queries:
                try:
                    session.exec(q)
                    session.commit()
                except Exception:
                    # Index might fail if table doesn't exist yet (first run)
                    # That's fine — the index will be created next restart
                    logger.debug("Skipping vector index (table may not exist yet).")

            logger.info("pgvector extension enabled and indexes created.")

    except Exception as e:
        logger.warning(
            "Could not enable pgvector: %s. "
            "RAG features will be unavailable. "
            "Make sure pgvector is installed on the PostgreSQL server.",
            e,
        )


def create_db_and_tables():
    """Create all tables (idempotent) and enable pgvector. Call once on startup."""
    # Import all models so SQLModel's metadata knows about every table and FK
    from backend.models import User, Dataset, Run, Model  # noqa: F401
    from backend.rag_models import QaEmbedding, ColumnDescription, RunNote  # noqa: F401

    SQLModel.metadata.create_all(engine)
    _enable_pgvector()
