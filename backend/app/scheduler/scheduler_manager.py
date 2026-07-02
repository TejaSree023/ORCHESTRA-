import asyncio
import datetime
import logging
from sqlalchemy import select, update, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.app.database import AsyncSessionLocal
from backend.app.models import Worker, Job, Queue, RetryPolicy, DeadLetterQueue, JobExecution, JobLog
from backend.app.retry.retry_service import calculate_next_delay

logger = logging.getLogger("scheduler.manager")

class BackgroundSchedulerService:
    def __init__(
        self,
        session_maker: async_sessionmaker = AsyncSessionLocal,
        check_interval: float = 10.0
    ):
        self.session_maker = session_maker
        self.check_interval = check_interval
        self.stop_event = asyncio.Event()
        self.task: Optional[asyncio.Task] = None

    async def start(self):
        """Starts the background scheduler loop."""
        self.task = asyncio.create_task(self.run_loop())
        logger.info("Background Scheduler Service started.")

    async def stop(self):
        """Stops the background scheduler loop."""
        if self.task:
            self.stop_event.set()
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            logger.info("Background Scheduler Service stopped.")

    async def run_loop(self):
        while not self.stop_event.is_set():
            try:
                await self.recover_orphans()
            except Exception as e:
                logger.error(f"Error in orphan recovery loop: {str(e)}")
            await asyncio.sleep(self.check_interval)

    async def recover_orphans(self):
        """
        Scans workers for missed heartbeats (last_seen > 20 seconds ago).
        Marks the workers as DEAD and reschedules their active jobs.
        """
        threshold = datetime.datetime.utcnow() - datetime.timedelta(seconds=20)
        
        async with self.session_maker() as session:
            # 1. Find all ACTIVE/IDLE workers that have exceeded the heartbeat threshold
            result = await session.execute(
                select(Worker).filter(
                    Worker.last_seen < threshold,
                    Worker.status.in_(["ACTIVE", "IDLE"])
                )
            )
            dead_workers = result.scalars().all()
            
            if not dead_workers:
                return

            dead_worker_ids = [w.id for w in dead_workers]
            logger.warning(f"Detected {len(dead_workers)} dead workers: {dead_worker_ids}")

            # 2. Mark workers as DEAD in database
            for worker in dead_workers:
                worker.status = "DEAD"
            
            # 3. Find jobs assigned to these workers that are currently CLAIMED or RUNNING
            jobs_stmt = select(Job).filter(
                Job.worker_id.in_(dead_worker_ids),
                Job.status.in_(["CLAIMED", "RUNNING"])
            ).options(selectinload(Job.queue).selectinload(Queue.retry_policy))
            
            jobs_result = await session.execute(jobs_stmt)
            orphaned_jobs = jobs_result.scalars().all()

            if orphaned_jobs:
                logger.warning(f"Found {len(orphaned_jobs)} orphaned jobs to recover: {[j.id for j in orphaned_jobs]}")

            for job in orphaned_jobs:
                # Treat orphan recovery as a failure because the worker crashed
                job.retry_count += 1
                policy = job.queue.retry_policy
                
                # Fetch the active running execution for this job to fail it
                exec_stmt = select(JobExecution).filter(
                    JobExecution.job_id == job.id,
                    JobExecution.worker_id == job.worker_id,
                    JobExecution.status == "RUNNING"
                ).order_by(JobExecution.start_time.desc()).limit(1)
                
                exec_result = await session.execute(exec_stmt)
                execution = exec_result.scalars().first()
                
                error_msg = f"Worker {job.worker_id} crashed or went offline (missed heartbeat > 20s)."
                
                if execution:
                    execution.status = "FAILED"
                    execution.end_time = datetime.datetime.utcnow()
                    execution.error_message = error_msg
                    
                    # Add a log entry for the crash
                    crash_log = JobLog(
                        job_execution_id=execution.id,
                        log_level="ERROR",
                        message=error_msg
                    )
                    session.add(crash_log)

                # Apply retry calculation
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
                    logger.info(f"Rescheduled orphaned Job {job.id} for retry in {next_delay}s.")
                else:
                    job.status = "FAILED"
                    job.worker_id = None
                    # Move to DLQ
                    dlq = DeadLetterQueue(
                        job_id=job.id,
                        reason=error_msg,
                        failed_at=datetime.datetime.utcnow()
                    )
                    session.add(dlq)
                    logger.info(f"Orphaned Job {job.id} failed all retries. Moved to DLQ.")

                job.updated_at = datetime.datetime.utcnow()

            await session.commit()
