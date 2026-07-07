"""Build sklearn preprocessing pipelines with ColumnTransformer."""

import pandas as pd
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder, OrdinalEncoder


def build_preprocessing_pipeline(X: pd.DataFrame, y: pd.Series = None, task_type: str = "classification"):
    """Build a ColumnTransformer-based preprocessing pipeline.

    - Numeric: median impute -> StandardScaler
    - Low-cardinality categorical (<=15 uniques): mode impute -> OneHotEncoder
    - High-cardinality categorical: mode impute -> OrdinalEncoder (target encoding fallback)
    - Datetime: decompose to year/month/day/weekday/is_weekend, treat as numeric
    """
    numeric_cols = X.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = X.select_dtypes(include=["object", "category"]).columns.tolist()

    # Also detect string-looking numeric columns
    for col in X.columns:
        if col not in numeric_cols and col not in cat_cols:
            try:
                pd.to_numeric(X[col], errors="raise")
                numeric_cols.append(col)
            except (ValueError, TypeError):
                pass

    # Detect datetime columns
    datetime_cols = []
    for col in X.columns:
        if col in numeric_cols or col in cat_cols:
            continue
        try:
            pd.to_datetime(X[col], errors="raise")
            datetime_cols.append(col)
        except (ValueError, TypeError):
            pass

    # Remove detected cols from other lists
    cat_cols = [c for c in cat_cols if c not in datetime_cols]

    # Separate low vs high cardinality categorical
    low_card_cat = []
    high_card_cat = []
    for col in cat_cols:
        if X[col].nunique() <= 15:
            low_card_cat.append(col)
        else:
            high_card_cat.append(col)

    transformers = []

    # Numeric pipeline
    if numeric_cols:
        numeric_pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ])
        transformers.append(("numeric", numeric_pipeline, numeric_cols))

    # Low-cardinality categorical pipeline
    if low_card_cat:
        low_cat_pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ])
        transformers.append(("low_card_cat", low_cat_pipeline, low_card_cat))

    # High-cardinality categorical pipeline
    if high_card_cat:
        high_cat_pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)),
        ])
        transformers.append(("high_card_cat", high_cat_pipeline, high_card_cat))

    # Datetime pipeline
    if datetime_cols:
        datetime_pipeline = Pipeline([
            ("dt_features", _DatetimeDecomposer()),
            ("scaler", StandardScaler()),
        ])
        transformers.append(("datetime", datetime_pipeline, datetime_cols))

    if not transformers:
        # Fallback: passthrough
        return Pipeline([("identity", "passthrough")])

    ct = ColumnTransformer(transformers, remainder="drop", sparse_threshold=0)
    return ct


class _DatetimeDecomposer:
    """Transform datetime columns into numeric features."""

    def __init__(self):
        self.columns_ = None

    def fit(self, X, y=None):
        self.columns_ = list(X.columns)
        return self

    def transform(self, X):
        X = X.copy()
        results = []
        for col in self.columns_:
            try:
                dt = pd.to_datetime(X[col], errors="coerce")
            except Exception:
                dt = pd.Series([pd.NaT] * len(X))
            features = pd.DataFrame({
                f"{col}_year": dt.dt.year,
                f"{col}_month": dt.dt.month,
                f"{col}_day": dt.dt.day,
                f"{col}_weekday": dt.dt.weekday,
                f"{col}_is_weekend": dt.dt.weekday.isin([5, 6]).astype(int),
            })
            results.append(features)
        combined = pd.concat(results, axis=1)
        return combined.fillna(0).values

    def get_feature_names_out(self, input_features=None):
        names = []
        for col in self.columns_:
            for suffix in ["_year", "_month", "_day", "_weekday", "_is_weekend"]:
                names.append(f"{col}{suffix}")
        return names


if __name__ == "__main__":
    # Quick test
    import pandas as pd
    X = pd.DataFrame({
        "age": [25, 30, None, 40],
        "city": ["NYC", "LA", "NYC", "Chicago"],
        "signup_date": ["2021-01-01", "2020-05-15", "2019-12-31", "2022-06-15"],
    })
    ppl = build_preprocessing_pipeline(X)
    result = ppl.fit_transform(X)
    print("Shape:", result.shape)
    print(result)
