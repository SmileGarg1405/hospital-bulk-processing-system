from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import bulk, websocket


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="Hospital Bulk Processing System",
    description=(
        "A bulk processing API that accepts CSV uploads of hospital records, "
        "validates them, creates hospitals via the Hospital Directory API, "
        "and activates batches."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(bulk.router)
app.include_router(websocket.router)


@app.get("/", tags=["Health"])
async def root():
    return {
        "service": "Hospital Bulk Processing System",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "healthy"}
