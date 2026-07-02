import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.database import engine, Base
from backend.app.api.endpoints import router
from backend.app.scheduler.scheduler_manager import BackgroundSchedulerService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app.main")

app = FastAPI(
    title="Distributed Job Scheduler API",
    description="Backend API for managing distributed queues, scheduling recurring/delayed/batch jobs, and monitoring async workers.",
    version="1.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for easy development, can restrict to localhost:5173
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Instantiate background scheduler for orphan recovery
scheduler = BackgroundSchedulerService()

@app.on_event("startup")
async def startup():
    logger.info("Initializing database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables initialized successfully.")
    
    logger.info("Starting background orphan recovery scheduler...")
    await scheduler.start()

@app.on_event("shutdown")
async def shutdown():
    logger.info("Stopping background orphan recovery scheduler...")
    await scheduler.stop()

# Include routers
app.include_router(router)

@app.get("/")
def read_root():
    return {"message": "Welcome to the Distributed Job Scheduler API. Swagger docs are available at /docs"}
