from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

# --- User Schemas ---
class UserBase(BaseModel):
    name: str
    email: EmailStr

class UserRegister(UserBase):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserOut(UserBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None
    user_id: Optional[int] = None


# --- Organization Schemas ---
class OrganizationBase(BaseModel):
    name: str

class OrganizationCreate(OrganizationBase):
    pass

class OrganizationUpdate(OrganizationBase):
    pass

class OrganizationOut(OrganizationBase):
    id: int
    owner_id: int
    created_at: datetime

    class Config:
        from_attributes = True


# --- Project Schemas ---
class ProjectBase(BaseModel):
    name: str
    description: Optional[str] = None

class ProjectCreate(ProjectBase):
    organization_id: int

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class ProjectOut(ProjectBase):
    id: int
    organization_id: int
    created_at: datetime

    class Config:
        from_attributes = True


# --- Retry Policy Schemas ---
class RetryPolicyBase(BaseModel):
    strategy: str = "fixed"  # fixed, linear, exponential
    max_retries: int = 3
    delay: int = 5  # in seconds
    multiplier: float = 2.0

class RetryPolicyCreate(RetryPolicyBase):
    pass

class RetryPolicyUpdate(BaseModel):
    strategy: Optional[str] = None
    max_retries: Optional[int] = None
    delay: Optional[int] = None
    multiplier: Optional[float] = None

class RetryPolicyOut(RetryPolicyBase):
    id: int

    class Config:
        from_attributes = True


# --- Queue Schemas ---
class QueueBase(BaseModel):
    name: str
    priority: int = 1
    concurrency_limit: int = 5
    paused: bool = False
    retry_policy_id: Optional[int] = None

class QueueCreate(QueueBase):
    project_id: int

class QueueUpdate(BaseModel):
    name: Optional[str] = None
    priority: Optional[int] = None
    concurrency_limit: Optional[int] = None
    paused: Optional[bool] = None
    retry_policy_id: Optional[int] = None

class QueueOut(QueueBase):
    id: int
    project_id: int
    created_at: datetime
    retry_policy: Optional[RetryPolicyOut] = None

    class Config:
        from_attributes = True


# --- Job Schemas ---
class JobBase(BaseModel):
    payload: Dict[str, Any]
    priority: int = 1
    run_at: Optional[datetime] = None
    cron_expression: Optional[str] = None
    batch_id: Optional[str] = None

class JobCreate(JobBase):
    queue_id: int

class JobBatchCreate(BaseModel):
    queue_id: int
    jobs: List[JobBase]

class JobCronCreate(BaseModel):
    queue_id: int
    payload: Dict[str, Any]
    cron_expression: str
    priority: int = 1

class JobOut(BaseModel):
    id: int
    queue_id: int
    payload: Dict[str, Any]
    status: str
    priority: int
    run_at: datetime
    cron_expression: Optional[str] = None
    batch_id: Optional[str] = None
    worker_id: Optional[str] = None
    retry_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# --- Job Execution & Logs Schemas ---
class JobLogOut(BaseModel):
    id: int
    job_execution_id: int
    log_level: str
    message: str
    timestamp: datetime

    class Config:
        from_attributes = True

class JobExecutionOut(BaseModel):
    id: int
    job_id: int
    worker_id: Optional[str] = None
    start_time: datetime
    end_time: Optional[datetime] = None
    status: str
    execution_time: Optional[float] = None
    error_message: Optional[str] = None
    logs: List[JobLogOut] = []

    class Config:
        from_attributes = True


# --- Worker Schemas ---
class WorkerOut(BaseModel):
    id: str
    hostname: str
    status: str
    last_seen: datetime
    current_jobs: int
    started_at: datetime

    class Config:
        from_attributes = True

class WorkerHeartbeatOut(BaseModel):
    id: int
    worker_id: str
    heartbeat_time: datetime

    class Config:
        from_attributes = True


# --- Dead Letter Queue Schemas ---
class DLQOut(BaseModel):
    id: int
    job_id: int
    reason: str
    failed_at: datetime
    job: JobOut

    class Config:
        from_attributes = True


# --- Dashboard Stats Schemas ---
class SystemHealth(BaseModel):
    cpu_percent: float
    memory_percent: float
    disk_percent: float
    db_connection_status: str

class QueueHealth(BaseModel):
    queue_name: str
    queue_id: int
    length: int
    active_jobs: int
    failed_jobs: int
    paused: bool

class DashboardStats(BaseModel):
    total_jobs: int
    queued_jobs: int
    running_jobs: int
    completed_jobs: int
    failed_jobs: int
    active_workers: int
    dlq_count: int

class ThroughputPoint(BaseModel):
    timestamp: str
    completed: int
    failed: int
