"""FastAPI application entry point."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.database import create_db_and_tables
from backend.auth import router as auth_router
from backend.routers.datasets import router as datasets_router
from backend.routers.runs import router as runs_router
from backend.routers.predict import router as predict_router
from backend.routers.models import router as models_router
from backend.routers.llm import router as llm_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title="ML Dashboard API",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow Streamlit (or any frontend) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth_router)
app.include_router(datasets_router)
app.include_router(runs_router)
app.include_router(predict_router)
app.include_router(models_router)
app.include_router(llm_router)


@app.get("/health")
def health():
    return {"status": "ok"}
