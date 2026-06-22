"""
Pravartak Backend — Main FastAPI Application
Government Trust Navigator backend serving the Pravartak frontend.
"""

import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.middleware.error_handler import ErrorHandlerMiddleware
from app.routes import query, feedback, services

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pravartak")

# Create FastAPI app
app = FastAPI(
    title="Pravartak API",
    description="Backend API for the Pravartak Government Trust Navigator",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# CORS — allow frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# Error handler middleware
app.add_middleware(ErrorHandlerMiddleware)

# Include routes
app.include_router(services.router)
app.include_router(query.router)
app.include_router(feedback.router)


@app.on_event("startup")
def on_startup():
    """Initialize database tables on startup."""
    logger.info("Initializing database...")
    init_db()
    logger.info("Database initialized successfully.")
    logger.info(f"Pravartak backend running on port {settings.PORT}")
    logger.info(f"CORS allowed origin: {settings.FRONTEND_URL}")
    logger.info(f"API docs at: http://localhost:{settings.PORT}/api/docs")


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "service": "pravartak-backend", "version": "1.0.0"}


@app.get("/")
def root():
    return {
        "service": "Pravartak Backend API",
        "version": "1.0.0",
        "docs": f"http://localhost:{settings.PORT}/api/docs",
    }
