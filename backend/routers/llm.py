"""LLM-powered routes — graph explanations and AI Q&A chat.

Requires GROQ_API_KEY env var to be set (see backend/services/llm_client.py).
Supports RAG (Retrieval-Augmented Generation) via pgvector + OpenAI embeddings
for cross-session Q&A memory, column descriptions, and run notes.
"""

import json
import logging
import os
from datetime import datetime
from typing import Optional

import joblib
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, r2_score
from sqlmodel import Session, select

from backend.auth import get_current_user
from backend.database import get_session
from backend.models import Dataset, Model, Run, User
from backend.services.llm_client import get_llm_client
from backend.services.prompts import (
    build_graph_explanation_messages,
    build_qa_messages,
)
from backend.services.rag import (
    add_run_note,
    build_rag_context,
    delete_run_note,
    get_column_descriptions,
    get_run_notes,
    set_column_description,
    store_qa_pair,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/llm", tags=["llm"])


@router.get("/status")
def llm_status():
    """Lightweight check — does NOT make any API call, just checks config."""
    client = get_llm_client()
    return {"available": client.available}


# ── Tool definitions (OpenAI/Groq function-calling format) ──────────────────
# These let the model go beyond the static context summary and pull complete
# or freshly-computed data when a question needs more than the top-N preview.

ASK_AI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_full_feature_importance",
            "description": (
                "Get the COMPLETE feature importance list for the best model "
                "of the currently selected run — not just the top 5 shown in "
                "the summary. Use this when the user asks about all features, "
                "a specific feature not in the top 5, or wants to rank/compare "
                "features beyond what's already summarized."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_column_details",
            "description": (
                "Get full statistical detail for one specific column in the "
                "currently selected dataset — outlier count/percentage, "
                "skewness, kurtosis, percentiles, and top values. Use this "
                "when the user asks about a specific column's distribution, "
                "outliers, or quality in more depth than the summary shows."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "column_name": {
                        "type": "string",
                        "description": "Exact column name to look up.",
                    }
                },
                "required": ["column_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_subgroup_performance",
            "description": (
                "Compute the trained model's performance broken down by each "
                "value of a chosen categorical column (e.g. how accuracy "
                "differs across JobRole or Department). This runs live "
                "against the dataset and the saved model — use it whenever "
                "the user asks how the model performs 'across groups', "
                "'for different X', or similar. Note: computed on the full "
                "dataset, not a held-out test split, so treat results as an "
                "approximation and mention that if asked."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "group_by_column": {
                        "type": "string",
                        "description": "Categorical column name to group by.",
                    }
                },
                "required": ["group_by_column"],
            },
        },
    },
]


def _describe_preprocessing(profile: dict, ds: Dataset) -> str:
    """Build a human-readable description of the preprocessing pipeline
    based on the dataset profile and configuration."""
    parts = []

    numeric_cols = profile.get("numeric_columns", [])
    cat_cols = profile.get("categorical_columns", [])
    dt_cols = profile.get("datetime_columns", [])
    excluded = ds.excluded_columns if ds.excluded_columns else []

    # Excluded columns
    if excluded:
        parts.append(
            f"- **Excluded columns** (dropped before training): {', '.join(excluded)}"
        )

    # Numeric preprocessing
    if numeric_cols:
        num_detail = []
        for col in numeric_cols[:8]:
            col_stats = profile.get("columns", {}).get(col, {})
            skew = col_stats.get("skewness")
            outliers = col_stats.get("outlier_pct")
            bits = [col]
            if skew is not None:
                bits.append(f"skew={skew:.2f}")
            if outliers:
                bits.append(f"outliers={outliers}%")
            num_detail.append("(" + ", ".join(bits) + ")" if len(bits) > 1 else col)
        num_str = ", ".join(num_detail)
        if len(numeric_cols) > 8:
            num_str += f" ... and {len(numeric_cols) - 8} more"
        parts.append(
            f"- **Numeric columns** ({len(numeric_cols)}): {num_str} → "
            "median imputation → StandardScaler"
        )

    # Categorical preprocessing
    if cat_cols:
        low_card = []
        high_card = []
        for col in cat_cols:
            col_stats = profile.get("columns", {}).get(col, {})
            n_unique = col_stats.get("n_unique", 0)
            if n_unique <= 15:
                low_card.append(col)
            else:
                high_card.append(col)

        if low_card:
            parts.append(
                f"- **Low-cardinality categorical** ({len(low_card)}): "
                f"{', '.join(low_card[:6])}{' ...' if len(low_card) > 6 else ''} → "
                "mode imputation → OneHotEncoder"
            )
        if high_card:
            parts.append(
                f"- **High-cardinality categorical** ({len(high_card)}): "
                f"{', '.join(high_card[:4])}{' ...' if len(high_card) > 4 else ''} → "
                "mode imputation → OrdinalEncoder"
            )

    # Datetime preprocessing
    if dt_cols:
        parts.append(
            f"- **Datetime columns** ({len(dt_cols)}): "
            f"{', '.join(dt_cols)} → "
            "decompose (year/month/day/weekday/is_weekend) → StandardScaler"
        )

    if not parts:
        return "No preprocessing configured yet."

    return "\n".join(parts)


