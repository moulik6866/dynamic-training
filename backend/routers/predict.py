"""Prediction endpoint — load a run's best model and predict on new data."""

import json
import os
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.database import get_session
from backend.models import Run, Model, User, Dataset
from backend.auth import get_current_user
from backend.schemas import PredictRequest, PredictResponse

router = APIRouter(prefix="/runs", tags=["predict"])


@router.post("/{run_id}/predict", response_model=PredictResponse)
def predict(
    run_id: int,
    body: PredictRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Run prediction using the best model from a completed run."""
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    if run.status != "done":
        raise HTTPException(400, f"Run status is '{run.status}', not 'done'")

    best_model = session.exec(
        select(Model).where(Model.run_id == run_id, Model.is_best == True)
    ).first()
    if not best_model:
        raise HTTPException(404, "No best model found for this run")
    if not best_model.artifact_path or not os.path.exists(best_model.artifact_path):
        raise HTTPException(404, "Model artifact not found on disk")

    import joblib
    artifact = joblib.load(best_model.artifact_path)
    model = artifact["model"]
    pipeline = artifact["pipeline"]
    columns = artifact.get("columns", [])
    task_type = artifact.get("task_type", run.task_type)
    label_classes = artifact.get("label_classes")

    # Build input DataFrame from the features dict
    input_df = pd.DataFrame([body.features])

    # Ensure all expected columns are present
    for col in columns:
        if col not in input_df.columns:
            input_df[col] = np.nan

    # Reorder to match training
    input_df = input_df[columns]

    # Transform and predict
    try:
        X_transformed = pipeline.transform(input_df)
        pred_encoded = model.predict(X_transformed)

        # Decode prediction back to original label if label_classes exist
        pred_val = pred_encoded.tolist()[0] if hasattr(pred_encoded, "tolist") else pred_encoded[0]
        if label_classes is not None:
            pred_val = label_classes[int(pred_val)]

        response = PredictResponse(
            prediction=pred_val,
            model_type=best_model.model_type,
            model_id=best_model.id,
            run_id=run_id,
        )

        # Add probability for classifiers (decode class labels)
        if task_type == "classification" and hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_transformed).tolist()[0]
            if label_classes is not None:
                # Return dict of {label: prob} instead of flat list
                response.probability = {str(label_classes[i]): float(proba[i]) for i in range(len(proba))}
            else:
                response.probability = proba

        return response

    except Exception as e:
        raise HTTPException(400, f"Prediction failed: {e}")


def _predict_with_model(model_obj, features: dict, task_type: str) -> PredictResponse:
    """Helper: load artifact and run prediction for a given model row."""
    import joblib
    if not model_obj.artifact_path or not os.path.exists(model_obj.artifact_path):
        raise HTTPException(404, "Model artifact not found on disk")

    artifact = joblib.load(model_obj.artifact_path)
    model = artifact["model"]
    pipeline = artifact["pipeline"]
    columns = artifact.get("columns", [])
    task_type = artifact.get("task_type", task_type)
    label_classes = artifact.get("label_classes")

    input_df = pd.DataFrame([features])
    for col in columns:
        if col not in input_df.columns:
            input_df[col] = np.nan
    input_df = input_df[columns]

    X_transformed = pipeline.transform(input_df)
    pred_encoded = model.predict(X_transformed)
    pred_val = pred_encoded.tolist()[0] if hasattr(pred_encoded, "tolist") else pred_encoded[0]
    if label_classes is not None:
        pred_val = label_classes[int(pred_val)]

    response = PredictResponse(
        prediction=pred_val,
        model_type=model_obj.model_type,
        model_id=model_obj.id,
        run_id=model_obj.run_id,
    )

    if task_type == "classification" and hasattr(model, "predict_proba"):
        proba = model.predict_proba(X_transformed).tolist()[0]
        if label_classes is not None:
            response.probability = {str(label_classes[i]): float(proba[i]) for i in range(len(proba))}
        else:
            response.probability = proba

    return response
