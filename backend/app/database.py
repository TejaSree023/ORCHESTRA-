import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from pydantic_settings import BaseSettings
from typing import AsyncGenerator

# Locate .env path relative to this file
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(base_dir, ".env")

class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:Apple7856!@localhost:5432/distributed_jobs"
    jwt_secret: str = "b63c78479e0a0a55e2d1921319b2658de3dbb7c02b28c8942dfb5efb88931102"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    class Config:
        env_file = env_path
        env_file_encoding = "utf-8"
        extra = "ignore"

settings = Settings()

# Setup async engine
# For SQLite, we want connect_args={"check_same_thread": False}
connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_async_engine(
    settings.database_url,
    connect_args=connect_args,
    echo=False
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

Base = declarative_base()

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