def _resolve_dataset_path(ds: Dataset) -> str:
    """Find the dataset CSV on disk (mirrors the lookup used in datasets.py/runs.py)."""
    upload_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uploads")
    if os.path.isdir(upload_dir):
        for fname in os.listdir(upload_dir):
            if fname.endswith(ds.filename) and str(ds.user_id) in fname:
                return os.path.join(upload_dir, fname)
    return os.path.join(upload_dir, f"{ds.user_id}_{ds.filename}")


# ── Schemas ──────────────────────────────────────────────────────────────────

class ExplainGraphRequest(BaseModel):
    chart_type: str
    chart_title: str
    data_summary: dict


class ExplainGraphResponse(BaseModel):
    explanation: str
    available: bool


class QaRequest(BaseModel):
    question: str
    dataset_id: Optional[int] = None
    run_id: Optional[int] = None
    history: list[dict] = []


class QaResponse(BaseModel):
    answer: str
    available: bool
    rag_context: Optional[dict] = None  # included so the frontend can show sources


# ── RAG schemas ───────────────────────────────────────────────────────────────

class SetColumnDescriptionRequest(BaseModel):
    dataset_id: int
    column_name: str
    description: str


class ColumnDescriptionItem(BaseModel):
    id: int
    column_name: str
    description: str
    updated_at: Optional[str] = None


class ColumnDescriptionListResponse(BaseModel):
    descriptions: list[ColumnDescriptionItem]


class AddRunNoteRequest(BaseModel):
    run_id: int
    content: str


class RunNoteItem(BaseModel):
    id: int
    content: str
    created_at: Optional[str] = None


class RunNoteListResponse(BaseModel):
    notes: list[RunNoteItem]


class DeleteRunNoteResponse(BaseModel):
    deleted: bool


# ── Routes ───────────────────────────────────────────────────────────────────

@router.post("/explain-graph", response_model=ExplainGraphResponse)
def explain_graph(
    body: ExplainGraphRequest,
    current_user: User = Depends(get_current_user),
):
    """Generate a plain-language explanation for a data-visualisation chart."""
    client = get_llm_client()
    if not client.available:
        return ExplainGraphResponse(
            explanation=(
                "🤖 AI explanations are not configured. "
                "Set the GROQ_API_KEY environment variable to enable them."
            ),
            available=False,
        )

    messages = build_graph_explanation_messages(
        chart_type=body.chart_type,
        chart_title=body.chart_title,
        data_summary=body.data_summary,
    )

    result = client.chat(messages)
    if result is None:
        return ExplainGraphResponse(
            explanation="⚠️ The AI could not generate an explanation right now. Please try again.",
            available=True,
        )

    return ExplainGraphResponse(explanation=result, available=True)


