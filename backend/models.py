"""SQLModel ORM tables for the ML Dashboard."""

import json
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel, JSON, Column


# --------------- Users ---------------

class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True, nullable=False)
    hashed_password: str = Field(nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


# --------------- Datasets ---------------

class Dataset(SQLModel, table=True):
    __tablename__ = "datasets"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", nullable=False, index=True)
    filename: str = Field(nullable=False)
    upload_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    profile: Optional[str] = Field(default=None, sa_column=Column("profile", JSON))

    # Phase 0 configuration stored here
    target_column: Optional[str] = Field(default=None)
    task_type: Optional[str] = Field(default=None)           # "classification" | "regression"
    primary_metric: Optional[str] = Field(default=None)
    excluded_columns: Optional[str] = Field(default=None, sa_column=Column("excluded_columns", JSON))    
    split_strategy: Optional[str] = Field(default=None)      # "random" | "stratified" | "time_based"
    datetime_column: Optional[str] = Field(default=None)     # for time-based split
    notes: Optional[str] = Field(default=None)


# --------------- Runs ---------------

class Run(SQLModel, table=True):
    __tablename__ = "runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="datasets.id", nullable=False, index=True)
    user_id: int = Field(foreign_key="users.id", nullable=False, index=True)
    task_type: str = Field(nullable=False)
    target_column: str = Field(nullable=False)
    metric: str = Field(nullable=False)
    status: str = Field(default="queued")          # queued | running | done | failed
    error_message: Optional[str] = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    completed_at: Optional[datetime] = Field(default=None)
    # JSON with results
    metrics: Optional[str] = Field(default=None, sa_column=Column("metrics", JSON))
    split_strategy: Optional[str] = Field(default=None)
    notes: Optional[str] = Field(default=None)


# --------------- Models ---------------

class Model(SQLModel, table=True):
    __tablename__ = "models"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id", nullable=False, index=True)
    model_type: str = Field(nullable=False)        # e.g. "baseline", "logistic_regression", "rf_tuned"
    model_label: Optional[str] = Field(default=None)
    hyperparameters: Optional[str] = Field(default=None, sa_column=Column("hyperparameters", JSON))
    metrics: Optional[str] = Field(default=None, sa_column=Column("metrics", JSON))
    feature_importance: Optional[str] = Field(default=None, sa_column=Column("feature_importance", JSON))
    artifact_path: Optional[str] = Field(default=None)
    is_baseline: bool = Field(default=False)
    is_best: bool = Field(default=False)
    is_user_saved: bool = Field(default=False)
    saved_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
