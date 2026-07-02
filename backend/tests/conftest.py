import os
import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

TEST_DATABASE_URL = "postgresql+asyncpg://postgres:Apple7856!@localhost:5432/distributed_jobs_test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

# Now import the app modules
from backend.app.main import app
from backend.app.database import get_db, Base
from backend.app.models import User, Organization, Project, Queue, RetryPolicy, Job, JobExecution, JobLog, Worker, DeadLetterQueue

# Setup async engine for testing database with NullPool
engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool, echo=False)
TestingSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for each test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture(scope="session", autouse=True)
async def initialize_db():
    """Create all tables in the test database at the beginning and clean up at the end."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest_asyncio.fixture(autouse=True)
async def clean_database():
    """Truncates tables before each test to guarantee complete test isolation."""
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE TABLE users, organizations, projects, queues, retry_policies, jobs, job_executions, job_logs, workers, worker_heartbeats, dead_letter_queue, scheduled_jobs CASCADE")
        )
    yield

@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provides a transactional database session for a single test."""
    async with TestingSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provides an async HTTP client for testing FastAPI routes, overriding the db session dependency."""
    async def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    
    # Use ASGITransport for routing requests directly to the FastAPI app without network overhead
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
        
    app.dependency_overrides.clear()
