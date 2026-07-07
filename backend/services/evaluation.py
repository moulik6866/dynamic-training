"""Model evaluation — compute metrics on test set."""

import numpy as np
from sklearn.metrics import (
    accuracy_score, f1_score, roc_auc_score, precision_score, recall_score,
    mean_squared_error, mean_absolute_error, r2_score,
    confusion_matrix,
)


def evaluate_model(model, X_test, y_test, task_type, primary_metric, pipeline=None):
    """Compute evaluation metrics for a fitted model.

    Returns a dict of metric values.
    """
    # Transform test data if pipeline provided
    if pipeline is not None:
        X_test_t = pipeline.transform(X_test)
    else:
        X_test_t = X_test

    y_pred = model.predict(X_test_t)
    metrics = {}

    if task_type == "classification":
        # Basic metrics
        metrics["accuracy"] = round(accuracy_score(y_test, y_pred), 4)
        metrics["f1"] = round(f1_score(y_test, y_pred, average="macro"), 4)
        metrics["precision"] = round(precision_score(y_test, y_pred, average="macro", zero_division=0), 4)
        metrics["recall"] = round(recall_score(y_test, y_pred, average="macro", zero_division=0), 4)

        # ROC-AUC (only for binary)
        try:
            if hasattr(model, "predict_proba"):
                proba = model.predict_proba(X_test_t)
                if proba.shape[1] == 2:
                    metrics["roc_auc"] = round(roc_auc_score(y_test, proba[:, 1]), 4)
                else:
                    # Multi-class: one-vs-rest
                    metrics["roc_auc"] = round(roc_auc_score(y_test, proba, multi_class="ovr"), 4)
        except Exception:
            metrics["roc_auc"] = None

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred).tolist()
        metrics["confusion_matrix"] = cm

        # Per-class report
        classes = sorted(set(y_test) | set(y_pred))
        per_class = {}
        for cls in classes:
            y_true_bin = (y_test == cls).astype(int)
            y_pred_bin = (y_pred == cls).astype(int)
            per_class[str(cls)] = {
                "precision": round(precision_score(y_true_bin, y_pred_bin, zero_division=0), 4),
                "recall": round(recall_score(y_true_bin, y_pred_bin, zero_division=0), 4),
                "f1": round(f1_score(y_true_bin, y_pred_bin, zero_division=0), 4),
            }
        metrics["per_class"] = per_class

        # Set primary metric
        if primary_metric in metrics and metrics[primary_metric] is not None:
            metrics[primary_metric] = metrics[primary_metric]

    else:
        # Regression
        metrics["rmse"] = round(float(np.sqrt(mean_squared_error(y_test, y_pred))), 4)
        metrics["mse"] = round(float(mean_squared_error(y_test, y_pred)), 4)
        metrics["mae"] = round(float(mean_absolute_error(y_test, y_pred)), 4)
        metrics["r2"] = round(float(r2_score(y_test, y_pred)), 4)

        # Residuals
        residuals = (y_test - y_pred).tolist()
        # Store as list of floats (limit to 1000 for storage)
        if len(residuals) > 1000:
            # Sample evenly
            idx = np.linspace(0, len(residuals) - 1, 1000, dtype=int)
            residuals = [float(residuals[i]) for i in idx]
        else:
            residuals = [float(r) for r in residuals]
        metrics["residuals"] = residuals
        metrics["y_true_sample"] = y_test.tolist()[:1000] if hasattr(y_test, 'tolist') else list(y_test)[:1000]
        metrics["y_pred_sample"] = y_pred.tolist()[:1000] if hasattr(y_pred, 'tolist') else list(y_pred)[:1000]

    return metrics
