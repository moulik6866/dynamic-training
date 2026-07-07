"""Data profiling — compute and return dataset profile metadata + deep EDA stats."""

import json
import pandas as pd
import numpy as np


def compute_profile(df: pd.DataFrame, file_path: str) -> dict:
    """Compute a full profile of the dataset.

    Returns a dict with row/column counts, dtypes, missingness,
    cardinality, target distribution hints, correlation flags,
    skewness, kurtosis, percentiles, and outlier counts.
    """
    profile = {
        "num_rows": int(len(df)),
        "num_columns": int(len(df.columns)),
        "columns": {},
        "file_path": file_path,
    }

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = df.select_dtypes(include=["object", "category"]).columns.tolist()

    # Detect datetime columns
    datetime_cols = []
    for col in df.columns:
        if col in numeric_cols or col in categorical_cols:
            continue
        try:
            pd.to_datetime(df[col], errors="raise")
            datetime_cols.append(col)
        except (ValueError, TypeError):
            pass

    # Per-column stats
    for col in df.columns:
        col_data = df[col]
        null_count = int(col_data.isna().sum())
        null_pct = round(null_count / len(df) * 100, 2)
        unique_count = int(col_data.nunique())

        info = {
            "dtype": str(df[col].dtype),
            "null_count": null_count,
            "null_pct": null_pct,
            "n_unique": unique_count,
            "is_numeric": col in numeric_cols,
            "is_categorical": col in categorical_cols,
            "is_datetime": col in datetime_cols,
            "unique_ratio": round(unique_count / len(df), 4) if len(df) > 0 else 0,
        }

        # Numeric stats — deep
        if col in numeric_cols:
            clean = col_data.dropna()
            q1 = float(clean.quantile(0.25))
            q3 = float(clean.quantile(0.75))
            iqr = q3 - q1
            lower_fence = q1 - 1.5 * iqr
            upper_fence = q3 + 1.5 * iqr
            outliers = clean[(clean < lower_fence) | (clean > upper_fence)]

            info.update({
                "min": float(clean.min()) if len(clean) > 0 else None,
                "max": float(clean.max()) if len(clean) > 0 else None,
                "mean": float(clean.mean()) if len(clean) > 0 else None,
                "median": float(clean.median()) if len(clean) > 0 else None,
                "std": float(clean.std()) if len(clean) > 0 else None,
                "var": float(clean.var()) if len(clean) > 0 else None,
                "skewness": float(clean.skew()) if len(clean) > 1 else None,
                "kurtosis": float(clean.kurtosis()) if len(clean) > 1 else None,
                "q1": q1,
                "q3": q3,
                "iqr": iqr,
                "lower_fence": lower_fence,
                "upper_fence": upper_fence,
                "outlier_count": int(len(outliers)),
                "outlier_pct": round(len(outliers) / len(clean) * 100, 2) if len(clean) > 0 else 0,
                "percentiles": {
                    "p1": float(clean.quantile(0.01)),
                    "p5": float(clean.quantile(0.05)),
                    "p10": float(clean.quantile(0.10)),
                    "p25": float(clean.quantile(0.25)),
                    "p50": float(clean.quantile(0.50)),
                    "p75": float(clean.quantile(0.75)),
                    "p90": float(clean.quantile(0.90)),
                    "p95": float(clean.quantile(0.95)),
                    "p99": float(clean.quantile(0.99)),
                },
                # Pre-compute histogram bins for frontend distribution plots
                "histogram": _compute_histogram(clean),
                "is_highly_skewed": abs(float(clean.skew())) > 1 if len(clean) > 1 else False,
            })

        # Categorical stats (top values with percentages)
        if col in categorical_cols:
            vc = col_data.value_counts()
            total = len(col_data)
            top_values = {}
            for k, v in vc.head(20).items():
                label = str(k) if pd.notna(k) else "NaN"
                top_values[label] = {
                    "count": int(v),
                    "pct": round(v / total * 100, 2) if total > 0 else 0,
                }
            info["top_values"] = top_values
            info["cardinality_ratio"] = round(unique_count / len(df), 4) if len(df) > 0 else 0

        profile["columns"][col] = info

    # Top-level arrays
    profile["numeric_columns"] = numeric_cols
    profile["categorical_columns"] = categorical_cols
    profile["datetime_columns"] = datetime_cols

    # Duplicate analysis
    profile["duplicate_rows"] = {
        "count": int(df.duplicated().sum()),
        "pct": round(df.duplicated().sum() / len(df) * 100, 2) if len(df) > 0 else 0,
    }

    # Memory usage
    profile["memory_usage_mb"] = round(df.memory_usage(deep=True).sum() / 1024 / 1024, 2)

    return profile


