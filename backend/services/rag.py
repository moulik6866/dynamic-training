"""RAG (Retrieval-Augmented Generation) service.

Provides vector search across three knowledge stores:
1. Past Q&A pairs — cross-session memory
2. Column descriptions — user-annotated business context
3. Run notes — experiment learnings

Also handles inserting new knowledge after each Q&A interaction.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text
from sqlmodel import Session

from backend.rag_models import ColumnDescription, QaEmbedding, RunNote
from backend.services.embeddings import get_embedding_service

logger = logging.getLogger(__name__)

TOP_K_QA = 3        # Number of past Q&A pairs to retrieve
TOP_K_COLUMNS = 5   # Number of column descriptions to retrieve
TOP_K_RUN_NOTES = 3  # Number of run notes to retrieve


# ── Vector search helpers ──────────────────────────────────────────────────────


def _cosine_distance_sql(
    table_alias: str,
    column: str,
    bind_param: str = "query_embedding",
) -> str:
    """Return a SQL snippet for cosine distance: 1 - (col <=> :param)."""
    return f"1 - ({table_alias}.{column} <=> :{bind_param})"


def _search_qa(
    session: Session,
    user_id: int,
    query_embedding: list[float],
    top_k: int = TOP_K_QA,
) -> list[dict]:
    """Retrieve the most semantically similar past Q&A pairs."""
    sql = text(f"""
        SELECT id, question, answer, dataset_id, run_id,
               {_cosine_distance_sql("q", "question_embedding")} AS similarity
        FROM qa_embeddings q
        WHERE q.user_id = :user_id
          AND q.question_embedding IS NOT NULL
        ORDER BY q.question_embedding <=> :query_embedding
        LIMIT :limit
    """)
    try:
        rows = session.execute(
            sql,
            {
                "user_id": user_id,
                "query_embedding": str(query_embedding),
                "limit": top_k,
            },
        ).fetchall()
        return [
            {
                "id": r.id,
                "question": r.question,
                "answer": r.answer,
                "dataset_id": r.dataset_id,
                "run_id": r.run_id,
                "similarity": round(float(r.similarity), 4),
            }
            for r in rows
            if float(r.similarity) > 0.7  # quality threshold
        ]
    except Exception as e:
        logger.exception("Vector search on qa_embeddings failed: %s", e)
        return []


def _search_column_descriptions(
    session: Session,
    dataset_id: int,
    query_embedding: list[float],
    top_k: int = TOP_K_COLUMNS,
) -> list[dict]:
    """Retrieve the most relevant column descriptions for a dataset."""
    sql = text(f"""
        SELECT id, column_name, description,
               {_cosine_distance_sql("c", "embedding")} AS similarity
        FROM column_descriptions c
        WHERE c.dataset_id = :dataset_id
          AND c.embedding IS NOT NULL
        ORDER BY c.embedding <=> :query_embedding
        LIMIT :limit
    """)
    try:
        rows = session.execute(
            sql,
            {
                "dataset_id": dataset_id,
                "query_embedding": str(query_embedding),
                "limit": top_k,
            },
        ).fetchall()
        return [
            {
                "id": r.id,
                "column_name": r.column_name,
                "description": r.description,
                "similarity": round(float(r.similarity), 4),
            }
            for r in rows
            if float(r.similarity) > 0.75
        ]
    except Exception as e:
        logger.exception("Vector search on column_descriptions failed: %s", e)
        return []


def _search_run_notes(
    session: Session,
    run_id: int,
    query_embedding: list[float],
    top_k: int = TOP_K_RUN_NOTES,
) -> list[dict]:
    """Retrieve the most relevant run notes."""
    sql = text(f"""
        SELECT id, content,
               {_cosine_distance_sql("n", "embedding")} AS similarity
        FROM run_notes n
        WHERE n.run_id = :run_id
          AND n.embedding IS NOT NULL
        ORDER BY n.embedding <=> :query_embedding
        LIMIT :limit
    """)
    try:
        rows = session.execute(
            sql,
            {
                "run_id": run_id,
                "query_embedding": str(query_embedding),
                "limit": top_k,
            },
        ).fetchall()
        return [
            {
                "id": r.id,
                "content": r.content,
                "similarity": round(float(r.similarity), 4),
            }
            for r in rows
            if float(r.similarity) > 0.7
        ]
    except Exception as e:
        logger.exception("Vector search on run_notes failed: %s", e)
        return []


# ── Public API ─────────────────────────────────────────────────────────────────


def build_rag_context(
    session: Session,
    user_id: int,
    question: str,
    dataset_id: Optional[int] = None,
    run_id: Optional[int] = None,
) -> dict:
    """Build a RAG context dict by searching all three knowledge stores.

    Returns:
        {
            "qa_context": [...],     # Past Q&A with similarity > 0.7
            "column_context": [...],  # Column descriptions with similarity > 0.75
            "run_notes_context": [...], # Run notes with similarity > 0.7
            "has_context": bool,
        }
    """
    embed_svc = get_embedding_service()
    if not embed_svc.available:
        return {
            "qa_context": [],
            "column_context": [],
            "run_notes_context": [],
            "has_context": False,
        }

    query_embedding = embed_svc.embed(question)
    if query_embedding is None:
        return {
            "qa_context": [],
            "column_context": [],
            "run_notes_context": [],
            "has_context": False,
        }

    qa_results = _search_qa(session, user_id, query_embedding)

    col_results = []
    if dataset_id is not None:
        col_results = _search_column_descriptions(session, dataset_id, query_embedding)

    note_results = []
    if run_id is not None:
        note_results = _search_run_notes(session, run_id, query_embedding)

    has_context = bool(qa_results or col_results or note_results)

    return {
        "qa_context": qa_results,
        "column_context": col_results,
        "run_notes_context": note_results,
        "has_context": has_context,
    }


def store_qa_pair(
    session: Session,
    user_id: int,
    question: str,
    answer: str,
    dataset_id: Optional[int] = None,
    run_id: Optional[int] = None,
) -> bool:
    """Embed and persist a Q&A pair for future retrieval.

    This runs silently — failures are logged but not raised, so it never
    interrupts the user-facing chat flow.
    """
    embed_svc = get_embedding_service()
    if not embed_svc.available:
        return False

    try:
        q_emb, a_emb = embed_svc.embed_batch([question, answer])
        if q_emb is None or a_emb is None:
            logger.warning("Could not embed Q&A pair — skipping persistence.")
            return False

        qa = QaEmbedding(
            user_id=user_id,
            question=question,
            answer=answer,
            question_embedding=q_emb,
            answer_embedding=a_emb,
            dataset_id=dataset_id,
            run_id=run_id,
            created_at=datetime.now(timezone.utc),
        )
        session.add(qa)
        session.commit()
        logger.debug("Stored Q&A embedding id=%d", qa.id)
        return True
    except Exception as e:
        session.rollback()
        logger.exception("Failed to store Q&A embedding: %s", e)
        return False


def set_column_description(
    session: Session,
    dataset_id: int,
    column_name: str,
    description: str,
) -> bool:
    """Create or update a business description for a dataset column.

    The description + column_name is embedded and stored for RAG retrieval.
    """
    embed_svc = get_embedding_service()
    if not embed_svc.available:
        return False

    try:
        # Embed the description + column_name together for richer search
        embed_text = f"{column_name}: {description}"
        embedding = embed_svc.embed(embed_text)
        if embedding is None:
            return False

        # Upsert — find existing or create new
        existing = session.query(ColumnDescription).filter(
            ColumnDescription.dataset_id == dataset_id,
            ColumnDescription.column_name == column_name,
        ).first()

        now = datetime.now(timezone.utc)
        if existing:
            existing.description = description
            existing.embedding = embedding
            existing.updated_at = now
        else:
            existing = ColumnDescription(
                dataset_id=dataset_id,
                column_name=column_name,
                description=description,
                embedding=embedding,
                created_at=now,
                updated_at=now,
            )
            session.add(existing)

        session.commit()
        logger.info(
            "Column description saved: dataset=%d col=%s",
            dataset_id,
            column_name,
        )
        return True
    except Exception as e:
        session.rollback()
        logger.exception("Failed to save column description: %s", e)
        return False


def get_column_descriptions(
    session: Session,
    dataset_id: int,
) -> list[dict]:
    """Get all column descriptions for a dataset (no embeddings, just text)."""
    try:
        rows = session.query(ColumnDescription).filter(
            ColumnDescription.dataset_id == dataset_id,
        ).all()
        return [
            {
                "id": r.id,
                "column_name": r.column_name,
                "description": r.description,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]
    except Exception as e:
        logger.exception("Failed to get column descriptions: %s", e)
        return []


def add_run_note(
    session: Session,
    run_id: int,
    content: str,
) -> bool:
    """Add a note to a training run and embed it for RAG retrieval."""
    embed_svc = get_embedding_service()
    if not embed_svc.available:
        return False

    try:
        embedding = embed_svc.embed(content)
        if embedding is None:
            return False

        note = RunNote(
            run_id=run_id,
            content=content,
            embedding=embedding,
            created_at=datetime.now(timezone.utc),
        )
        session.add(note)
        session.commit()
        logger.info("Run note added: run=%d note_id=%d", run_id, note.id)
        return True
    except Exception as e:
        session.rollback()
        logger.exception("Failed to add run note: %s", e)
        return False


def get_run_notes(
    session: Session,
    run_id: int,
) -> list[dict]:
    """Get all notes for a run."""
    try:
        rows = session.query(RunNote).filter(
            RunNote.run_id == run_id,
        ).order_by(RunNote.created_at.desc()).all()
        return [
            {
                "id": r.id,
                "content": r.content,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    except Exception as e:
        logger.exception("Failed to get run notes: %s", e)
        return []


def delete_run_note(
    session: Session,
    note_id: int,
) -> bool:
    """Delete a run note by ID."""
    try:
        note = session.get(RunNote, note_id)
        if note:
            session.delete(note)
            session.commit()
            return True
        return False
    except Exception as e:
        session.rollback()
        logger.exception("Failed to delete run note: %s", e)
        return False
