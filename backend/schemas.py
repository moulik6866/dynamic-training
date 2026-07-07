"""Pydantic schemas for API request/response validation."""

from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, EmailStr


# --------------- Auth ---------------

class SignupRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


# --------------- Datasets ---------------

class DatasetOut(BaseModel):
    id: int
    user_id: int
    filename: str
    upload_date: datetime
    profile: Optional[Any] = None
    target_column: Optional[str] = None
    task_type: Optional[str] = None
    primary_metric: Optional[str] = None
    excluded_columns: Optional[Any] = None
    split_strategy: Optional[str] = None
    datetime_column: Optional[str] = None
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class DatasetConfig(BaseModel):
    """Phase 0 configuration payload."""
    target_column: str
    task_type: str
    primary_metric: str
    excluded_columns: list[str] = []
    split_strategy: str
    datetime_column: Optional[str] = None
    notes: Optional[str] = None


# --------------- Runs ---------------

class RunOut(BaseModel):
    id: int
    dataset_id: int
    user_id: int
    task_type: str
    target_column: str
    metric: str
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    metrics: Optional[Any] = None
    split_strategy: Optional[str] = None
    notes: Optional[str] = None
    
    model_config = {"from_attributes": True}


class RunCreate(BaseModel):
    """Trigger a training run."""
    dataset_id: int
    notes: Optional[str] = None


# --------------- Models ---------------

class ModelOut(BaseModel):
    id: int
    run_id: int
    model_type: str
    model_label: Optional[str] = None
    hyperparameters: Optional[Any] = None
    metrics: Optional[Any] = None
    feature_importance: Optional[Any] = None
    is_baseline: bool = False
    is_best: bool = False
    is_user_saved: bool = False
    saved_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SavedModelOut(BaseModel):
    """Saved model with dataset info for the frontend list."""
    id: int
    run_id: int
    model_type: str
    model_label: Optional[str] = None
    metrics: Optional[Any] = None
    is_best: bool = False
    saved_at: Optional[datetime] = None
    created_at: datetime
    dataset_id: int
    dataset_filename: str
    target_column: str
    task_type: str

    model_config = {"from_attributes": True}


# --------------- Predict ---------------

class PredictRequest(BaseModel):
    """Input features for a single prediction."""
    features: dict[str, Any]


class PredictResponse(BaseModel):
    prediction: Any
    probability: Optional[Any] = None   # for classification
    model_type: str
    model_id: int
    run_id: int
