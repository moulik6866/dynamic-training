"""Debug training - simpler approach with flushing."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

print("Starting debug script...", flush=True)

from backend.database import engine
from sqlmodel import Session, select
from backend.models import Dataset, Run, Model

print("Imports done", flush=True)

with Session(engine) as session:
    run = session.get(Run, 4)
    ds = session.get(Dataset, 1)
    print(f"Run status: {run.status}", flush=True)
    print(f"Run metric: {run.metric}", flush=True)
    print(f"DS target: {ds.target_column}", flush=True)
    
    # Check error
    print(f"Run error: {run.error_message}", flush=True)
    
    # Get the actual error from the background thread
    # The background thread printed to stdout - but we can't see it
    # Let's just run the training again
    
    import pandas as pd
    print("Loading data...", flush=True)
    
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
    
    print(f"File: {file_path}", flush=True)
    df = pd.read_csv(file_path)
    print(f"Shape: {df.shape}", flush=True)
    
    target_col = ds.target_column
    raw_excluded = ds.excluded_columns
    excluded = raw_excluded if isinstance(raw_excluded, list) else (json.loads(raw_excluded) if raw_excluded else [])
    print(f"Excluded: {excluded}", flush=True)
    
    from sklearn.model_selection import train_test_split
    X = df.drop(columns=[target_col] + excluded)
    y = df[target_col]
    
    stratify = y if run.task_type == "classification" and ds.split_strategy == "stratified" else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=stratify
    )
    print(f"Train: {X_train.shape}, Test: {X_test.shape}", flush=True)
    
    from backend.services.preprocessing import build_preprocessing_pipeline
    preproc_pipeline = build_preprocessing_pipeline(X_train, y_train, run.task_type)
    print("Pipeline built", flush=True)
    
    from backend.services.training import run_training, _encode_labels
    label_encoder = None
    if run.task_type == "classification":
        y_train, label_encoder = _encode_labels(y_train)
        if label_encoder is not None:
            y_test = label_encoder.transform(y_test)
        print(f"y_train unique after encoding: {sorted(set(y_train))}", flush=True)
        print(f"Label encoder: {label_encoder}", flush=True)
    
    print("Starting run_training...", flush=True)
    results, best_type, second_type = run_training(
        preproc_pipeline, X_train, y_train, X_test, y_test, run.task_type, run.metric,
        label_encoder=label_encoder,
    )
    print(f"Results: {len(results)} models", flush=True)
    
    from backend.services.evaluation import evaluate_model
    for i, mr in enumerate(results):
        print(f"Evaluating {i}: {mr['model_type']}...", flush=True)
        try:
            metrics = evaluate_model(
                mr["model"], X_test, y_test, run.task_type, run.metric,
                mr.get("pipeline", preproc_pipeline)
            )
            mr["metrics"] = metrics
            print(f"  OK: {json.dumps({k:v for k,v in metrics.items() if isinstance(v, (int, float))}, default=str)[:100]}", flush=True)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"  FAILED: {e}", flush=True)
            raise
    
    print("Filtering...", flush=True)
    higher_is_better = run.metric in ("accuracy", "f1", "roc_auc", "precision", "recall", "r2")
    baseline_result = None
    candidate_results = []
    
    for r in results:
        if r["is_baseline"]:
            baseline_result = r
            print(f"  Baseline: {r['model_type']}", flush=True)
        else:
            score = r["metrics"].get(run.metric)
            print(f"  Candidate {r['model_type']}: {run.metric}={score}", flush=True)
            print(f"    Metrics keys: {list(r['metrics'].keys())}", flush=True)
            if score is None:
                for k, v in r["metrics"].items():
                    if isinstance(v, (int, float)):
                        score = v
                        break
            print(f"    Final score: {score}", flush=True)
            r["_score"] = score if score is not None else 0
            candidate_results.append(r)
    
    print(f"Sorting {len(candidate_results)} candidates...", flush=True)
    candidate_results.sort(key=lambda x: x["_score"], reverse=higher_is_better)
    print("Done!", flush=True)
