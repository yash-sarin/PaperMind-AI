from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.health import router as health_router
from app.api.v1.upload import router as upload_router
from app.api.v1.search import router as search_router
from app.api.v1.chat import router as chat_router
from app.api.v1.summary import router as summary_router
from app.api.v1.compare import router as compare_router
from app.api.v1.multi_chat import router as multi_chat_router
from app.api.v1.notebook import router as notebook_router

from app.core.config import settings
from app.core.logger import logger

from app.database.database import Base, engine
from app.services.qdrant_service import QdrantService


Base.metadata.create_all(bind=engine)

QdrantService.create_collection()

logger.info("Database Connected")


app = FastAPI(

    title=settings.PROJECT_NAME,

    version=settings.API_VERSION,

)

app.add_middleware(

    CORSMiddleware,

    allow_origins=[

        "http://localhost:3000",

        "http://127.0.0.1:3000",

        "http://127.0.0.1:3001",

    ],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],

)

app.mount(

    "/uploads",

    StaticFiles(directory="uploads"),

    name="uploads",

)


@app.get("/")
def root():

    return {

        "project": settings.PROJECT_NAME,

        "version": settings.API_VERSION,

        "database": "Connected",

    }


app.include_router(

    health_router,

    prefix="/api/v1",

    tags=["Health"],

)

app.include_router(

    upload_router,

    prefix="/api/v1",

    tags=["Upload"],

)

app.include_router(

    search_router,

    prefix="/api/v1",

    tags=["Search"],

)

app.include_router(

    chat_router,

    prefix="/api/v1",

    tags=["Chat"],

)

app.include_router(

    summary_router,

    prefix="/api/v1",

    tags=["Summary"],

)

app.include_router(

    compare_router,

    prefix="/api/v1",

    tags=["Compare"],

)

app.include_router(

    multi_chat_router,

    prefix="/api/v1",

    tags=["Multi Chat"],

)

app.include_router(

    notebook_router,

    prefix="/api/v1",

    tags=["Notebook"],

)
