"""Run routes — trigger training, list runs, get status & results."""

import json
import os
import threading
from datetime import datetime, timezone

import numpy as np

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.database import get_session
from backend.models import Dataset, Run, Model, User
from backend.auth import get_current_user
from backend.schemas import RunOut, RunCreate, ModelOut
from backend.services.preprocessing import build_preprocessing_pipeline
from backend.services.training import run_training, _encode_labels
from backend.services.evaluation import evaluate_model

router = APIRouter(prefix="/runs", tags=["runs"])


# ── Helpers ─────────────────────────────────────────────────────────────────

def _run_to_out(r: Run) -> RunOut:
    metrics = json.loads(r.metrics) if r.metrics else None
    return RunOut(
        id=r.id,
        dataset_id=r.dataset_id,
        user_id=r.user_id,
        task_type=r.task_type,
        target_column=r.target_column,
        metric=r.metric,
        status=r.status,
        error_message=r.error_message,
        created_at=r.created_at,
        completed_at=r.completed_at,
        metrics=metrics,
        split_strategy=r.split_strategy,
        notes=r.notes,
    )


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
        created_at=m.created_at,
    )


# ── Routes ──────────────────────────────────────────────────────────────────

@router.post("/", response_model=RunOut)
def create_run(
    body: RunCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a new training run (queued). Actual training runs in background."""
    ds = session.get(Dataset, body.dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")

    if not ds.target_column or not ds.task_type or not ds.primary_metric:
        raise HTTPException(400, "Dataset not fully configured (Phase 0 incomplete)")

    run = Run(
        dataset_id=ds.id,
        user_id=current_user.id,
        task_type=ds.task_type,
        target_column=ds.target_column,
        metric=ds.primary_metric,
        status="queued",
        split_strategy=ds.split_strategy,
        notes=body.notes,
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    # Launch training in background thread
    thread = threading.Thread(
        target=_background_train,
        args=(run.id, ds.id, current_user.id),
        daemon=True,
    )
    thread.start()

    return _run_to_out(run)


@router.get("/", response_model=list[RunOut])
def list_runs(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    runs = session.exec(
        select(Run)
        .where(Run.user_id == current_user.id)
        .order_by(Run.created_at.desc())
    ).all()
    return [_run_to_out(r) for r in runs]


@router.get("/{run_id}", response_model=RunOut)
def get_run(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    return _run_to_out(run)


@router.get("/{run_id}/status")
def get_run_status(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Lightweight status poll endpoint."""
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    return {"id": run.id, "status": run.status, "error_message": run.error_message}


@router.get("/{run_id}/models", response_model=list[ModelOut])
def list_run_models(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    models = session.exec(
        select(Model).where(Model.run_id == run_id)
    ).all()
    return [_model_to_out(m) for m in models]


@router.get("/{run_id}/feature-importance")
def get_feature_importance(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Get feature importance from the best model of this run."""
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    best = session.exec(
        select(Model).where(Model.run_id == run_id, Model.is_best == True)
    ).first()
    if not best:
        raise HTTPException(404, "No best model found for this run")
    fi = json.loads(best.feature_importance) if best.feature_importance else None
    return {"model_type": best.model_type, "feature_importance": fi}


@router.get("/{run_id}/confusion-matrix")
def get_confusion_matrix(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Get confusion matrix from the best model (classification only)."""
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    best = session.exec(
        select(Model).where(Model.run_id == run_id, Model.is_best == True)
    ).first()
    if not best:
        raise HTTPException(404, "No best model found for this run")
    metrics = json.loads(best.metrics) if best.metrics else {}
    cm = metrics.get("confusion_matrix")
    return {"confusion_matrix": cm}


@router.get("/{run_id}/residuals")
def get_residuals(
    run_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Get residuals from the best model (regression only)."""
    run = session.get(Run, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(404, "Run not found")
    best = session.exec(
        select(Model).where(Model.run_id == run_id, Model.is_best == True)
    ).first()
    if not best:
        raise HTTPException(404, "No best model found for this run")
    metrics = json.loads(best.metrics) if best.metrics else {}
    residuals = metrics.get("residuals")
    return {"residuals": residuals}


# ── Background Training ─────────────────────────────────────────────────────

def _background_train(run_id: int, dataset_id: int, user_id: int):
    """Run training in a background thread. Updates DB inline."""
    # Ensure imports work in background thread (add project root to path)
    import sys
    _project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _project_root not in sys.path:
        sys.path.insert(0, _project_root)

    from backend.database import engine
    from sqlmodel import Session as Sesh

    with Sesh(engine) as session:
        run = session.get(Run, run_id)
        ds = session.get(Dataset, dataset_id)
        if not run or not ds:
            return

        try:
            run.status = "running"
            run.error_message = None
            session.add(run)
            session.commit()

            # Load data
            import pandas as pd
            file_path = _get_ds_file_path(ds)
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"Dataset file not found: {file_path}")
            df = pd.read_csv(file_path)
            if df.empty:
                raise ValueError("Dataset is empty")

            target_col = ds.target_column
            excluded = ds.excluded_columns if ds.excluded_columns else []

            # Split data
            from sklearn.model_selection import train_test_split
            X = df.drop(columns=[target_col] + excluded)
            y = df[target_col]

            if len(df) < 5:
                raise ValueError(f"Dataset too small ({len(df)} rows). Need at least 5.")

            stratify = y if run.task_type == "classification" and ds.split_strategy == "stratified" else None
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=stratify
            )

            # Build preprocessing pipeline
            preproc_pipeline = build_preprocessing_pipeline(X_train, y_train, run.task_type)

            # Encode labels to 0-based contiguous integers (required by XGBoost/LightGBM)
            label_encoder = None
            if run.task_type == "classification":
                y_train, label_encoder = _encode_labels(y_train)
                if label_encoder is not None:
                    y_test = label_encoder.transform(y_test)

            # Run training (baseline + candidates + HPO)
            results, _, _ = run_training(
                preproc_pipeline, X_train, y_train, X_test, y_test, run.task_type, run.metric,
                label_encoder=label_encoder,
            )

            if not results:
                raise RuntimeError("No models were trained")

            # Evaluate ALL trained models on the test set first
            artifact_dir = os.path.join(
                os.path.dirname(__file__), "..", "..", "artifacts"
            )
            os.makedirs(artifact_dir, exist_ok=True)

            import joblib

            for model_result in results:
                metrics_dict = evaluate_model(
                    model_result["model"], X_test, y_test, run.task_type, run.metric,
                    model_result.get("pipeline", preproc_pipeline)
                )
                model_result["metrics"] = metrics_dict

            # Keep only: baseline (always) + top 3 by primary metric
            higher_is_better = run.metric in ("accuracy", "f1", "roc_auc", "precision", "recall", "r2")
            baseline_result = None
            candidate_results = []
            for r in results:
                # Extract metric score (or 0 for baseline since we never consider baseline as best)
                score = r["metrics"].get(run.metric)
                if score is None:
                    for k, v in r["metrics"].items():
                        if isinstance(v, (int, float)):
                            score = v
                            break
                r["_score"] = score if score is not None else 0
                if r["is_baseline"]:
                    baseline_result = r
                else:
                    candidate_results.append(r)

            # Sort candidates by metric (best first)
            candidate_results.sort(
                key=lambda x: x["_score"],
                reverse=higher_is_better,
            )

            # Take top 3 + baseline (4 max)
            top_candidates = candidate_results[:3]
            filtered_results = [baseline_result] if baseline_result else []
            filtered_results.extend(top_candidates)
            # Remove any None entries
            filtered_results = [r for r in filtered_results if r is not None]

            # Evaluate each kept model and save to disk/DB
            best_score = None
            best_model_type = None

            # Capture label classes for run-level metrics (all models share the same encoder)
            _first_le = next((r.get("label_encoder") for r in filtered_results if r.get("label_encoder")), None)
            label_classes = _first_le.classes_.tolist() if _first_le is not None else None

            for model_result in filtered_results:
                metrics_dict = model_result["metrics"]

                # Get feature importance
                fi = _extract_feature_importance(model_result["model"], preproc_pipeline, X_train)
                model_result["feature_importance"] = fi

                # Save model artifact (include label_encoder for decoding predictions)
                artifact_path = os.path.join(artifact_dir, f"run_{run_id}_{model_result['model_type']}.joblib")
                joblib.dump({
                    "model": model_result["model"],
                    "pipeline": model_result.get("pipeline", preproc_pipeline),
                    "columns": list(X_train.columns),
                    "task_type": run.task_type,
                    "label_classes": label_classes,
                }, artifact_path)

                # Save to DB (baseline included)
                db_model = Model(
                    run_id=run_id,
                    model_type=model_result["model_type"],
                    model_label=model_result.get("label", model_result["model_type"]),
                    hyperparameters=json.dumps(model_result.get("hyperparameters", {}), default=str),
                    metrics=json.dumps(metrics_dict, default=str),
                    feature_importance=json.dumps(fi, default=str) if fi else None,
                    artifact_path=artifact_path,
                    is_baseline=model_result.get("is_baseline", False),
                )
                session.add(db_model)

                # Track best model (skip baseline)
                if not model_result["is_baseline"]:
                    score = model_result["_score"]
                    if best_score is None or (higher_is_better and score > best_score) or (not higher_is_better and score < best_score):
                        best_score = score
                        best_model_type = model_result["model_type"]

            # Mark best model (flush pending models so they're queryable)
            session.flush()
            if best_model_type:
                best_model = session.exec(
                    select(Model).where(Model.run_id == run_id, Model.model_type == best_model_type)
                ).first()
                if best_model:
                    best_model.is_best = True
                    session.add(best_model)

            # Update run
            run.status = "done"
            run.completed_at = datetime.now(timezone.utc)
            # Store aggregate metrics (include label mapping for decoding)
            agg_metrics = {m["model_type"]: m["metrics"] for m in filtered_results}
            if label_classes is not None:
                agg_metrics["_label_classes"] = label_classes
            run.metrics = json.dumps(agg_metrics, default=str)
            session.add(run)
            session.commit()

        except Exception as e:
            import traceback
            error_msg = traceback.format_exc()
            print(f"Training failed for run {run_id}: {error_msg}")
            run.status = "failed"
            # Include full traceback for debugging
            tb_str = "".join(traceback.format_exception(type(e), e, e.__traceback__))
            run.error_message = f"{type(e).__name__}: {str(e)}\n{tb_str[:2000]}"
            session.add(run)
            session.commit()


def _get_ds_file_path(ds: Dataset) -> str:
    """Find the dataset file. First try profile's stored path, then search uploads dir."""
    # Try from profile first
    if ds.profile:
        try:
            profile = json.loads(ds.profile) if isinstance(ds.profile, str) else ds.profile
            stored_path = profile.get("stored_file_path")
            if stored_path and os.path.exists(stored_path):
                return stored_path
        except Exception:
            pass

    # Fallback: search uploads directory
    upload_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uploads")
    if os.path.isdir(upload_dir):
        for fname in os.listdir(upload_dir):
            if fname.endswith(ds.filename) and str(ds.user_id) in fname:
                return os.path.join(upload_dir, fname)
    return os.path.join(upload_dir, f"{ds.user_id}_{ds.filename}")


def _extract_feature_importance(model, pipeline, X_train):
    """Extract feature importance mapped back to ORIGINAL column names.

    ColumnTransformer prefixes (e.g. 'numeric__', 'low_card_cat__') and
    OneHotEncoder category suffixes (e.g. '_blue', '_LA') are stripped so
    that importance is aggregated at the original-feature level. This allows
    the frontend to rank features by their true importance regardless of
    how they were preprocessed.
    """
    try:
        # ----- get raw importance values -----------------------------------
        if hasattr(model, "feature_importances_"):
            importances = model.feature_importances_
        elif hasattr(model, "coef_"):
            raw = model.coef_
            if hasattr(raw, "flatten"):
                coef_1d = raw.flatten()
            else:
                coef_1d = raw
            # Use absolute values — sign tells direction, not magnitude
            importances = np.abs(coef_1d)
        else:
            return None

        importances = importances.tolist() if hasattr(importances, "tolist") else list(importances)

        # ----- get post-pipeline feature names -----------------------------
        try:
            pipeline_names = pipeline.get_feature_names_out()
        except Exception:
            pipeline_names = list(X_train.columns)

        if len(pipeline_names) != len(importances):
            pipeline_names = list(X_train.columns)

        if len(pipeline_names) != len(importances):
            return None  # still mismatched — can't align

        # ----- map back to original column names ---------------------------
        original_cols = list(X_train.columns)
        result: dict[str, float] = {}

        for fn, imp in zip(pipeline_names, importances):
            # Strip the transformer prefix:  "numeric__age" -> "age"
            raw_name = str(fn)
            if "__" in raw_name:
                raw_name = raw_name.split("__", 1)[1]

            # Try exact match first
            if raw_name in original_cols:
                result[raw_name] = result.get(raw_name, 0.0) + float(imp)
                continue

            # Try prefix match: "signup_date_year" -> original col "signup_date"
            matched = False
            for col in original_cols:
                prefix = col + "_"
                if raw_name.startswith(prefix):
                    result[col] = result.get(col, 0.0) + float(imp)
                    matched = True
                    break

            if not matched:
                # Fallback: use the stripped name as-is
                result[raw_name] = result.get(raw_name, 0.0) + float(imp)

        return result

    except Exception:
        pass
    return None
