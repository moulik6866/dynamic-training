"""Final training run — saves baseline + top 3 to DB correctly."""
import sys, os, json, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sqlmodel import Session, select

from backend.database import engine
from backend.models import Dataset, Run, Model, User
from backend.services.preprocessing import build_preprocessing_pipeline
from backend.services.training import run_training, _encode_labels
from backend.services.evaluation import evaluate_model

user_id = 1
dataset_id = 1

with Session(engine) as session:
    ds = session.get(Dataset, dataset_id)
    
    # Create a new run
    run = Run(
        dataset_id=ds.id,
        user_id=user_id,
        task_type=ds.task_type,
        target_column=ds.target_column,
        metric=ds.primary_metric,
        status="running",
        split_strategy=ds.split_strategy,
        notes="Final training - baseline + top 3",
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    run_id = run.id
    print(f"Run #{run_id}")
    
    try:
        profile = json.loads(ds.profile) if ds.profile else {}
        file_path = profile.get("stored_file_path")
        if not file_path or not os.path.exists(file_path):
            raise FileNotFoundError(f"Dataset file not found: {file_path}")
        
        df = pd.read_csv(file_path)
        target_col = ds.target_column
        raw_excluded = ds.excluded_columns
        excluded = raw_excluded if isinstance(raw_excluded, list) else (json.loads(raw_excluded) if raw_excluded else [])
        
        X = df.drop(columns=[target_col] + excluded)
        y = df[target_col]
        
        stratify = y if run.task_type == "classification" and ds.split_strategy == "stratified" else None
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=stratify
        )
        
        preproc_pipeline = build_preprocessing_pipeline(X_train, y_train, run.task_type)
        
        label_encoder = None
        if run.task_type == "classification":
            y_train, label_encoder = _encode_labels(y_train)
            if label_encoder is not None:
                y_test = label_encoder.transform(y_test)
        
        print("Training...")
        results, _, _ = run_training(
            preproc_pipeline, X_train, y_train, X_test, y_test, run.task_type, run.metric,
            label_encoder=label_encoder,
        )
        print(f"  {len(results)} models trained")
        
        # Evaluate
        artifact_dir = os.path.join("artifacts")
        os.makedirs(artifact_dir, exist_ok=True)
        import joblib
        
        for mr in results:
            metrics = evaluate_model(
                mr["model"], X_test, y_test, run.task_type, run.metric,
                mr.get("pipeline", preproc_pipeline)
            )
            mr["metrics"] = metrics
        
        # Filter: baseline + top 3 by metric score
        higher_is_better = run.metric in ("accuracy", "f1", "roc_auc", "precision", "recall", "r2")
        baseline_result = None
        candidate_results = []
        
        for r in results:
            score = r["metrics"].get(run.metric)
            r["_score"] = score if score is not None else 0
            if r["is_baseline"]:
                baseline_result = r
            else:
                candidate_results.append(r)
        
        candidate_results.sort(key=lambda x: x["_score"], reverse=higher_is_better)
        top_candidates = candidate_results[:3]
        
        filtered = [baseline_result] if baseline_result else []
        filtered.extend(top_candidates)
        filtered = [r for r in filtered if r is not None]
        
        print(f"  Saving {len(filtered)} models:")
        
        _first_le = next((r.get("label_encoder") for r in filtered if r.get("label_encoder")), None)
        label_classes = _first_le.classes_.tolist() if _first_le is not None else None
        
        best_score = None
        best_model_type = None
        
        for mr in filtered:
            # Feature importance
            fi = None
            try:
                if hasattr(mr["model"], "feature_importances_"):
                    imp = mr["model"].feature_importances_
                    names = X_train.columns.tolist()
                    if len(names) == len(imp):
                        fi = {str(n): float(v) for n, v in zip(names, imp)}
                elif hasattr(mr["model"], "coef_"):
                    raw = mr["model"].coef_
                    if hasattr(raw, "flatten"):
                        raw = raw.flatten()
                    raw = np.abs(raw).tolist()
                    names = X_train.columns.tolist()
                    if len(names) == len(raw):
                        fi = {str(n): float(v) for n, v in zip(names, raw)}
            except Exception:
                pass
            
            # Save artifact
            artifact_path = os.path.abspath(os.path.join(artifact_dir, f"run_{run_id}_{mr['model_type']}.joblib"))
            joblib.dump({
                "model": mr["model"],
                "pipeline": mr.get("pipeline", preproc_pipeline),
                "columns": list(X_train.columns),
                "task_type": run.task_type,
                "label_classes": label_classes,
            }, artifact_path)
            
            # Track best
            if not mr["is_baseline"]:
                score = mr["_score"]
                if best_score is None or (higher_is_better and score > best_score) or (not higher_is_better and score < best_score):
                    best_score = score
                    best_model_type = mr["model_type"]
            
            # Save to DB
            db_model = Model(
                run_id=run_id,
                model_type=mr["model_type"],
                model_label=mr.get("label", mr["model_type"]),
                hyperparameters=json.dumps(mr.get("hyperparameters", {}), default=str),
                metrics=json.dumps(mr["metrics"], default=str),
                feature_importance=json.dumps(fi, default=str) if fi else None,
                artifact_path=artifact_path,
                is_baseline=mr.get("is_baseline", False),
            )
            session.add(db_model)
            print(f"    {mr['model_type']}: baseline={mr.get('is_baseline', False)}")
        
        # Mark best
        if best_model_type:
            session.flush()  # Ensure models are in DB before querying
            best_m = session.exec(
                select(Model).where(Model.run_id == run_id, Model.model_type == best_model_type)
            ).first()
            if best_m:
                best_m.is_best = True
                session.add(best_m)
                print(f"  Best: {best_model_type}")
        
        # Update run
        run.status = "done"
        run.completed_at = datetime.now(timezone.utc)
        agg_metrics = {m["model_type"]: m["metrics"] for m in filtered}
        if label_classes is not None:
            agg_metrics["_label_classes"] = label_classes
        run.metrics = json.dumps(agg_metrics, default=str)
        session.add(run)
        session.commit()
        
        # Verify
        saved = session.exec(select(Model).where(Model.run_id == run_id)).all()
        print(f"\n  DB models: {len(saved)}")
        for m in saved:
            print(f"    #{m.id}: {m.model_type} (baseline={m.is_baseline}, best={m.is_best})")
        
    except Exception as e:
        traceback.print_exc()
        run.status = "failed"
        run.error_message = f"{type(e).__name__}: {str(e)}"
        session.add(run)
        session.commit()
        print(f"\nRun #{run_id} failed: {e}")
