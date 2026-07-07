"""Model training — baseline, candidates, and Optuna HPO."""

import numpy as np
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.model_selection import cross_val_score
from sklearn.preprocessing import LabelEncoder
import optuna


def _resolve_scoring_metric(metric: str, y_train) -> str:
    """Map user-facing metric to sklearn's scoring string.

    Handles multiclass: f1 -> f1_macro, precision -> precision_macro, etc.
    """
    n_classes = len(np.unique(y_train))
    is_multiclass = n_classes > 2

    # Metrics that are fine as-is for multiclass
    multiclass_safe = {"accuracy", "roc_auc", "r2", "rmse", "mae", "mse"}

    if metric in multiclass_safe:
        return metric

    # These need _macro suffix for multiclass
    if is_multiclass and metric in ("f1", "precision", "recall"):
        return f"{metric}_macro"

    # For binary, the plain metric name works
    return metric


def _encode_labels(y):
    """Encode labels to 0-based contiguous integers if needed.

    XGBoost/LightGBM require 0-based contiguous labels for multiclass.
    If labels already are 0-based contiguous ints, return as-is (no-op).
    Otherwise, encode via LabelEncoder.

    Returns (encoded_y, label_encoder_or_None).
    """
    unique_vals = sorted(set(y))
    is_already_0based = (
        all(isinstance(v, (int, np.integer)) for v in unique_vals) and
        unique_vals == list(range(len(unique_vals)))
    )
    if is_already_0based:
        return y, None  # Already 0-based contiguous — no encoding needed

    le = LabelEncoder()
    y_encoded = le.fit_transform(y)
    return y_encoded, le


