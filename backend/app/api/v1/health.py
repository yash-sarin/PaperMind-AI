from fastapi import APIRouter

from app.core.logger import logger

router = APIRouter()


@router.get("/health")
async def health():
    logger.info("Health endpoint accessed")

    return {
        "status": "healthy",
        "service": "PaperMind AI"
    }