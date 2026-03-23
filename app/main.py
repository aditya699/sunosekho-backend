from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager
from app.core.database import get_db, close_client
from app.core.config import settings
from app.auth import auth_router
from app.summary import summary_router
from app.summary.utils import ensure_indexes
from app.news import news_router
from app.news.utils import ensure_news_indexes
from app.story import story_router
from app.podcast import podcast_router
from app.debate import debate_router
from app.tasks import tasks_router
from app.tasks.utils import ensure_task_indexes
from app.feed import feed_router
from app.feed.utils import ensure_feed_indexes
from app.payments import payments_router
from app.payments.utils import ensure_payment_indexes
from app.errors import errors_router
from app.errors.utils import ensure_error_indexes
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    logger.info("Starting up...")
    try:
        await get_db()
        logger.info("MongoDB connected")
        await ensure_indexes()
        await ensure_news_indexes()
        await ensure_task_indexes()
        await ensure_feed_indexes()
        await ensure_payment_indexes()
        await ensure_error_indexes()
        logger.info("Database indexes ensured")
    except Exception as e:
        logger.error(f"Startup failed: {e}")
        raise

    yield

    logger.info("Shutting down...")
    await close_client()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered audio learning platform",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT == "development" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT == "development" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth_router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(summary_router, prefix="/api/v1/summary", tags=["Summary"])
app.include_router(story_router, prefix="/api/v1/story", tags=["Story"])
app.include_router(news_router, prefix="/api/v1/news", tags=["Daily News Feed"])
app.include_router(podcast_router, prefix="/api/v1/podcast", tags=["Podcast"])
app.include_router(debate_router, prefix="/api/v1/debate", tags=["Debate"])
app.include_router(tasks_router, prefix="/api/v1/tasks", tags=["Tasks"])
app.include_router(feed_router, prefix="/api/v1/feed", tags=["Community Feed"])
app.include_router(payments_router, prefix="/api/v1/payments", tags=["Payments"])
app.include_router(errors_router, prefix="/api/v1/errors", tags=["Error Logs"])


@app.get("/", response_class=HTMLResponse)
async def root():
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>{settings.APP_NAME}</title>
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            }}
            .container {{ text-align: center; color: white; }}
            h1 {{ font-size: 2.5rem; margin-bottom: 0.5rem; }}
            .version {{ opacity: 0.8; margin-bottom: 2rem; }}
            .btn {{
                display: inline-block;
                padding: 12px 32px;
                background: white;
                color: #667eea;
                text-decoration: none;
                border-radius: 8px;
                font-weight: 600;
                transition: transform 0.2s, box-shadow 0.2s;
            }}
            .btn:hover {{ transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.2); }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>{settings.APP_NAME}</h1>
            <p class="version">v{settings.APP_VERSION}</p>
            <a href="/docs" class="btn">API Docs</a>
        </div>
    </body>
    </html>
    """


@app.get("/health")
async def health_check():
    return {"status": "healthy"}