@router.post("/ask", response_model=QaResponse)
def ask_question(
    body: QaRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Answer a free-form question about the dataset and/or model.

    RAG flow:
    1. Retrieve relevant past Q&A, column descriptions, and run notes via vector search
    2. Inject RAG context into the system prompt
    3. Generate answer (with tool calling as before)
    4. Persist the Q&A pair for future retrieval
    """
    client = get_llm_client()
    if not client.available:
        return QaResponse(
            answer=(
                "🤖 AI chat is not configured. "
                "Set the GROQ_API_KEY environment variable to enable it."
            ),
            available=False,
        )

    # ── Build dataset context ──────────────────────────────────────────────
    ds: Optional[Dataset] = None
    dataset_context = None
    if body.dataset_id:
        candidate = session.get(Dataset, body.dataset_id)
        if candidate and candidate.user_id == current_user.id:
            ds = candidate
            profile = json.loads(ds.profile) if ds.profile else {}

            # ── Preprocessing description ──────────────────────────────────
            preprocessing_description = _describe_preprocessing(profile, ds)

            # ── EDA data (correlations, class-wise stats) ──────────────────
            # Compute or retrieve from cached profile
            eda = profile.get("eda")
            if eda is None:
                try:
                    file_path = _resolve_dataset_path(ds)
                    if os.path.exists(file_path):
                        df = pd.read_csv(file_path)
                        from backend.services.profiling import compute_eda
                        eda = compute_eda(df, ds.target_column)
                        # Cache it in the profile for next time
                        profile["eda"] = eda
                        ds.profile = json.dumps(profile, default=str)
                        session.add(ds)
                        session.commit()
                except Exception as exc:
                    logger.warning("Could not compute EDA for LLM context: %s", exc)
                    eda = {}

            dataset_context = {
                "filename": ds.filename,
                "num_rows": profile.get("num_rows", "?"),
                "num_columns": profile.get("num_columns", "?"),
                "target_column": ds.target_column,
                "task_type": ds.task_type,
                "primary_metric": ds.primary_metric,
                "excluded_columns": ds.excluded_columns if ds.excluded_columns else [],
                "split_strategy": ds.split_strategy,
                "notes": ds.notes,
                "columns": profile.get("columns", {}),
                "duplicate_rows": profile.get("duplicate_rows", {}),
                "numeric_columns": profile.get("numeric_columns", []),
                "categorical_columns": profile.get("categorical_columns", []),
                "datetime_columns": profile.get("datetime_columns", []),
                "memory_usage_mb": profile.get("memory_usage_mb"),
                "preprocessing": preprocessing_description,
                "correlation_with_target": eda.get("correlation_with_target", []),
                "highly_correlated_pairs": eda.get("highly_correlated_pairs", []),
                "near_zero_variance_columns": eda.get("near_zero_variance_columns", []),
            }

    # ── Build model context ────────────────────────────────────────────────
    run: Optional[Run] = None
    best: Optional[Model] = None
    model_context = None
    if body.run_id:
        candidate_run = session.get(Run, body.run_id)
        if candidate_run and candidate_run.user_id == current_user.id:
            run = candidate_run
            best = session.exec(
                select(Model).where(Model.run_id == run.id, Model.is_best == True)
            ).first()
            if best:
                fi = json.loads(best.feature_importance) if best.feature_importance else {}
                metrics = json.loads(best.metrics) if best.metrics else {}
                hp = json.loads(best.hyperparameters) if best.hyperparameters else {}
                model_context = {
                    "model_type": best.model_type,
                    "model_label": best.model_label,
                    "status": run.status,
                    "metrics": metrics,
                    "feature_importance": fi,
                    "hyperparameters": hp,
                    "is_best": best.is_best,
                    "is_baseline": best.is_baseline,
                }

    # ── Step 1: RAG retrieval ──────────────────────────────────────────────
    #   Before answering, find semantically similar past Q&A, column descriptions,
    #   and run notes to augment the prompt.
    rag_ctx = build_rag_context(
        session=session,
        user_id=current_user.id,
        question=body.question,
        dataset_id=body.dataset_id,
        run_id=body.run_id,
    )

    # ── Tool executor — dispatches tool calls the model makes mid-answer ───
    def _tool_executor(name: str, arguments_json: str) -> str:
        try:
            args = json.loads(arguments_json) if arguments_json else {}
        except Exception:
            args = {}

        if name == "get_full_feature_importance":
            if not model_context:
                return json.dumps({"error": "No run selected, or no best model available for it."})
            fi = model_context.get("feature_importance") or {}
            ranked = sorted(fi.items(), key=lambda x: abs(x[1]), reverse=True)
            return json.dumps({"feature_importance": ranked})

        elif name == "get_column_details":
            if not dataset_context:
                return json.dumps({"error": "No dataset selected."})
            col_name = args.get("column_name", "")
            cols = dataset_context.get("columns") or {}
            info = cols.get(col_name)
            if info is None:
                return json.dumps({
                    "error": f"Column '{col_name}' not found.",
                    "available_columns": list(cols.keys()),
                })
            return json.dumps({"column": col_name, "stats": info}, default=str)

        elif name == "get_subgroup_performance":
            if not (ds and run and best):
                return json.dumps({"error": "Select both a dataset and a completed run first."})
            group_col = args.get("group_by_column", "")
            try:
                file_path = _resolve_dataset_path(ds)
                if not os.path.exists(file_path):
                    return json.dumps({"error": "Dataset file not found on disk."})

                df = pd.read_csv(file_path)
                if group_col not in df.columns:
                    return json.dumps({
                        "error": f"Column '{group_col}' not found in dataset.",
                        "available_columns": list(df.columns),
                    })
                if ds.target_column not in df.columns:
                    return json.dumps({"error": "Target column not found in dataset file."})

                bundle = joblib.load(best.artifact_path)
                model = bundle["model"]
                pipeline = bundle["pipeline"]
                feature_cols = bundle["columns"]
                label_classes = bundle.get("label_classes")

                X = df[feature_cols]
                y_true = df[ds.target_column]

                if label_classes is not None:
                    label_map = {v: i for i, v in enumerate(label_classes)}
                    y_true = y_true.map(label_map)

                X_t = pipeline.transform(X)
                y_pred = pd.Series(model.predict(X_t), index=df.index)

                results = {}
                for grp_val, idx in df.groupby(group_col).groups.items():
                    idx = list(idx)
                    if len(idx) < 2:
                        continue
                    yt = y_true.loc[idx]
                    yp = y_pred.loc[idx]
                    try:
                        if run.task_type == "classification":
                            results[str(grp_val)] = {
                                "n": len(idx),
                                "accuracy": round(float(accuracy_score(yt, yp)), 4),
                                "f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
                            }
                        else:
                            results[str(grp_val)] = {
                                "n": len(idx),
                                "mae": round(float(mean_absolute_error(yt, yp)), 4),
                                "r2": round(float(r2_score(yt, yp)), 4),
                            }
                    except Exception:
                        continue

                return json.dumps({
                    "group_by": group_col,
                    "note": "Computed on the full dataset, not a held-out test split — treat as an approximation.",
                    "subgroup_metrics": results,
                }, default=str)

            except Exception as e:
                logger.exception("Subgroup performance tool failed.")
                return json.dumps({"error": f"Failed to compute subgroup performance: {e}"})

        return json.dumps({"error": f"Unknown tool: {name}"})

    # ── Step 2: Build prompt with RAG context ──────────────────────────────
    messages = build_qa_messages(
        dataset_context=dataset_context,
        model_context=model_context,
        history=body.history,
        user_question=body.question,
        rag_context=rag_ctx,
    )

    # ── Step 3: Generate answer ────────────────────────────────────────────
    result = client.chat(
        messages,
        temperature=0.5,
        tools=ASK_AI_TOOLS,
        tool_executor=_tool_executor,
    )
    if result is None:
        return QaResponse(
            answer="⚠️ The AI could not process your question right now. Please try again.",
            available=True,
        )

    # ── Step 4: Persist Q&A pair for future retrieval (fire-and-forget) ────
    # We pass the answer back even if storage fails — it's non-critical.
    store_qa_pair(
        session=session,
        user_id=current_user.id,
        question=body.question,
        answer=result,
        dataset_id=body.dataset_id,
        run_id=body.run_id,
    )

    return QaResponse(answer=result, available=True, rag_context=rag_ctx)


# ── RAG endpoints: column descriptions ────────────────────────────────────────


@router.put("/column-description", status_code=200)
def set_column_description_route(
    body: SetColumnDescriptionRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create or update a business description for a dataset column.

    The description is embedded and stored for RAG retrieval.
    """
    # Verify the dataset belongs to this user
    ds = session.get(Dataset, body.dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if ds.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    ok = set_column_description(
        session=session,
        dataset_id=body.dataset_id,
        column_name=body.column_name,
        description=body.description,
    )
    if not ok:
        raise HTTPException(
            status_code=502,
            detail="Failed to save column description. Check that GOOGLE_API_KEY is set.",
        )
    return {"status": "ok", "column_name": body.column_name}


@router.get("/column-descriptions/{dataset_id}", response_model=ColumnDescriptionListResponse)
def get_column_descriptions_route(
    dataset_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Get all column descriptions for a dataset."""
    ds = session.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if ds.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    descriptions = get_column_descriptions(session, dataset_id)
    return ColumnDescriptionListResponse(descriptions=descriptions)


# ── RAG endpoints: run notes ──────────────────────────────────────────────────


@router.post("/run-notes", status_code=200)
def add_run_note_route(
    body: AddRunNoteRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Add a note to a training run (embedded for RAG retrieval)."""
    run = session.get(Run, body.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    if run.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    ok = add_run_note(session, body.run_id, body.content)
    if not ok:
        raise HTTPException(
            status_code=502,
            detail="Failed to save run note. Check that GOOGLE_API_KEY is set.",
        )
    return {"status": "ok", "run_id": body.run_id}


@router.get("/run-notes/{run_id}", response_model=RunNoteListResponse)
def get_run_notes_route(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Get all notes for a run."""
    run = session.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    if run.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    notes = get_run_notes(session, run_id)
    return RunNoteListResponse(notes=notes)


@router.delete("/run-notes/{note_id}")
def delete_run_note_route(
    note_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete a run note by ID."""
    from backend.rag_models import RunNote as RNN

    note = session.get(RNN, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")

    # Check ownership through the run
    run = session.get(Run, note.run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    ok = delete_run_note(session, note_id)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to delete note.")
    return {"status": "deleted"}