def compute_eda(df: pd.DataFrame, target_col: str = None) -> dict:
    """Compute deep EDA metrics beyond the basic profile.

    Returns rich analysis data for the frontend:
    - Histogram bins for all numeric columns (already in profile, recomputed here fully)
    - Pairwise correlation for numeric columns
    - Correlation with target
    - Highly-correlated feature pairs
    - Scatter-matrix candidate pairs
    """
    result = {}

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = df.select_dtypes(include=["object", "category"]).columns.tolist()

    # ── Numeric distributions (full histogram data) ──
    distributions = {}
    for col in numeric_cols:
        clean = df[col].dropna()
        if len(clean) > 0:
            counts, edges = np.histogram(clean, bins="auto")
            distributions[col] = {
                "counts": counts.tolist(),
                "edges": edges.tolist(),
            }
    result["distributions"] = distributions

    # ── Correlation matrix ──
    numeric_df = df[numeric_cols].select_dtypes(include=[np.number]).dropna(axis=1, how="all")
    if numeric_df.shape[1] >= 2 and numeric_df.shape[0] > 1:
        corr_matrix = numeric_df.corr()
        # Convert to serializable format
        corr_data = {
            "columns": list(corr_matrix.columns),
            "values": corr_matrix.values.tolist(),
        }
        result["correlation_matrix"] = corr_data

        # Highly correlated pairs (|r| > 0.7)
        high_corr = []
        cols = corr_matrix.columns
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                r = corr_matrix.iloc[i, j]
                if abs(r) >= 0.7:
                    high_corr.append({
                        "col1": cols[i],
                        "col2": cols[j],
                        "correlation": round(r, 4),
                        "strength": "very high" if abs(r) >= 0.9 else "high",
                        "direction": "positive" if r > 0 else "negative",
                    })
        result["highly_correlated_pairs"] = high_corr

        # Correlation with target
        if target_col and target_col in numeric_df.columns:
            target_corr = []
            for col in numeric_df.columns:
                if col != target_col:
                    r = corr_matrix.loc[col, target_col]
                    target_corr.append({
                        "feature": col,
                        "correlation": round(r, 4),
                        "abs_correlation": abs(round(r, 4)),
                        "direction": "positive" if r >= 0 else "negative",
                        "strength": "strong" if abs(r) >= 0.5 else ("moderate" if abs(r) >= 0.3 else "weak"),
                    })
            target_corr.sort(key=lambda x: x["abs_correlation"], reverse=True)
            result["correlation_with_target"] = target_corr

    # ── For categorical target: class-wise numeric stats ──
    if target_col and target_col in df.columns and target_col in cat_cols:
        class_stats = {}
        for col in numeric_cols:
            if col != target_col:
                stats_by_class = df.groupby(target_col)[col].describe().round(2)
                class_stats[col] = json.loads(stats_by_class.to_json())
        result["class_wise_stats"] = class_stats

    # ── Pairwise scatter candidates (top 5 numeric by correlation with target, or first 5) ──
    scatter_candidates = numeric_cols[:]
    if target_col and target_col in numeric_df.columns:
        # Use top features correlated with target
        tc = result.get("correlation_with_target", [])
        top_features = [x["feature"] for x in tc[:5]]
        if top_features:
            scatter_candidates = top_features
    result["scatter_candidates"] = scatter_candidates[:5]

    # ── Zero-variance / near-zero-variance columns ──
    near_zero_var = []
    for col in numeric_cols:
        clean = df[col].dropna()
        if len(clean) > 1 and clean.var() < 1e-8:
            near_zero_var.append(col)
    result["near_zero_variance_columns"] = near_zero_var

    return result


def _compute_histogram(series: pd.Series, bins: int = 50):
    """Compute histogram bins for a numeric series."""
    try:
        counts, edges = np.histogram(series, bins=bins)
        return {
            "counts": counts.tolist(),
            "edges": edges.tolist(),
        }
    except Exception:
        return None
