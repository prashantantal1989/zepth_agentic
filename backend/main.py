"""FastAPI application with lifespan-managed auth and LangGraph agent."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from langchain_openai import ChatOpenAI

from backend.agent.graph import build_qa_graph
from backend.api.routes import router
from backend.auth.manager import AuthManager
from backend.auth.schemas import AuthConfig
from backend.config import get_settings
from backend.rag.client import create_qdrant_client
from backend.services.daily_report import generate_daily_report

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _scheduled_daily_report(auth_manager, base_url, project_id, llm):
    """Wrapper called by APScheduler at 9 AM daily."""
    try:
        generate_daily_report(auth_manager, base_url, project_id, llm)
        logger.info("Scheduled daily report completed for project %s", project_id)
    except Exception:
        logger.exception("Scheduled daily report failed for project %s", project_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # 1. Build auth config from settings
    auth_config = AuthConfig(
        email=settings.zepth_email,
        password=settings.zepth_password,
        subdomain=settings.zepth_subdomain,
        base_url=settings.zepth_base_url,
        refresh_buffer=settings.refresh_buffer,
    )

    # 2. Login
    auth_manager = AuthManager(auth_config)
    auth_manager.login()

    # 3. Create LLM instance (reusable across requests)
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.1,
        api_key=settings.openai_api_key,
    )

    # 4. Build QA graph (uses startup auth for the original /api/chat endpoint)
    qa_graph = build_qa_graph(
        auth_manager=auth_manager,
        base_url=settings.zepth_base_url,
        openai_api_key=settings.openai_api_key,
    )

    # 5. Initialize Qdrant client for RAG agents (optional)
    if settings.qdrant_url and settings.qdrant_api_key:
        qdrant_client = create_qdrant_client(settings.qdrant_url, settings.qdrant_api_key)
    else:
        qdrant_client = None
        logger.warning("QDRANT_URL/QDRANT_API_KEY not set — RAG agents will be unavailable")

    # 6. Store on app.state
    app.state.auth_manager = auth_manager
    app.state.qa_graph = qa_graph
    app.state.base_url = settings.zepth_base_url
    app.state.llm = llm
    app.state.qdrant_client = qdrant_client

    # 7. Schedule daily report at 9:00 AM
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        _scheduled_daily_report,
        "cron",
        hour=9,
        minute=0,
        args=[auth_manager, settings.zepth_base_url, settings.default_project_id, llm],
        id="daily_report",
        replace_existing=True,
    )
    scheduler.start()
    app.state.scheduler = scheduler

    logger.info("Application started – auth OK, graph compiled, scheduler running")
    yield

    # Cleanup
    app.state.scheduler.shutdown(wait=False)
    auth_manager.close()
    logger.info("Application shutdown – scheduler stopped, auth closed")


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

# Serve frontend static files at /
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
