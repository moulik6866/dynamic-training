"""Dataset routes — upload, profile, configure, list."""

import json
import os
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlmodel import Session, select

from backend.database import get_session
from backend.models import Dataset, User
from backend.auth import get_current_user
from backend.schemas import DatasetOut, DatasetConfig
from backend.services.profiling import compute_profile, compute_eda

router = APIRouter(prefix="/datasets", tags=["datasets"])

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _dataset_to_out(ds: Dataset) -> DatasetOut:
    """Convert ORM Dataset to output schema."""
    profile = json.loads(ds.profile) if ds.profile else None

    # excluded_columns is stored as a JSON column — ensure it's a list
    excluded = ds.excluded_columns
    if isinstance(excluded, str):
        # Backward compat: old data stored json.dumps'd string
        excluded = json.loads(excluded) if excluded else []

    return DatasetOut(
        id=ds.id,
        user_id=ds.user_id,
        filename=ds.filename,
        upload_date=ds.upload_date,
        profile=profile,
        target_column=ds.target_column,
        task_type=ds.task_type,
        primary_metric=ds.primary_metric,
        excluded_columns=excluded,
        split_strategy=ds.split_strategy,
        datetime_column=ds.datetime_column,
        notes=ds.notes,
    )


@router.post("/upload", response_model=DatasetOut)
async def upload_dataset(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Upload a CSV/Excel dataset."""
    if not file.filename.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(400, "Only CSV and Excel files are supported")

    # Save to a temp path first (before we have the dataset ID)
    import uuid
    temp_path = os.path.join(UPLOAD_DIR, f"__tmp_{uuid.uuid4().hex}_{file.filename}")
    content = await file.read()
    with open(temp_path, "wb") as f:
        f.write(content)

    # Load into pandas
    try:
        if file.filename.endswith(".csv"):
            df = pd.read_csv(temp_path)
        else:
            df = pd.read_excel(temp_path)
    except Exception as e:
        os.remove(temp_path)
        raise HTTPException(400, f"Could not parse file: {e}")

    if df.empty:
        os.remove(temp_path)
        raise HTTPException(400, "File is empty")

    # Remove unnamed columns
    df = df.loc[:, ~df.columns.str.contains("^Unnamed")]

    # Create DB record first (so we have a dataset ID)
    ds = Dataset(
        user_id=current_user.id,
        filename=file.filename,
    )
    session.add(ds)
    session.commit()
    session.refresh(ds)

    # Rename temp file to unique name using dataset ID (prevents overwrites)
    file_path = os.path.join(UPLOAD_DIR, f"ds_{ds.id}_{file.filename}")
    os.rename(temp_path, file_path)

    # Save cleaned copy
    df.to_csv(file_path, index=False)

    # Compute profile — store file_path inside profile
    profile = compute_profile(df, file_path)
    profile["stored_file_path"] = os.path.abspath(file_path)
    ds.profile = json.dumps(profile, default=str)
    session.add(ds)
    session.commit()
    session.refresh(ds)

    return _dataset_to_out(ds)


@router.get("/{dataset_id}/eda")
def get_dataset_eda(
    dataset_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Compute and return deep EDA metrics for a dataset."""
    ds = session.get(Dataset, dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")

    file_path = _get_file_path(ds)
    if not os.path.exists(file_path):
        raise HTTPException(404, "Dataset file not found on disk")

    df = pd.read_csv(file_path)
    if df.empty:
        raise HTTPException(400, "Dataset is empty")

    target_col = ds.target_column
    eda = compute_eda(df, target_col)
    return eda


@router.get("/", response_model=list[DatasetOut])
def list_datasets(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    datasets = session.exec(
        select(Dataset).where(Dataset.user_id == current_user.id).order_by(Dataset.upload_date.desc())
    ).all()
    return [_dataset_to_out(ds) for ds in datasets]


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(
    dataset_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    ds = session.get(Dataset, dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")
    return _dataset_to_out(ds)


@router.put("/{dataset_id}/config", response_model=DatasetOut)
def configure_dataset(
    dataset_id: int,
    config: DatasetConfig,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Save Phase 0 configuration for a dataset."""
    ds = session.get(Dataset, dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")

    ds.target_column = config.target_column
    ds.task_type = config.task_type
    ds.primary_metric = config.primary_metric
    ds.excluded_columns = config.excluded_columns  # JSON column — assign list directly, no json.dumps
    ds.split_strategy = config.split_strategy
    ds.datetime_column = config.datetime_column
    ds.notes = config.notes

    session.add(ds)
    session.commit()
    session.refresh(ds)
    return _dataset_to_out(ds)


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: int,
    n: int = Query(100, le=1000),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return a preview of dataset rows as JSON."""
    ds = session.get(Dataset, dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")

    file_path = _get_file_path(ds)
    if not os.path.exists(file_path):
        raise HTTPException(404, "Dataset file not found on disk")

    df = pd.read_csv(file_path)
    return {
        "columns": list(df.columns),
        "dtypes": {c: str(dt) for c, dt in df.dtypes.items()},
        "rows": json.loads(df.head(n).to_json(orient="records")),
    }

@router.get("/{dataset_id}/columns")
def get_columns_info(
    dataset_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Return column names with dtypes and basic stats for form generation."""
    ds = session.get(Dataset, dataset_id)
    if not ds or ds.user_id != current_user.id:
        raise HTTPException(404, "Dataset not found")

    file_path = _get_file_path(ds)
    if not os.path.exists(file_path):
        raise HTTPException(404, "Dataset file not found")

    df = pd.read_csv(file_path)
    info = []
    for col in df.columns:
        col_info = {
            "name": col,
            "dtype": str(df[col].dtype),
            "nullable": bool(df[col].isna().any()),
            "n_unique": int(df[col].nunique()),
            "sample_values": df[col].dropna().unique()[:10].tolist(),
        }
        # Add stats for numeric
        if pd.api.types.is_numeric_dtype(df[col]):
            col_info["min"] = float(df[col].min()) if pd.notna(df[col].min()) else None
            col_info["max"] = float(df[col].max()) if pd.notna(df[col].max()) else None
            col_info["mean"] = float(df[col].mean()) if pd.notna(df[col].mean()) else None
            col_info["median"] = float(df[col].median()) if pd.notna(df[col].median()) else None
        info.append(col_info)

    return {
        "columns": info,
        "target_column": ds.target_column,
        "excluded_columns": ds.excluded_columns if ds.excluded_columns else [],
    }


def _get_file_path(ds: Dataset) -> str:
    """Resolve the CSV file path for a dataset.

    Priority:
      1. stored_file_path from profile (if file exists)
      2. Search uploads dir by dataset ID pattern (ds_{id}_filename)
      3. Construct fallback path
    """
    # 1. Try stored file path from profile first
    if ds.profile:
        try:
            profile = json.loads(ds.profile) if isinstance(ds.profile, str) else ds.profile
            stored_path = profile.get("stored_file_path")
            if stored_path and os.path.exists(stored_path):
                return stored_path
        except Exception:
            pass

    # 2. Try dataset-ID-based pattern (unique per upload)
    expected = f"ds_{ds.id}_"
    for fname in os.listdir(UPLOAD_DIR):
        if fname.startswith(expected):
            return os.path.join(UPLOAD_DIR, fname)

    # 3. Fallback: user_id-based pattern (legacy)
    for fname in os.listdir(UPLOAD_DIR):
        if fname.endswith(ds.filename) and str(ds.user_id) in fname:
            return os.path.join(UPLOAD_DIR, fname)

    raise HTTPException(404, f"Dataset file not found for dataset {ds.id}")
