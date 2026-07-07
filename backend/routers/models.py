"""Model routes — save/unsave, list saved models, get schema for predict form."""

import json
import os
from datetime import datetime, timezone

import joblib
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.database import get_session
from backend.models import Model, Run, Dataset, User
from backend.auth import get_current_user
from backend.schemas import ModelOut, SavedModelOut, PredictRequest, PredictResponse
from backend.routers.predict import _predict_with_model

router = APIRouter(prefix="/models", tags=["models"])


def _model_to_out(m: Model) -> ModelOut:
    return ModelOut(
        id=m.id,
        run_id=m.run_id,
        model_type=m.model_type,
        model_label=m.model_label,
        hyperparameters=json.loads(m.hyperparameters) if m.hyperparameters else None,
        metrics=json.loads(m.metrics) if m.metrics else None,
        feature_importance=json.loads(m.feature_importance) if m.feature_importance else None,
        is_baseline=m.is_baseline,
        is_best=m.is_best,
        is_user_saved=m.is_user_saved,
        saved_at=m.saved_at,
        created_at=m.created_at,
    )


@router.post("/{model_id}/save", response_model=ModelOut)
def toggle_save_model(
    model_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Toggle the saved status of a model (save/unsave)."""
    model_obj = session.get(Model, model_id)
    if not model_obj:
        raise HTTPException(404, "Model not found")

    # Verify ownership via the run
    run = session.get(Run, model_obj.run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Model not found")

    model_obj.is_user_saved = not model_obj.is_user_saved
    model_obj.saved_at = datetime.now(timezone.utc) if model_obj.is_user_saved else None
    session.add(model_obj)
    session.commit()
    session.refresh(model_obj)
    return _model_to_out(model_obj)


@router.get("/saved", response_model=list[SavedModelOut])
def list_saved_models(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """List all saved models for the current user, with dataset info."""
    models = session.exec(
        select(Model)
        .where(Model.is_user_saved == True)
        .order_by(Model.saved_at.desc())
    ).all()

    result = []
    for m in models:
        run = session.get(Run, m.run_id)
        if not run or run.user_id != current_user.id:
            continue  # skip models that don't belong to the user
        ds = session.get(Dataset, run.dataset_id)
        result.append(SavedModelOut(
            id=m.id,
            run_id=m.run_id,
            model_type=m.model_type,
            model_label=m.model_label,
            metrics=json.loads(m.metrics) if m.metrics else None,
            is_best=m.is_best,
            saved_at=m.saved_at,
            created_at=m.created_at,
            dataset_id=run.dataset_id,
            dataset_filename=ds.filename if ds else "Unknown",
            target_column=run.target_column,
            task_type=run.task_type,
        ))
    return result


@router.get("/{model_id}/schema")
def get_model_schema(
    model_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return column schema from a model's artifact for form generation."""
    model_obj = session.get(Model, model_id)
    if not model_obj:
        raise HTTPException(404, "Model not found")
    run = session.get(Run, model_obj.run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Model not found")
    if not model_obj.artifact_path or not os.path.exists(model_obj.artifact_path):
        raise HTTPException(404, "Model artifact not found on disk")

    artifact = joblib.load(model_obj.artifact_path)
    columns = artifact.get("columns", [])
    task_type = artifact.get("task_type", run.task_type)
    label_classes = artifact.get("label_classes")

    # Build column info for form generation (basic types inferred from sample)
    col_info = []
    for c in columns:
        col_info.append({
            "name": c,
            "dtype": "object",
            "nullable": True,
            "n_unique": 0,
            "sample_values": [],
            "is_numeric": False,
            "is_datetime": False,
        })

    return {
        "columns": col_info,
        "target_column": run.target_column,
        "excluded_columns": [],
        "task_type": task_type,
        "model_type": model_obj.model_type,
        "model_label": model_obj.model_label or model_obj.model_type,
    }


@router.post("/{model_id}/predict", response_model=PredictResponse)
def predict_with_saved_model(
    model_id: int,
    body: PredictRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Run prediction using a specific model (saved or not) by its ID."""
    model_obj = session.get(Model, model_id)
    if not model_obj:
        raise HTTPException(404, "Model not found")
    # Verify ownership via the run
    run = session.get(Run, model_obj.run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Model not found")

    try:
        return _predict_with_model(model_obj, body.features, run.task_type)
    except Exception as e:
        raise HTTPException(400, f"Prediction failed: {e}")