def run_training(preproc_pipeline, X_train, y_train, X_test, y_test, task_type, metric, label_encoder=None):
    """Run full training: baseline -> candidates -> HPO on best candidate.

    Args:
        label_encoder: optional LabelEncoder if y_train/y_test were encoded to 0-based ints.
                       If None, labels are assumed already suitable for all models.

    Returns:
        tuple of (list of model result dicts, best_candidate_model_type or None, second_best_candidate_model_type or None)
    """
    results = []

    # Resolve scoring metric for multiclass targets
    cv_metric = _resolve_scoring_metric(metric, y_train)
    if cv_metric != metric:
        print(f"Detected multiclass target ({len(np.unique(y_train))} classes), using '{cv_metric}' for CV scoring")

    # ---- 1. Baseline (train on transformed data for consistency) ----
    X_train_transformed = preproc_pipeline.fit_transform(X_train)
    X_test_transformed = preproc_pipeline.transform(X_test)

    baseline = _train_baseline(X_train_transformed, y_train, task_type)
    results.append({
        "model": baseline,
        "model_type": "baseline",
        "label": f"Baseline ({'most_frequent' if task_type == 'classification' else 'mean'})",
        "is_baseline": True,
        "hyperparameters": {},
        "pipeline": preproc_pipeline,
        "label_encoder": label_encoder,
    })



    # ---- 2. Candidates ----
    if task_type == "classification":
        candidates = [
            ("logistic_regression", LogisticRegression(max_iter=2000, random_state=42)),
            ("random_forest", RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)),
            ("gradient_boosting", GradientBoostingClassifier(n_estimators=100, random_state=42)),
        ]
    else:
        candidates = [
            ("ridge", Ridge(random_state=42)),
            ("random_forest", RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)),
            ("gradient_boosting", GradientBoostingRegressor(n_estimators=100, random_state=42)),
        ]

    # Try xgboost if available
    try:
        from xgboost import XGBClassifier, XGBRegressor
        if task_type == "classification":
            candidates.append(("xgboost", XGBClassifier(n_estimators=100, random_state=42, eval_metric="logloss", verbosity=0)))
        else:
            candidates.append(("xgboost", XGBRegressor(n_estimators=100, random_state=42, verbosity=0)))
    except ImportError:
        pass

    # Try lightgbm if available
    try:
        import lightgbm as lgb
        if task_type == "classification":
            candidates.append(("lightgbm", lgb.LGBMClassifier(n_estimators=100, random_state=42, verbosity=-1)))
        else:
            candidates.append(("lightgbm", lgb.LGBMRegressor(n_estimators=100, random_state=42, verbosity=-1)))
    except ImportError:
        pass

    # Train candidates on already-transformed data
    for name, model in candidates:
        try:
            model.fit(X_train_transformed, y_train)
            results.append({
                "model": model,
                "model_type": name,
                "label": name.replace("_", " ").title(),
                "is_baseline": False,
                "hyperparameters": model.get_params(),
                "pipeline": preproc_pipeline,
                "label_encoder": label_encoder,
            })
        except Exception as e:
            print(f"Warning: {name} failed: {e}")

    # ---- 3. Select best and 2nd best candidates for HPO ----
    higher_is_better = cv_metric in ("accuracy", "f1", "f1_macro", "roc_auc", "precision", "precision_macro", "recall", "recall_macro", "r2")
    best_candidate = None
    best_cv_score = None
    best_candidate_model_type = None
    second_best_candidate = None
    second_best_cv_score = None
    second_best_candidate_model_type = None

    # Adjust CV folds based on dataset size AND per-class counts
    n_samples = len(X_train)
    cv_folds = min(5, n_samples // 2) if n_samples >= 4 else 2
    if task_type == "classification":
        min_class_count = min(np.bincount(y_train.astype(int)))
        cv_folds = min(cv_folds, min_class_count)

    for r in results:
        if r["is_baseline"]:
            continue
        try:
            scores = cross_val_score(r["model"], X_train_transformed, y_train, cv=cv_folds, scoring=cv_metric, n_jobs=-1)
            cv_score = scores.mean()
            # Check if this score beats the current best
            if best_cv_score is None or (higher_is_better and cv_score > best_cv_score) or (not higher_is_better and cv_score < best_cv_score):
                # Shift current best to second best
                second_best_candidate = best_candidate
                second_best_cv_score = best_cv_score
                second_best_candidate_model_type = best_candidate_model_type
                # New best
                best_cv_score = cv_score
                best_candidate = r["model"].__class__
                best_candidate_model_type = r["model_type"]
            elif second_best_cv_score is None or (higher_is_better and cv_score > second_best_cv_score) or (not higher_is_better and cv_score < second_best_cv_score):
                second_best_cv_score = cv_score
                second_best_candidate = r["model"].__class__
                second_best_candidate_model_type = r["model_type"]
        except Exception as e:
            print(f"CV failed for {r['model_type']}: {e}")

    # ---- 4. Optuna HPO on best candidate ----
    if best_candidate is not None:
        n_trials = max(5, min(30, int(n_samples * 0.1)))
        if n_trials >= 3:
            try:
                study = optuna.create_study(direction="maximize" if higher_is_better else "minimize")
                study.optimize(
                    lambda trial: _objective(trial, best_candidate, X_train_transformed, y_train, task_type, cv_metric, cv_folds),
                    n_trials=n_trials,
                    show_progress_bar=False,
                )
                best_params = study.best_params
                best_hpo_model = best_candidate(**best_params, random_state=42)
                best_hpo_model.fit(X_train_transformed, y_train)
                results.append({
                    "model": best_hpo_model,
                    "model_type": f"{best_candidate_model_type}_tuned",
                    "label": f"{best_candidate_model_type.replace('_', ' ').title()} (Tuned)",
                    "is_baseline": False,
                    "hyperparameters": best_params,
                    "pipeline": preproc_pipeline,
                    "label_encoder": label_encoder,
                })
            except Exception as e:
                print(f"HPO skipped: {e}")
        else:
            print(f"HPO skipped: too few samples ({n_samples}) for meaningful tuning")
    else:
        print("HPO skipped: no viable candidate model found via CV")

    return results, best_candidate_model_type, second_best_candidate_model_type


def _train_baseline(X_train, y_train, task_type):
    if task_type == "classification":
        model = DummyClassifier(strategy="most_frequent", random_state=42)
    else:
        model = DummyRegressor(strategy="mean")
    model.fit(X_train, y_train)  # trains on raw (non-transformed) data
    return model


def _objective(trial, model_class, X_train, y_train, task_type, cv_metric, cv_folds=3):
    """Optuna objective — suggest hyperparams for model_class.

    cv_metric is already resolved for multiclass (e.g., 'f1_macro').
    cv_folds: number of CV folds, adjusted for small/minority classes.
    """

    params = {}

    if model_class is LogisticRegression:
        params["C"] = trial.suggest_float("C", 1e-4, 1e2, log=True)
    elif model_class is Ridge:
        params["alpha"] = trial.suggest_float("alpha", 1e-4, 1e2, log=True)
    elif "RandomForest" in model_class.__name__:
        params["n_estimators"] = trial.suggest_int("n_estimators", 50, 300, step=50)
        params["max_depth"] = trial.suggest_int("max_depth", 3, 20)
        params["min_samples_split"] = trial.suggest_int("min_samples_split", 2, 20)
        params["min_samples_leaf"] = trial.suggest_int("min_samples_leaf", 1, 10)
    elif "GradientBoosting" in model_class.__name__:
        params["n_estimators"] = trial.suggest_int("n_estimators", 50, 300, step=50)
        params["learning_rate"] = trial.suggest_float("learning_rate", 0.01, 0.3, log=True)
        params["max_depth"] = trial.suggest_int("max_depth", 3, 10)
        params["min_samples_split"] = trial.suggest_int("min_samples_split", 2, 20)
    elif "XGB" in model_class.__name__:
        params["n_estimators"] = trial.suggest_int("n_estimators", 50, 300, step=50)
        params["learning_rate"] = trial.suggest_float("learning_rate", 0.01, 0.3, log=True)
        params["max_depth"] = trial.suggest_int("max_depth", 3, 10)
        params["subsample"] = trial.suggest_float("subsample", 0.5, 1.0)
    elif "LGBM" in model_class.__name__:
        params["n_estimators"] = trial.suggest_int("n_estimators", 50, 300, step=50)
        params["learning_rate"] = trial.suggest_float("learning_rate", 0.01, 0.3, log=True)
        params["max_depth"] = trial.suggest_int("max_depth", 3, 10)
        params["num_leaves"] = trial.suggest_int("num_leaves", 10, 100)
        params["subsample"] = trial.suggest_float("subsample", 0.5, 1.0)

    # Some models don't accept n_jobs / random_state
    model_kwargs = {"random_state": 42}
    if model_class is not Ridge:
        model_kwargs["n_jobs"] = -1
    model = model_class(**params, **model_kwargs)
    scores = cross_val_score(model, X_train, y_train, cv=cv_folds, scoring=cv_metric, n_jobs=-1)
    return scores.mean()
