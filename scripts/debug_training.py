"""Debug: run the background training function inline to see the full traceback."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import engine
from sqlmodel import Session, select
from backend.models import Dataset, Run, Model
import traceback

# Replicate _background_train for run #4
run_id = 4
dataset_id = 1
user_id = 1

from sqlmodel import Session as Sesh

with Sesh(engine) as session:
    run = session.get(Run, run_id)
    ds = session.get(Dataset, dataset_id)
    print(f"Run: {run.status if run else None}")
    print(f"Dataset: {ds.filename if ds else None}")
    print(f"Metric: {run.metric if run else None}")
    
    if run and ds:
        try:
            run.status = "running"
            session.add(run)
            session.commit()
            
            import pandas as pd
            file_path = None
            profile = json.loads(ds.profile) if ds.profile else {}
            stored = profile.get("stored_file_path")
            if stored and os.path.exists(stored):
                file_path = stored
            else:
                upload_dir = os.path.join("data", "uploads")
                for fname in os.listdir(upload_dir):
                    if fname.endswith(ds.filename) and str(ds.user_id) in fname:
                        file_path = os.path.join(upload_dir, fname)
            
            print(f"File path: {file_path}")
            df = pd.read_csv(file_path)
            target_col = ds.target_column
            raw_excluded = ds.excluded_columns
            excluded = raw_excluded if isinstance(raw_excluded, list) else (json.loads(raw_excluded) if raw_excluded else [])
            print(f"Target: {target_col}, Excluded: {excluded}")
            
            from sklearn.model_selection import train_test_split
            X = df.drop(columns=[target_col] + excluded)
            y = df[target_col]
            
            stratify = y if run.task_type == "classification" and ds.split_strategy == "stratified" else None
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=stratify
            )
            print(f"X_train: {X_train.shape}, X_test: {X_test.shape}")
            
            from backend.services.preprocessing import build_preprocessing_pipeline
            preproc_pipeline = build_preprocessing_pipeline(X_train, y_train, run.task_type)
            
            from backend.services.training import run_training, _encode_labels
            label_encoder = None
            if run.task_type == "classification":
                y_train, label_encoder = _encode_labels(y_train)
                if label_encoder is not None:
                    y_test = label_encoder.transform(y_test)
            
            print("Running training...")
            results, _, _ = run_training(
                preproc_pipeline, X_train, y_train, X_test, y_test, run.task_type, run.metric,
                label_encoder=label_encoder,
            )
            print(f"Training done, got {len(results)} results")
            
            for i, r in enumerate(results):
                print(f"  Result {i}: model_type={r['model_type']}, is_baseline={r['is_baseline']}, has_pipeline={'pipeline' in r}")
                if r.get('model_type') == 'baseline':
                    print(f"    Baseline model type: {type(r['model']).__name__}")
            
            # Now evaluate
            from backend.services.evaluation import evaluate_model
            for i, model_result in enumerate(results):
                print(f"Evaluating model {i} ({model_result['model_type']})...")
                try:
                    metrics_dict = evaluate_model(
                        model_result["model"], X_test, y_test, run.task_type, run.metric,
                        model_result.get("pipeline", preproc_pipeline)
                    )
                    model_result["metrics"] = metrics_dict
                    print(f"  Metrics: {json.dumps({k:v for k,v in metrics_dict.items() if isinstance(v, (int, float))}, default=str)[:200]}")
                except Exception as e:
                    print(f"  EVALUATION FAILED: {e}")
                    traceback.print_exc()
                    raise
            
            print("All evaluated. Now filtering...")
            
            higher_is_better = run.metric in ("accuracy", "f1", "roc_auc", "precision", "recall", "r2")
            baseline_result = None
            candidate_results = []
            
            for r in results:
                if r["is_baseline"]:
                    baseline_result = r
                    print(f"  Baseline: {r['model_type']}")
                else:
                    score = r["metrics"].get(run.metric)
                    print(f"  Candidate {r['model_type']}: metric '{run.metric}' = {score}")
                    if score is None:
                        for k, v in r["metrics"].items():
                            if isinstance(v, (int, float)):
                                score = v
                                break
                        print(f"    Fallback score = {score}")
                    r["_score"] = score if score is not None else 0
                    candidate_results.append(r)
            
            print(f"Candidates: {len(candidate_results)}")
            for cr in candidate_results:
                print(f"  {cr['model_type']}: _score={cr['_score']}")
            
            candidate_results.sort(
                key=lambda x: x["_score"],
                reverse=higher_is_better,
            )
            print("Sorted OK")
            
        except Exception as e:
            traceback.print_exc()
            print(f"\nERROR: {type(e).__name__}: {e}")
