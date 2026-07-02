import datetime
import psutil
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, func, and_, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from croniter import croniter

from backend.app.database import get_db, settings
from backend.app.models import (
    User, Organization, Project, Queue, RetryPolicy, Job, JobExecution, JobLog, Worker, WorkerHeartbeat, DeadLetterQueue
)
from backend.app.schemas.schemas import (
    UserRegister, UserOut, Token, OrganizationCreate, OrganizationUpdate, OrganizationOut,
    ProjectCreate, ProjectUpdate, ProjectOut, QueueCreate, QueueUpdate, QueueOut,
    RetryPolicyCreate, RetryPolicyUpdate, RetryPolicyOut, JobCreate, JobBatchCreate, JobCronCreate, JobOut,
    JobExecutionOut, WorkerOut, WorkerHeartbeatOut, DLQOut, DashboardStats, SystemHealth, QueueHealth, ThroughputPoint
)
from backend.app.auth.auth import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter()

# ==========================================
# AUTHENTICATION ENDPOINTS
# ==========================================

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserRegister, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).filter(User.email == user_in.email))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed = hash_password(user_in.password)
    db_user = User(name=user_in.name, email=user_in.email, password_hash=hashed)
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user

@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).filter(User.email == form_data.username))
    user = result.scalars().first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token = create_access_token(data={"sub": user.email, "user_id": user.id})
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


# ==========================================
# ORGANIZATIONS ENDPOINTS
# ==========================================

@router.post("/organizations", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
async def create_organization(
    org: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    db_org = Organization(name=org.name, owner_id=current_user.id)
    db.add(db_org)
    await db.commit()
    await db.refresh(db_org)
    return db_org

@router.get("/organizations", response_model=List[OrganizationOut])
async def list_organizations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Organization).filter(Organization.owner_id == current_user.id))
    return result.scalars().all()

@router.put("/organizations/{id}", response_model=OrganizationOut)
async def update_organization(
    id: int,
    org_in: OrganizationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Organization).filter(Organization.id == id, Organization.owner_id == current_user.id))
    org = result.scalars().first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    org.name = org_in.name
    await db.commit()
    await db.refresh(org)
    return org

