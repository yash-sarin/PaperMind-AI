from fastapi import APIRouter

from app.schemas.search import SearchRequest
from app.services.search_service import SearchService

router = APIRouter()


@router.post("/search")
async def search_documents(request: SearchRequest):

    results = SearchService.search(
        query=request.query,
        limit=request.limit,
    )

    return {
        "query": request.query,
        "results": results,
    }