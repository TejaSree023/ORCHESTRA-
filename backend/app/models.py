import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, JSON, Float, Index, func
)
from sqlalchemy.orm import relationship
from backend.app.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    organizations = relationship("Organization", back_populates="owner", cascade="all, delete-orphan")


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    owner = relationship("User", back_populates="organizations")
    projects = relationship("Project", back_populates="organization", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    organization = relationship("Organization", back_populates="projects")
    queues = relationship("Queue", back_populates="project", cascade="all, delete-orphan")


class RetryPolicy(Base):
    __tablename__ = "retry_policies"

    id = Column(Integer, primary_key=True, index=True)
    strategy = Column(String, default="fixed", nullable=False)  # fixed, linear, exponential
    max_retries = Column(Integer, default=3, nullable=False)
    delay = Column(Integer, default=5, nullable=False)  # in seconds
    multiplier = Column(Float, default=2.0, nullable=False)  # for exponential strategy

    queues = relationship("Queue", back_populates="retry_policy")


class Queue(Base):
    __tablename__ = "queues"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False, unique=True)
    priority = Column(Integer, default=1, nullable=False)  # default queue priority
    concurrency_limit = Column(Integer, default=5, nullable=False)
    paused = Column(Boolean, default=False, nullable=False)
    retry_policy_id = Column(Integer, ForeignKey("retry_policies.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    project = relationship("Project", back_populates="queues")
    retry_policy = relationship("RetryPolicy", back_populates="queues")
    jobs = relationship("Job", back_populates="queue", cascade="all, delete-orphan")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    queue_id = Column(Integer, ForeignKey("queues.id", ondelete="CASCADE"), nullable=False, index=True)
    payload = Column(JSON, nullable=False)  # JSON payload
    status = Column(String, default="QUEUED", nullable=False, index=True)  # QUEUED, SCHEDULED, CLAIMED, RUNNING, COMPLETED, FAILED
    priority = Column(Integer, default=1, nullable=False, index=True)  # Higher is higher priority
    run_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    cron_expression = Column(String, nullable=True)
    batch_id = Column(String, nullable=True, index=True)
    worker_id = Column(String, ForeignKey("workers.id", ondelete="SET NULL"), nullable=True, index=True)
    retry_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)

    queue = relationship("Queue", back_populates="jobs")
    worker = relationship("Worker", back_populates="jobs")
    executions = relationship("JobExecution", back_populates="job", cascade="all, delete-orphan")
    dlq_entry = relationship("DeadLetterQueue", back_populates="job", uselist=False, cascade="all, delete-orphan")


class JobExecution(Base):
    __tablename__ = "job_executions"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(String, ForeignKey("workers.id", ondelete="SET NULL"), nullable=True, index=True)
    start_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    end_time = Column(DateTime, nullable=True)
    status = Column(String, nullable=False)  # COMPLETED, FAILED
    execution_time = Column(Float, nullable=True)  # in seconds
    error_message = Column(String, nullable=True)

    job = relationship("Job", back_populates="executions")
    worker = relationship("Worker", back_populates="executions")
    logs = relationship("JobLog", back_populates="execution", cascade="all, delete-orphan")


class JobLog(Base):
    __tablename__ = "job_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_execution_id = Column(Integer, ForeignKey("job_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    log_level = Column(String, default="INFO", nullable=False)  # INFO, WARNING, ERROR
    message = Column(String, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    execution = relationship("JobExecution", back_populates="logs")


class Worker(Base):
    __tablename__ = "workers"

    id = Column(String, primary_key=True, index=True)  # hostname/uuid
    hostname = Column(String, nullable=False)
    status = Column(String, default="ACTIVE", nullable=False, index=True)  # ACTIVE, IDLE, OFFLINE, DEAD
    last_seen = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)
    current_jobs = Column(Integer, default=0, nullable=False)
    started_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    jobs = relationship("Job", back_populates="worker")
    executions = relationship("JobExecution", back_populates="worker")
    heartbeats = relationship("WorkerHeartbeat", back_populates="worker", cascade="all, delete-orphan")


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    id = Column(Integer, primary_key=True, index=True)
    worker_id = Column(String, ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    heartbeat_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    worker = relationship("Worker", back_populates="heartbeats")


class DeadLetterQueue(Base):
    __tablename__ = "dead_letter_queue"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    reason = Column(String, nullable=False)
    failed_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    job = relationship("Job", back_populates="dlq_entry")


class ScheduledJob(Base):
    __tablename__ = "scheduled_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    cron_expression = Column(String, nullable=False)
    next_run = Column(DateTime, nullable=False)

    job = relationship("Job")


# Index Declarations for fast lookups/sorting
# (Composite indexes or single column index matching performance needs)
Index("ix_jobs_status_priority_run_at", Job.status, Job.priority, Job.run_at)
Index("ix_job_executions_job_id_worker_id", JobExecution.job_id, JobExecution.worker_id)
