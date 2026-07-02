import asyncio
import httpx
import logging
from typing import Dict, Any, Callable, Awaitable
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from backend.app.models import JobLog

logger = logging.getLogger("worker.tasks")

# DB Logging Helper
async def write_job_log(
    session_maker: async_sessionmaker,
    execution_id: int,
    log_level: str,
    message: str
):
    """Writes a log line to the job_logs table in a dedicated session."""
    async with session_maker() as session:
        log_entry = JobLog(
            job_execution_id=execution_id,
            log_level=log_level,
            message=message
        )
        session.add(log_entry)
        await session.commit()
    logger.info(f"[Execution {execution_id}] {log_level}: {message}")

# --- Built-in Tasks Registry ---
# Function signature: task_func(payload, execution_id, session_maker)
TASK_REGISTRY: Dict[str, Callable[[Dict[str, Any], int, async_sessionmaker], Awaitable[None]]] = {}

def register_task(name: str):
    def decorator(func: Callable[[Dict[str, Any], int, async_sessionmaker], Awaitable[None]]):
        TASK_REGISTRY[name] = func
        return func
    return decorator

@register_task("send_email")
async def send_email_task(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    recipient = payload.get("email", "recipient@example.com")
    subject = payload.get("subject", "Hello World")
    await write_job_log(session_maker, execution_id, "INFO", f"Preparing email to {recipient}")
    await asyncio.sleep(2.0)  # Simulate email sending work
    await write_job_log(session_maker, execution_id, "INFO", f"Email successfully sent to {recipient} with subject '{subject}'")

@register_task("sync_data")
async def sync_data_task(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    source = payload.get("source", "CRM")
    records = payload.get("records_count", 150)
    await write_job_log(session_maker, execution_id, "INFO", f"Starting data sync from source: {source}")
    await asyncio.sleep(1.5)
    await write_job_log(session_maker, execution_id, "INFO", f"Processed {records} records successfully")

@register_task("generate_report")
async def generate_report_task(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    report_type = payload.get("report_type", "monthly_financial")
    await write_job_log(session_maker, execution_id, "INFO", f"Generating PDF report for: {report_type}")
    await asyncio.sleep(3.0)
    await write_job_log(session_maker, execution_id, "INFO", f"Report generation completed. Uploaded to S3-mock storage.")

@register_task("test_fail")
async def test_fail_task(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    await write_job_log(session_maker, execution_id, "WARNING", "Starting job that is designed to fail...")
    await asyncio.sleep(1.0)
    raise ValueError("Deliberate task failure for retry and DLQ testing.")

@register_task("test_long_running")
async def test_long_running_task(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    duration = payload.get("duration", 10.0)
    await write_job_log(session_maker, execution_id, "INFO", f"Starting long running job for {duration} seconds")
    for i in range(int(duration)):
        await asyncio.sleep(1.0)
        await write_job_log(session_maker, execution_id, "INFO", f"Progress: {i+1}/{duration}s completed")
    await write_job_log(session_maker, execution_id, "INFO", "Long running job finished successfully")


# --- Webhook HTTP Task Executor ---
async def execute_http_webhook(payload: Dict[str, Any], execution_id: int, session_maker: async_sessionmaker):
    url = payload.get("url")
    method = payload.get("method", "POST").upper()
    headers = payload.get("headers", {})
    body = payload.get("body", {})
    timeout = float(payload.get("timeout", 10.0))

    if not url:
        raise ValueError("HTTP job payload must contain a 'url' key")

    await write_job_log(session_maker, execution_id, "INFO", f"Sending {method} webhook request to {url}")
    
    async with httpx.AsyncClient() as client:
        try:
            if method == "GET":
                response = await client.get(url, headers=headers, timeout=timeout)
            elif method == "POST":
                response = await client.post(url, json=body, headers=headers, timeout=timeout)
            elif method == "PUT":
                response = await client.put(url, json=body, headers=headers, timeout=timeout)
            elif method == "DELETE":
                response = await client.delete(url, headers=headers, timeout=timeout)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            await write_job_log(session_maker, execution_id, "INFO", f"Webhook responded with HTTP {response.status_code}")
            
            if response.status_code >= 400:
                raise httpx.HTTPStatusError(
                    f"Server returned status code {response.status_code}",
                    request=response.request,
                    response=response
                )
        except Exception as e:
            await write_job_log(session_maker, execution_id, "ERROR", f"Webhook HTTP call failed: {str(e)}")
            raise