@router.delete("/organizations/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_organization(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Organization).filter(Organization.id == id, Organization.owner_id == current_user.id))
    org = result.scalars().first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    await db.delete(org)
    await db.commit()
    return None


# ==========================================
# PROJECTS ENDPOINTS
# ==========================================

@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_in: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Verify organization ownership
    org_res = await db.execute(select(Organization).filter(Organization.id == project_in.organization_id, Organization.owner_id == current_user.id))
    if not org_res.scalars().first():
        raise HTTPException(status_code=403, detail="Not authorized to create project in this organization")

    db_proj = Project(
        organization_id=project_in.organization_id,
        name=project_in.name,
        description=project_in.description
    )
    db.add(db_proj)
    await db.commit()
    await db.refresh(db_proj)
    return db_proj

@router.get("/projects", response_model=List[ProjectOut])
async def list_projects(
    organization_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get user owned organizations
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]
    
    if organization_id:
        if organization_id not in owned_org_ids:
            raise HTTPException(status_code=403, detail="Not authorized")
        stmt = select(Project).filter(Project.organization_id == organization_id)
    else:
        stmt = select(Project).filter(Project.organization_id.in_(owned_org_ids))
        
    result = await db.execute(stmt)
    return result.scalars().all()

@router.put("/projects/{id}", response_model=ProjectOut)
async def update_project(
    id: int,
    proj_in: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get project and verify ownership through organization
    stmt = select(Project).join(Organization, Project.organization_id == Organization.id).filter(
        Project.id == id, Organization.owner_id == current_user.id
    )
    res = await db.execute(stmt)
    proj = res.scalars().first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    if proj_in.name is not None:
        proj.name = proj_in.name
    if proj_in.description is not None:
        proj.description = proj_in.description

    await db.commit()
    await db.refresh(proj)
    return proj

@router.delete("/projects/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Project).join(Organization, Project.organization_id == Organization.id).filter(
        Project.id == id, Organization.owner_id == current_user.id
    )
    res = await db.execute(stmt)
    proj = res.scalars().first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    await db.delete(proj)
    await db.commit()
    return None


# ==========================================
# RETRY POLICY ENDPOINTS
# ==========================================

@router.post("/retry-policies", response_model=RetryPolicyOut, status_code=status.HTTP_201_CREATED)
async def create_retry_policy(policy_in: RetryPolicyCreate, db: AsyncSession = Depends(get_db)):
    db_policy = RetryPolicy(**policy_in.model_dump())
    db.add(db_policy)
    await db.commit()
    await db.refresh(db_policy)
    return db_policy

@router.get("/retry-policies", response_model=List[RetryPolicyOut])
async def list_retry_policies(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(RetryPolicy))
    return res.scalars().all()


# ==========================================
# QUEUES ENDPOINTS
# ==========================================

@router.post("/queues", response_model=QueueOut, status_code=status.HTTP_201_CREATED)
async def create_queue(
    queue_in: QueueCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Verify project ownership via organization
    stmt = select(Project).join(Organization, Project.organization_id == Organization.id).filter(
        Project.id == queue_in.project_id, Organization.owner_id == current_user.id
    )
    proj_res = await db.execute(stmt)
    if not proj_res.scalars().first():
        raise HTTPException(status_code=403, detail="Not authorized to create queue in this project")

    # Verify retry policy exists
    if queue_in.retry_policy_id:
        policy_res = await db.execute(select(RetryPolicy).filter(RetryPolicy.id == queue_in.retry_policy_id))
        if not policy_res.scalars().first():
            raise HTTPException(status_code=404, detail="Retry policy not found")

    # Verify unique name
    name_res = await db.execute(select(Queue).filter(Queue.name == queue_in.name))
    if name_res.scalars().first():
        raise HTTPException(status_code=400, detail="Queue name already exists")

    db_queue = Queue(**queue_in.model_dump())
    db.add(db_queue)
    await db.commit()
    # Refresh to load relationships
    stmt_ref = select(Queue).filter(Queue.id == db_queue.id).options(selectinload(Queue.retry_policy))
    db_queue = (await db.execute(stmt_ref)).scalars().first()
    return db_queue

@router.get("/queues", response_model=List[QueueOut])
async def list_queues(
    project_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]
    
    stmt = select(Queue).join(Project, Queue.project_id == Project.id).options(selectinload(Queue.retry_policy))
    
    if project_id:
        proj_res = await db.execute(select(Project).filter(Project.id == project_id, Project.organization_id.in_(owned_org_ids)))
        if not proj_res.scalars().first():
            raise HTTPException(status_code=403, detail="Not authorized")
        stmt = stmt.filter(Queue.project_id == project_id)
    else:
        stmt = stmt.filter(Project.organization_id.in_(owned_org_ids))

    res = await db.execute(stmt)
    return res.scalars().all()

@router.patch("/queues/{id}", response_model=QueueOut)
async def update_queue(
    id: int,
    queue_in: QueueUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == id, Organization.owner_id == current_user.id
    ).options(selectinload(Queue.retry_policy))
    
    res = await db.execute(stmt)
    queue = res.scalars().first()
    if not queue:
        raise HTTPException(status_code=404, detail="Queue not found")

    update_data = queue_in.model_dump(exclude_unset=True)
    
    # Check unique name
    if "name" in update_data and update_data["name"] != queue.name:
        name_res = await db.execute(select(Queue).filter(Queue.name == update_data["name"]))
        if name_res.scalars().first():
            raise HTTPException(status_code=400, detail="Queue name already exists")
            
    # Check retry policy
    if "retry_policy_id" in update_data and update_data["retry_policy_id"] is not None:
        p_res = await db.execute(select(RetryPolicy).filter(RetryPolicy.id == update_data["retry_policy_id"]))
        if not p_res.scalars().first():
            raise HTTPException(status_code=404, detail="Retry policy not found")

    for key, val in update_data.items():
        setattr(queue, key, val)

    await db.commit()
    await db.refresh(queue)
    return queue

@router.delete("/queues/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_queue(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == id, Organization.owner_id == current_user.id
    )
    res = await db.execute(stmt)
    queue = res.scalars().first()
    if not queue:
        raise HTTPException(status_code=404, detail="Queue not found")

    await db.delete(queue)
    await db.commit()
    return None

@router.post("/queues/{id}/pause", response_model=QueueOut)
async def pause_queue(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == id, Organization.owner_id == current_user.id
    ).options(selectinload(Queue.retry_policy))
    
    res = await db.execute(stmt)
    queue = res.scalars().first()
    if not queue:
        raise HTTPException(status_code=404, detail="Queue not found")

    queue.paused = True
    await db.commit()
    await db.refresh(queue)
    return queue

@router.post("/queues/{id}/resume", response_model=QueueOut)
async def resume_queue(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == id, Organization.owner_id == current_user.id
    ).options(selectinload(Queue.retry_policy))
    
    res = await db.execute(stmt)
    queue = res.scalars().first()
    if not queue:
        raise HTTPException(status_code=404, detail="Queue not found")

    queue.paused = False
    await db.commit()
    await db.refresh(queue)
    return queue


# ==========================================
# JOBS ENDPOINTS
# ==========================================

@router.post("/jobs", response_model=JobOut, status_code=status.HTTP_201_CREATED)
async def create_job(job_in: JobCreate, db: AsyncSession = Depends(get_db)):
    # Verify queue exists
    queue_res = await db.execute(select(Queue).filter(Queue.id == job_in.queue_id))
    queue = queue_res.scalars().first()
    if not queue:
        raise HTTPException(status_code=404, detail="Queue not found")

    # Set run_at
    run_at = job_in.run_at or datetime.datetime.utcnow()
    status_str = "QUEUED"

    if job_in.cron_expression:
        try:
            cron = croniter(job_in.cron_expression, datetime.datetime.utcnow())
            run_at = cron.get_next(datetime.datetime)
            status_str = "QUEUED"
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid cron expression: {str(e)}")

    db_job = Job(
        queue_id=job_in.queue_id,
        payload=job_in.payload,
        status=status_str,
        priority=job_in.priority,
        run_at=run_at,
        cron_expression=job_in.cron_expression,
        batch_id=job_in.batch_id
    )
    db.add(db_job)
    await db.commit()
    await db.refresh(db_job)
    return db_job

@router.post("/jobs/batch", response_model=List[JobOut], status_code=status.HTTP_201_CREATED)
async def create_batch_jobs(batch_in: JobBatchCreate, db: AsyncSession = Depends(get_db)):
    queue_res = await db.execute(select(Queue).filter(Queue.id == batch_in.queue_id))
    if not queue_res.scalars().first():
        raise HTTPException(status_code=404, detail="Queue not found")

    batch_id = f"batch-{uuid.uuid4().hex[:8]}"
    created_jobs = []
    
    for job_schema in batch_in.jobs:
        run_at = job_schema.run_at or datetime.datetime.utcnow()
        status_str = "QUEUED"
        
        if job_schema.cron_expression:
            try:
                cron = croniter(job_schema.cron_expression, datetime.datetime.utcnow())
                run_at = cron.get_next(datetime.datetime)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid cron expression: {str(e)}")

        db_job = Job(
            queue_id=batch_in.queue_id,
            payload=job_schema.payload,
            status=status_str,
            priority=job_schema.priority,
            run_at=run_at,
            cron_expression=job_schema.cron_expression,
            batch_id=batch_id
        )
        db.add(db_job)
        created_jobs.append(db_job)
        
    await db.commit()
    for job in created_jobs:
        await db.refresh(job)
    return created_jobs

@router.get("/jobs", response_model=List[JobOut])
async def list_jobs(
    status: Optional[str] = None,
    queue_id: Optional[int] = None,
    worker_id: Optional[str] = None,
    priority: Optional[int] = None,
    batch_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Verify auth/access: only show jobs of user's projects
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]
    
    stmt = select(Job).join(Queue, Job.queue_id == Queue.id).join(Project, Queue.project_id == Project.id).filter(
        Project.organization_id.in_(owned_org_ids)
    )

    if status:
        stmt = stmt.filter(Job.status == status.upper())
    if queue_id:
        stmt = stmt.filter(Job.queue_id == queue_id)
    if worker_id:
        stmt = stmt.filter(Job.worker_id == worker_id)
    if priority:
        stmt = stmt.filter(Job.priority == priority)
    if batch_id:
        stmt = stmt.filter(Job.batch_id == batch_id)

    # Order newest first
    stmt = stmt.order_by(Job.created_at.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

@router.get("/jobs/{id}")
async def get_job_details(id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # Fetch job with executions and execution logs
    stmt = select(Job).filter(Job.id == id).options(
        selectinload(Job.executions).selectinload(JobExecution.logs)
    )
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Verify user owns the project the queue is in
    q_stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == job.queue_id, Organization.owner_id == current_user.id
    )
    q_res = await db.execute(q_stmt)
    if not q_res.scalars().first():
        raise HTTPException(status_code=403, detail="Not authorized")

    # Format executions manually to serialize correctly
    executions_data = []
    for ex in job.executions:
        logs_data = [{
            "id": log.id,
            "job_execution_id": log.job_execution_id,
            "log_level": log.log_level,
            "message": log.message,
            "timestamp": log.timestamp
        } for log in ex.logs]
        
        executions_data.append({
            "id": ex.id,
            "job_id": ex.job_id,
            "worker_id": ex.worker_id,
            "start_time": ex.start_time,
            "end_time": ex.end_time,
            "status": ex.status,
            "execution_time": ex.execution_time,
            "error_message": ex.error_message,
            "logs": logs_data
        })

    return {
        "id": job.id,
        "queue_id": job.queue_id,
        "payload": job.payload,
        "status": job.status,
        "priority": job.priority,
        "run_at": job.run_at,
        "cron_expression": job.cron_expression,
        "batch_id": job.batch_id,
        "worker_id": job.worker_id,
        "retry_count": job.retry_count,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "executions": executions_data
    }

@router.delete("/jobs/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_job(id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    stmt = select(Job).filter(Job.id == id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Verify authorization
    q_stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == job.queue_id, Organization.owner_id == current_user.id
    )
    if not (await db.execute(q_stmt)).scalars().first():
        raise HTTPException(status_code=403, detail="Not authorized")

    if job.status in ("CLAIMED", "RUNNING"):
        raise HTTPException(status_code=400, detail="Cannot cancel a currently running job")

    await db.delete(job)
    await db.commit()
    return None

@router.post("/jobs/{id}/retry", response_model=JobOut)
async def retry_failed_job(id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    stmt = select(Job).filter(Job.id == id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Verify authorization
    q_stmt = select(Queue).join(Project, Queue.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).filter(
        Queue.id == job.queue_id, Organization.owner_id == current_user.id
    )
    if not (await db.execute(q_stmt)).scalars().first():
        raise HTTPException(status_code=403, detail="Not authorized")

    if job.status not in ("FAILED", "COMPLETED"):
        raise HTTPException(status_code=400, detail="Job is not in failed or completed state")

    # Reset job to QUEUED, reset retry counter, set run_at to now
    job.status = "QUEUED"
    job.run_at = datetime.datetime.utcnow()
    job.retry_count = 0
    job.worker_id = None
    job.updated_at = datetime.datetime.utcnow()

    # If it was in DLQ, remove it
    await db.execute(delete(DeadLetterQueue).filter(DeadLetterQueue.job_id == job.id))

    await db.commit()
    await db.refresh(job)
    return job


# ==========================================
# WORKERS ENDPOINTS
# ==========================================

@router.get("/workers", response_model=List[WorkerOut])
async def list_workers(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Worker).order_by(Worker.last_seen.desc()))
    return res.scalars().all()

@router.get("/workers/{id}", response_model=WorkerOut)
async def get_worker(id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Worker).filter(Worker.id == id))
    worker = res.scalars().first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")
    return worker

@router.get("/workers/heartbeats", response_model=List[WorkerHeartbeatOut])
async def list_heartbeats(limit: int = 50, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkerHeartbeat).order_by(WorkerHeartbeat.heartbeat_time.desc()).limit(limit))
    return res.scalars().all()


# ==========================================
# DASHBOARD ENDPOINTS
# ==========================================

@router.get("/stats", response_model=DashboardStats)
async def get_stats(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # Scope metrics to user's projects/queues/jobs
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]
    
    # User's jobs query basis
    jobs_stmt = select(Job).join(Queue, Job.queue_id == Queue.id).join(Project, Queue.project_id == Project.id).filter(
        Project.organization_id.in_(owned_org_ids)
    )

    # 1. Counts of jobs in statuses
    total = (await db.execute(select(func.count()).select_from(jobs_stmt.subquery()))).scalar_one()
    queued = (await db.execute(select(func.count()).select_from(jobs_stmt.filter(Job.status == "QUEUED").subquery()))).scalar_one()
    running = (await db.execute(select(func.count()).select_from(jobs_stmt.filter(Job.status.in_(["CLAIMED", "RUNNING"])).subquery()))).scalar_one()
    completed = (await db.execute(select(func.count()).select_from(jobs_stmt.filter(Job.status == "COMPLETED").subquery()))).scalar_one()
    failed = (await db.execute(select(func.count()).select_from(jobs_stmt.filter(Job.status == "FAILED").subquery()))).scalar_one()
    
    # 2. Worker counts (global)
    # Threshold for active worker: last seen in 20s
    threshold = datetime.datetime.utcnow() - datetime.timedelta(seconds=20)
    active_workers = (await db.execute(select(func.count(Worker.id)).filter(Worker.last_seen >= threshold, Worker.status == "ACTIVE"))).scalar_one()

    # 3. DLQ Count
    dlq_stmt = select(DeadLetterQueue).join(Job, DeadLetterQueue.job_id == Job.id).join(Queue, Job.queue_id == Queue.id).join(Project, Queue.project_id == Project.id).filter(
        Project.organization_id.in_(owned_org_ids)
    )
    dlq_count = (await db.execute(select(func.count()).select_from(dlq_stmt.subquery()))).scalar_one()

    return DashboardStats(
        total_jobs=total,
        queued_jobs=queued,
        running_jobs=running,
        completed_jobs=completed,
        failed_jobs=failed,
        active_workers=active_workers,
        dlq_count=dlq_count
    )

@router.get("/throughput", response_model=List[ThroughputPoint])
async def get_throughput(
    minutes: int = 15,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns successful vs failed jobs executed per minute in the last N minutes.
    Aggregates database results in Python to be 100% database-agnostic.
    """
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]

    threshold = datetime.datetime.utcnow() - datetime.timedelta(minutes=minutes)
    
    # Query executions that completed or failed in this timeframe, linked to user's organizations
    stmt = select(JobExecution).join(Job, JobExecution.job_id == Job.id).join(Queue, Job.queue_id == Queue.id).join(Project, Queue.project_id == Project.id).filter(
        Project.organization_id.in_(owned_org_ids),
        JobExecution.end_time >= threshold
    )
    
    res = await db.execute(stmt)
    executions = res.scalars().all()
    
    # Set up time buckets
    now = datetime.datetime.utcnow()
    buckets = {}
    for i in range(minutes):
        t = now - datetime.timedelta(minutes=i)
        key = t.strftime("%H:%M")
        buckets[key] = {"completed": 0, "failed": 0}

    for ex in executions:
        if not ex.end_time:
            continue
        key = ex.end_time.strftime("%H:%M")
        if key in buckets:
            if ex.status == "COMPLETED":
                buckets[key]["completed"] += 1
            else:
                buckets[key]["failed"] += 1

    # Convert to sorted list of points
    points = []
    for key in sorted(buckets.keys()):
        points.append(ThroughputPoint(
            timestamp=key,
            completed=buckets[key]["completed"],
            failed=buckets[key]["failed"]
        ))
        
    return points

@router.get("/queue-health", response_model=List[QueueHealth])
async def get_queue_health(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    orgs_res = await db.execute(select(Organization.id).filter(Organization.owner_id == current_user.id))
    owned_org_ids = [row[0] for row in orgs_res.all()]

    # Fetch user queues
    queues_stmt = select(Queue).join(Project, Queue.project_id == Project.id).filter(
        Project.organization_id.in_(owned_org_ids)
    )
    queues = (await db.execute(queues_stmt)).scalars().all()

    health_list = []
    for queue in queues:
        # Length (Queued)
        queued_count = (await db.execute(
            select(func.count(Job.id)).filter(Job.queue_id == queue.id, Job.status == "QUEUED")
        )).scalar_one()

        # Active (Running or Claimed)
        active_count = (await db.execute(
            select(func.count(Job.id)).filter(Job.queue_id == queue.id, Job.status.in_(["CLAIMED", "RUNNING"]))
        )).scalar_one()

        # Failed
        failed_count = (await db.execute(
            select(func.count(Job.id)).filter(Job.queue_id == queue.id, Job.status == "FAILED")
        )).scalar_one()

        health_list.append(QueueHealth(
            queue_name=queue.name,
            queue_id=queue.id,
            length=queued_count,
            active_jobs=active_count,
            failed_jobs=failed_count,
            paused=queue.paused
        ))

    return health_list

@router.get("/system-health", response_model=SystemHealth)
async def get_system_health(db: AsyncSession = Depends(get_db)):
    cpu = psutil.cpu_percent()
    memory = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    
    # Ping database to check connection
    db_status = "HEALTHY"
    try:
        await db.execute(select(1))
    except Exception:
        db_status = "UNHEALTHY"

    return SystemHealth(
        cpu_percent=cpu,
        memory_percent=memory,
        disk_percent=disk,
        db_connection_status=db_status
    )
