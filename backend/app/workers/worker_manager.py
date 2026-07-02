import asyncio
import datetime
import os
import socket
import logging
import time
import uuid
import sys
from typing import Set, Dict, Any, Optional
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from croniter import croniter

from backend.app.database import AsyncSessionLocal
from backend.app.models import Queue, Job, JobExecution, Worker, WorkerHeartbeat, DeadLetterQueue, RetryPolicy
from backend.app.workers.tasks import TASK_REGISTRY, execute_http_webhook, write_job_log
from backend.app.retry.retry_service import calculate_next_delay

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("worker.manager")

class WorkerService:
    def __init__(
        self,
        worker_id: Optional[str] = None,
        max_concurrent_jobs: int = 10,
        session_maker: async_sessionmaker = AsyncSessionLocal
    ):
        self.hostname = socket.gethostname()
        self.worker_id = worker_id or f"{self.hostname}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.max_concurrent_jobs = max_concurrent_jobs
        self.session_maker = session_maker
        
        self.active_tasks: Set[asyncio.Task] = set()
        self.stop_event = asyncio.Event()
        self.running_loops = []

    async def register_worker(self):
        """Registers the worker in the database or updates its status to ACTIVE."""
        async with self.session_maker() as session:
            # Check if exists
            result = await session.execute(select(Worker).filter(Worker.id == self.worker_id))
            worker = result.scalars().first()
            if not worker:
                worker = Worker(
                    id=self.worker_id,
                    hostname=self.hostname,
                    status="ACTIVE",
                    started_at=datetime.datetime.utcnow(),
                    last_seen=datetime.datetime.utcnow()
                )
                session.add(worker)
            else:
                worker.status = "ACTIVE"
                worker.last_seen = datetime.datetime.utcnow()
            await session.commit()
            logger.info(f"Worker {self.worker_id} registered and marked ACTIVE.")

    async def deregister_worker(self):
        """Marks the worker as OFFLINE on shutdown."""
        async with self.session_maker() as session:
            result = await session.execute(select(Worker).filter(Worker.id == self.worker_id))
            worker = result.scalars().first()
            if worker:
                worker.status = "OFFLINE"
                worker.last_seen = datetime.datetime.utcnow()
                worker.current_jobs = 0
                await session.commit()
                logger.info(f"Worker {self.worker_id} successfully deregistered (marked OFFLINE).")

    async def send_heartbeat(self):
        """Updates worker metadata and inserts a heartbeat log."""
        async with self.session_maker() as session:
            # Update Worker last_seen and current jobs
            result = await session.execute(select(Worker).filter(Worker.id == self.worker_id))
            worker = result.scalars().first()
            if worker:
                worker.last_seen = datetime.datetime.utcnow()
                worker.current_jobs = len(self.active_tasks)
                worker.status = "ACTIVE"
                
                # Insert WorkerHeartbeat record
                heartbeat = WorkerHeartbeat(
                    worker_id=self.worker_id,
                    heartbeat_time=datetime.datetime.utcnow()
                )
                session.add(heartbeat)
                await session.commit()

    async def heartbeat_loop(self):
        logger.info("Heartbeat loop started.")
        while not self.stop_event.is_set():
            try:
                await self.send_heartbeat()
            except Exception as e:
                logger.error(f"Error in heartbeat loop: {str(e)}")
            await asyncio.sleep(5.0)

    async def claim_next_job(self) -> Optional[tuple[int, int]]:
        """
        Atomically claims the next eligible job from the database.
        Checks for queue pause state, queue concurrency limits, priority, and run_at.
        Returns a tuple of (job_id, execution_id) if claimed, else None.
        """
        async with self.session_maker() as session:
            try:
                # 1. Subquery to count currently running/claimed jobs per queue
                active_jobs_sub = select(
                    Job.queue_id,
                    func.count(Job.id).label("active_count")
                ).filter(
                    Job.status.in_(["CLAIMED", "RUNNING"])
                ).group_by(Job.queue_id).subquery()

                # 2. Main statement to find the next eligible job
                stmt = select(Job).join(Queue, Job.queue_id == Queue.id).outerjoin(
                    active_jobs_sub, Queue.id == active_jobs_sub.c.queue_id
                ).filter(
                    Job.status == "QUEUED",
                    Job.run_at <= datetime.datetime.utcnow(),
                    Queue.paused == False,
                    func.coalesce(active_jobs_sub.c.active_count, 0) < Queue.concurrency_limit
                ).order_by(
                    Job.priority.desc(),
                    Job.created_at.asc()
                ).limit(1)

                # Use FOR UPDATE SKIP LOCKED if dialect supports it
                if session.bind.dialect.name in ("postgresql", "mysql"):
                    stmt = stmt.with_for_update(of=Job, skip_locked=True)

                result = await session.execute(stmt)
                job = result.scalars().first()

                if not job:
                    return None

                # 3. Mark the job as claimed and running
                job.status = "RUNNING"
                job.worker_id = self.worker_id
                job.updated_at = datetime.datetime.utcnow()

                # 4. Insert execution entry
                execution = JobExecution(
                    job_id=job.id,
                    worker_id=self.worker_id,
                    start_time=datetime.datetime.utcnow(),
                    status="RUNNING"
                )
                session.add(execution)
                await session.flush()  # Populates execution.id

                execution_id = execution.id
                job_id = job.id

                await session.commit()
                logger.info(f"Worker claimed Job {job_id} (Execution {execution_id})")
                return job_id, execution_id

            except Exception as e:
                await session.rollback()
                logger.error(f"Error claiming job: {str(e)}")
                return None

    async def run_job(self, job_id: int, execution_id: int):
        """Asynchronously executes a claimed job and handles retries / completion."""
        start_time = time.time()
        error_msg = None
        
        async with self.session_maker() as session:
            # Load the job along with its queue and associated retry policy
            stmt = select(Job).filter(Job.id == job_id).options(
                selectinload(Job.queue).selectinload(Queue.retry_policy)
            )
            result = await session.execute(stmt)
            job = result.scalars().first()
            
            if not job:
                logger.error(f"Job {job_id} not found in execution context.")
                return

            payload = job.payload
            task_name = payload.get("task_name")
            is_webhook = "url" in payload

        # Run task
        try:
            await write_job_log(self.session_maker, execution_id, "INFO", f"Job execution started on worker {self.worker_id}")
            
            if is_webhook:
                await execute_http_webhook(payload, execution_id, self.session_maker)
            elif task_name in TASK_REGISTRY:
                await TASK_REGISTRY[task_name](payload, execution_id, self.session_maker)
            else:
                raise ValueError(f"Unknown task name '{task_name}' and no webhook 'url' payload provided.")
            
            await write_job_log(self.session_maker, execution_id, "INFO", "Job executed successfully")
            status = "COMPLETED"
        except Exception as e:
            error_msg = str(e)
            await write_job_log(self.session_maker, execution_id, "ERROR", f"Job failed with error: {error_msg}")
            status = "FAILED"

        # Update database with results
        execution_time = time.time() - start_time
        
        async with self.session_maker() as session:
            # Re-fetch job and execution
            job_result = await session.execute(
                select(Job).filter(Job.id == job_id).options(
                    selectinload(Job.queue).selectinload(Queue.retry_policy)
                )
            )
            job = job_result.scalars().first()
            
            exec_result = await session.execute(select(JobExecution).filter(JobExecution.id == execution_id))
            execution = exec_result.scalars().first()
            
            if not job or not execution:
                logger.error(f"Database error: could not find job {job_id} or execution {execution_id} to update.")
                return

            execution.status = status
            execution.end_time = datetime.datetime.utcnow()
            execution.execution_time = execution_time
            execution.error_message = error_msg

            if status == "COMPLETED":
                if job.cron_expression:
                    # Reschedule recurring cron job
                    try:
                        cron = croniter(job.cron_expression, datetime.datetime.utcnow())
                        next_run = cron.get_next(datetime.datetime)
                        job.status = "QUEUED"
                        job.run_at = next_run
                        job.worker_id = None
                        job.retry_count = 0
                        await write_job_log(
                            self.session_maker, execution_id, "INFO",
                            f"Rescheduled cron job for next run at: {next_run}"
                        )
                    except Exception as cron_err:
                        job.status = "FAILED"
                        job.worker_id = None
                        await write_job_log(
                            self.session_maker, execution_id, "ERROR",
                            f"Failed to parse cron expression '{job.cron_expression}': {str(cron_err)}"
                        )
                else:
                    job.status = "COMPLETED"
                    job.worker_id = None
            else:
                # Handle Failure & Retries
                policy: Optional[RetryPolicy] = job.queue.retry_policy
                job.retry_count += 1
                
                next_delay = None
                if policy:
                    next_delay = calculate_next_delay(
                        strategy=policy.strategy,
                        max_retries=policy.max_retries,
                        base_delay=policy.delay,
                        multiplier=policy.multiplier,
                        retry_count=job.retry_count
                    )

                if next_delay is not None:
                    job.status = "QUEUED"
                    job.run_at = datetime.datetime.utcnow() + datetime.timedelta(seconds=next_delay)
                    job.worker_id = None
                    await write_job_log(
                        self.session_maker, execution_id, "WARNING",
                        f"Job failed. Scheduling retry #{job.retry_count} in {next_delay} seconds at {job.run_at}"
                    )
                else:
                    # Move to Dead Letter Queue
                    dlq_entry = DeadLetterQueue(
                        job_id=job.id,
                        reason=error_msg or "Max retries exceeded without specific error",
                        failed_at=datetime.datetime.utcnow()
                    )
                    session.add(dlq_entry)
                    
                    if job.cron_expression:
                        # Reschedule next run of cron despite failure
                        try:
                            cron = croniter(job.cron_expression, datetime.datetime.utcnow())
                            next_run = cron.get_next(datetime.datetime)
                            job.status = "QUEUED"
                            job.run_at = next_run
                            job.worker_id = None
                            job.retry_count = 0
                            await write_job_log(
                                self.session_maker, execution_id, "ERROR",
                                f"Job failed all retries. Moved to DLQ. Rescheduled recurring cron for next run at: {next_run}"
                            )
                        except Exception as cron_err:
                            job.status = "FAILED"
                            job.worker_id = None
                            await write_job_log(
                                self.session_maker, execution_id, "ERROR",
                                f"Job failed all retries. Moved to DLQ. Failed to reschedule cron due to expression error: {str(cron_err)}"
                            )
                    else:
                        job.status = "FAILED"
                        job.worker_id = None
                        await write_job_log(
                            self.session_maker, execution_id, "ERROR",
                            "Job failed. Max retries exceeded. Moved to Dead Letter Queue (DLQ)."
                        )

            job.updated_at = datetime.datetime.utcnow()
            await session.commit()

    def _task_done_callback(self, task: asyncio.Task):
        self.active_tasks.discard(task)
        # Wake up the poll loop immediately when a job finishes
        # This increases throughput when capacity opens up

    async def poll_loop(self):
        logger.info("Job polling loop started.")
        while not self.stop_event.is_set():
            if len(self.active_tasks) >= self.max_concurrent_jobs:
                # Capacity full, wait a bit
                await asyncio.sleep(0.2)
                continue

            claimed = await self.claim_next_job()
            if claimed:
                job_id, execution_id = claimed
                # Spawn job run in the background
                task = asyncio.create_task(self.run_job(job_id, execution_id))
                self.active_tasks.add(task)
                task.add_done_callback(self._task_done_callback)
                # Query again immediately to maximize processing rate
                continue
            
            # No jobs found, sleep
            await asyncio.sleep(1.0)

    async def start(self):
        """Starts the worker services."""
        await self.register_worker()
        
        # Create heartbeat and poll loops
        self.running_loops = [
            asyncio.create_task(self.heartbeat_loop()),
            asyncio.create_task(self.poll_loop())
        ]
        
        logger.info(f"Worker {self.worker_id} started successfully with capacity={self.max_concurrent_jobs}.")
        
        # Wait for stop event
        await self.stop_event.wait()
        
        # Cancel loops
        for loop_task in self.running_loops:
            loop_task.cancel()
        
        # Wait for cancellation to complete
        await asyncio.gather(*self.running_loops, return_exceptions=True)
        
        # Await active tasks (graceful shutdown)
        if self.active_tasks:
            logger.info(f"Waiting for {len(self.active_tasks)} active jobs to complete...")
            # Wait up to 10 seconds for tasks to complete
            done, pending = await asyncio.wait(self.active_tasks, timeout=10.0)
            if pending:
                logger.warning(f"Force-cancelling {len(pending)} jobs that did not complete within timeout.")
                for pending_task in pending:
                    pending_task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

        await self.deregister_worker()
        logger.info("Worker shutdown complete.")

    def stop(self):
        """Triggers worker shutdown."""
        logger.info("Worker shutdown initiated...")
        self.stop_event.set()

async def run_worker_cli():
    # Setup database connection
    # Simple CLI wrapper
    worker = WorkerService()
    
    # Handle shutdown signals
    loop = asyncio.get_running_loop()
    
    def signal_handler():
        worker.stop()

    if sys.platform != 'win32':
        import signal
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, signal_handler)
    else:
        # On Windows, we can catch KeyboardInterrupt or wrap it
        pass

    try:
        await worker.start()
    except asyncio.CancelledError:
        pass

if __name__ == "__main__":
    try:
        asyncio.run(run_worker_cli())
    except KeyboardInterrupt:
        logger.info("Worker terminated by user.")
