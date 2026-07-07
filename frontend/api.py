"""HTTP client for the FastAPI backend — all API calls go through here."""

import os
import json
from typing import Optional, Any

import requests

# Load .env from config directory if available
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", ".env")
if os.path.exists(_env_path):
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path)

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8003")


class ApiClient:
    """Lightweight wrapper around requests for the ML Dashboard API."""

    def __init__(self, base_url: str = API_BASE):
        self.base_url = base_url.rstrip("/")
        self._token: Optional[str] = None

    # ── Auth ─────────────────────────────────────────────────────────────────

    @property
    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def signup(self, email: str, password: str) -> dict:
        r = requests.post(
            f"{self.base_url}/auth/signup",
            json={"email": email, "password": password},
        )
        return self._handle(r)

    def login(self, email: str, password: str) -> str:
        r = requests.post(
            f"{self.base_url}/auth/login",
            json={"email": email, "password": password},
        )
        data = self._handle(r)
        self._token = data["access_token"]
        return data["access_token"]

    def get_me(self) -> dict:
        return self._get("/auth/me")

    def set_token(self, token: str):
        self._token = token

    def clear_token(self):
        self._token = None

    # ── Datasets ─────────────────────────────────────────────────────────────

    def upload_dataset(self, file_path: str, original_filename: str = None) -> dict:
        """Upload a file. Returns dataset info.

        Args:
            file_path: Path to the file on disk (may be a temp file).
            original_filename: The original uploaded filename (used as the display name
                               in the DB). If None, uses the basename of file_path.
        """
        display_name = original_filename or os.path.basename(file_path)
        with open(file_path, "rb") as f:
            files = {"file": (display_name, f, "application/octet-stream")}
            r = requests.post(
                f"{self.base_url}/datasets/upload",
                files=files,
                headers={"Authorization": f"Bearer {self._token}"},
            )
        return self._handle(r)

    def list_datasets(self) -> list[dict]:
        return self._get("/datasets/")

    def get_dataset(self, dataset_id: int) -> dict:
        return self._get(f"/datasets/{dataset_id}")

    def configure_dataset(self, dataset_id: int, config: dict) -> dict:
        return self._put(f"/datasets/{dataset_id}/config", config)

    def preview_dataset(self, dataset_id: int, n: int = 100) -> dict:
        return self._get(f"/datasets/{dataset_id}/preview?n={n}")

    def get_columns_info(self, dataset_id: int) -> dict:
        return self._get(f"/datasets/{dataset_id}/columns")

    def get_dataset_eda(self, dataset_id: int) -> dict:
        """Get deep EDA metrics for a dataset."""
        return self._get(f"/datasets/{dataset_id}/eda")

    # ── Runs ─────────────────────────────────────────────────────────────────

    def create_run(self, dataset_id: int, notes: str = None) -> dict:
        return self._post("/runs/", {"dataset_id": dataset_id, "notes": notes})

    def list_runs(self) -> list[dict]:
        return self._get("/runs/")

    def get_run(self, run_id: int) -> dict:
        return self._get(f"/runs/{run_id}")

    def get_run_status(self, run_id: int) -> dict:
        return self._get(f"/runs/{run_id}/status")

    def get_run_models(self, run_id: int) -> list[dict]:
        return self._get(f"/runs/{run_id}/models")

    def get_feature_importance(self, run_id: int) -> dict:
        return self._get(f"/runs/{run_id}/feature-importance")

    def get_confusion_matrix(self, run_id: int) -> dict:
        return self._get(f"/runs/{run_id}/confusion-matrix")

    def get_residuals(self, run_id: int) -> dict:
        return self._get(f"/runs/{run_id}/residuals")

    # ── LLM ───────────────────────────────────────────────────────────────────

    def explain_graph(self, chart_type: str, chart_title: str, data_summary: dict) -> dict:
        """Get a plain‑language explanation for a data chart."""
        return self._post("/llm/explain-graph", {
            "chart_type": chart_type,
            "chart_title": chart_title,
            "data_summary": data_summary,
        })

    def ask_llm(self, question: str, dataset_id: int = None, run_id: int = None, history: list = None) -> dict:
        """Ask a free‑form question about the dataset/model."""
        return self._post("/llm/ask", {
            "question": question,
            "dataset_id": dataset_id,
            "run_id": run_id,
            "history": history or [],
        })

    # ── RAG — Column Descriptions ────────────────────────────────────────────

    def set_column_description(self, dataset_id: int, column_name: str, description: str) -> dict:
        """Set a business description for a dataset column."""
        return self._put("/llm/column-description", {
            "dataset_id": dataset_id,
            "column_name": column_name,
            "description": description,
        })

    def get_column_descriptions(self, dataset_id: int) -> list[dict]:
        """Get all column descriptions for a dataset."""
        return self._get(f"/llm/column-descriptions/{dataset_id}").get("descriptions", [])

    # ── RAG — Run Notes ──────────────────────────────────────────────────────

    def add_run_note(self, run_id: int, content: str) -> dict:
        """Add a note to a training run (embedded for RAG retrieval)."""
        return self._post("/llm/run-notes", {
            "run_id": run_id,
            "content": content,
        })

    def get_run_notes(self, run_id: int) -> list[dict]:
        """Get all notes for a run."""
        return self._get(f"/llm/run-notes/{run_id}").get("notes", [])

    def delete_run_note(self, note_id: int) -> dict:
        """Delete a run note by ID."""
        return self._delete(f"/llm/run-notes/{note_id}")

    # ── Predict ──────────────────────────────────────────────────────────────

    def predict(self, run_id: int, features: dict) -> dict:
        return self._post(f"/runs/{run_id}/predict", {"features": features})

    # ── Models (saved) ────────────────────────────────────────────────────────

    def save_model(self, model_id: int) -> dict:
        """Toggle save/unsave a model."""
        return self._post(f"/models/{model_id}/save")

    def get_saved_models(self) -> list[dict]:
        """List all saved models for the current user."""
        return self._get("/models/saved")

    def get_model_schema(self, model_id: int) -> dict:
        """Get column schema for a saved model (for form generation)."""
        return self._get(f"/models/{model_id}/schema")

    def predict_with_model(self, model_id: int, features: dict) -> dict:
        """Predict using a specific model by ID (bypasses run lookup)."""
        return self._post(f"/models/{model_id}/predict", {"features": features})

    # ── Internal ─────────────────────────────────────────────────────────────

    def _get(self, path: str) -> Any:
        r = requests.get(f"{self.base_url}{path}", headers=self._headers)
        return self._handle(r)

    def _post(self, path: str, data: dict = None) -> Any:
        r = requests.post(f"{self.base_url}{path}", json=data or {}, headers=self._headers)
        return self._handle(r)

    def _put(self, path: str, data: dict = None) -> Any:
        r = requests.put(f"{self.base_url}{path}", json=data or {}, headers=self._headers)
        return self._handle(r)

    def _delete(self, path: str) -> Any:
        r = requests.delete(f"{self.base_url}{path}", headers=self._headers)
        return self._handle(r)

    @staticmethod
    def _handle(r: requests.Response) -> Any:
        try:
            r.raise_for_status()
            return r.json()
        except requests.HTTPError:
            detail = "Unknown error"
            try:
                detail = r.json().get("detail", r.text)
            except Exception:
                detail = r.text
            raise RuntimeError(f"API error {r.status_code}: {detail}")
