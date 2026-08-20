"""FastAPI application with lifespan-managed LLM and Qdrant."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Load .env into process environment so LangChain auto-detects tracing vars
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_openai import ChatOpenAI

from backend.api.routes import router
from backend.config import get_settings
from backend.rag.client import create_qdrant_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # 1. Create LLM instance (reusable across requests)
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.1,
        api_key=settings.openai_api_key,
    )

    # 2. Initialize Qdrant client for RAG agents (optional)
    if settings.qdrant_url and settings.qdrant_api_key:
        qdrant_client = create_qdrant_client(settings.qdrant_url, settings.qdrant_api_key)
    else:
        qdrant_client = None
        logger.warning("QDRANT_URL/QDRANT_API_KEY not set — RAG agents will be unavailable")

    # 3. Create upload directory for drawing/document uploads
    upload_dir = Path(settings.upload_dir)
    if not upload_dir.is_absolute():
        upload_dir = Path(__file__).resolve().parent.parent / upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Upload directory: %s", upload_dir)

    # 4. Store on app.state
    app.state.base_url = settings.zepth_base_url
    app.state.core_base_url = settings.core_api_base_url
    app.state.llm = llm
    app.state.qdrant_client = qdrant_client
    app.state.upload_dir = str(upload_dir)
    app.state.review_tasks = {}  # Track running submittal review background tasks
    app.state.rfi_review_tasks = {}  # Track running RFI review background tasks

    if os.getenv("LANGCHAIN_TRACING_V2", "").lower() == "true":
        logger.info("LangSmith tracing ENABLED – project: %s", os.getenv("LANGCHAIN_PROJECT", "default"))
    else:
        logger.info("LangSmith tracing DISABLED")

    # 5. Tool 5 (the Manager): safety-net tick — events are the real trigger;
    # this sweep only catches lost pings and advances time-based ladder rungs.
    scheduler = None
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from backend.rfi_manager.service import tick as rfi_manager_tick

        scheduler = AsyncIOScheduler()
        scheduler.add_job(
            rfi_manager_tick,
            "interval",
            minutes=settings.rfi_manager_tick_minutes,
            id="rfi_manager_tick",
            coalesce=True,
            max_instances=1,
        )
        scheduler.start()
        logger.info("RFI Manager tick scheduled every %d min", settings.rfi_manager_tick_minutes)
    except Exception as e:
        logger.warning("RFI Manager tick NOT scheduled: %s", e)

    logger.info("Application started – LLM and Qdrant ready")
    yield

    if scheduler:
        scheduler.shutdown(wait=False)
    logger.info("Application shutdown")


app = FastAPI(title="Document Register AI Agent", lifespan=lifespan)

# CORS (allow all for dev)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(router)
