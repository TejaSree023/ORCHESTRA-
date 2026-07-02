import asyncio
import datetime
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import User, Organization, Project, Queue, RetryPolicy, Job, JobExecution, Worker, DeadLetterQueue
from backend.app.workers.worker_manager import WorkerService
from backend.app.scheduler.scheduler_manager import BackgroundSchedulerService

@pytest.mark.asyncio
async def test_auth_and_resources(client: AsyncClient, db_session: AsyncSession):
    # 1. Register User
    reg_data = {"name": "Test User", "email": "test@example.com", "password": "Password123!"}
    res = await client.post("/register", json=reg_data)
    assert res.status_code == 201
    assert res.json()["email"] == "test@example.com"

    # Duplication check
    res_dup = await client.post("/register", json=reg_data)
    assert res_dup.status_code == 400

    # 2. Login
    login_data = {"username": "test@example.com", "password": "Password123!"}
    res_login = await client.post("/login", data=login_data)
    assert res_login.status_code == 200
    token = res_login.json()["access_token"]
    assert token

    headers = {"Authorization": f"Bearer {token}"}

    # 3. Get Me
    res_me = await client.get("/me", headers=headers)
    assert res_me.status_code == 200
    assert res_me.json()["email"] == "test@example.com"

    # Blocked without auth
    res_blocked = await client.get("/me")
    assert res_blocked.status_code == 401

    # 4. Create Organization
    res_org = await client.post("/organizations", json={"name": "Org 1"}, headers=headers)
    assert res_org.status_code == 201
    org_id = res_org.json()["id"]

    # 5. Create Project
    res_proj = await client.post("/projects", json={"organization_id": org_id, "name": "Project 1", "description": "Desc"}, headers=headers)
    assert res_proj.status_code == 201
    proj_id = res_proj.json()["id"]

    # 6. Create Retry Policy
    res_policy = await client.post("/retry-policies", json={"strategy": "exponential", "max_retries": 2, "delay": 2, "multiplier": 2.0})
    assert res_policy.status_code == 201
    policy_id = res_policy.json()["id"]

    # 7. Create Queue
    queue_data = {
        "project_id": proj_id,
        "name": "high-priority-queue",
        "priority": 10,
        "concurrency_limit": 2,
        "retry_policy_id": policy_id
    }
    res_queue = await client.post("/queues", json=queue_data, headers=headers)
    assert res_queue.status_code == 201
    queue_id = res_queue.json()["id"]

    # 8. Pause Queue
    res_pause = await client.post(f"/queues/{queue_id}/pause", headers=headers)
    assert res_pause.status_code == 200
    assert res_pause.json()["paused"] is True

    # 9. Resume Queue
    res_resume = await client.post(f"/queues/{queue_id}/resume", headers=headers)
    assert res_resume.status_code == 200
    assert res_resume.json()["paused"] is False


@pytest.mark.asyncio
async def test_job_lifecycle_and_worker_claiming(client: AsyncClient, db_session: AsyncSession):
    # Setup dependencies
    user = User(name="User", email="worker@example.com", password_hash="dummy")
    db_session.add(user)
    await db_session.flush()

    org = Organization(name="Test Org", owner_id=user.id)
    db_session.add(org)
    await db_session.flush()

    proj = Project(organization_id=org.id, name="Test Proj")
    db_session.add(proj)
    await db_session.flush()

    policy = RetryPolicy(strategy="fixed", max_retries=1, delay=1)
    db_session.add(policy)
    await db_session.flush()

    queue = Queue(project_id=proj.id, name="task-queue", priority=5, concurrency_limit=2, retry_policy_id=policy.id)
    db_session.add(queue)
    await db_session.commit()

    headers = {"Authorization": "Bearer dummy"} # Note: Override allows skipping token validation if we want, but since overrides are set, we will use mock db

    # 1. Enqueue job
    job_in = {
        "queue_id": queue.id,
        "payload": {"task_name": "send_email", "email": "hello@test.com"},
        "priority": 5
    }
    
    # Use direct client route (requires token if headers are not mocked, so let's obtain an actual token)
    # Let's create user with proper credentials
    await client.post("/register", json={"name": "Worker Admin", "email": "admin@orchestra.com", "password": "PassWord456!"})
    login_res = await client.post("/login", data={"username": "admin@orchestra.com", "password": "PassWord456!"})
    token = login_res.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    # Fetch fresh org and proj under this user
    res_org = await client.post("/organizations", json={"name": "Orchestra Org"}, headers=auth_headers)
    org_id = res_org.json()["id"]
    res_proj = await client.post("/projects", json={"organization_id": org_id, "name": "Orchestra Proj"}, headers=auth_headers)
    proj_id = res_proj.json()["id"]

    # Re-create queue for the authorized user
    res_queue = await client.post("/queues", json={
        "project_id": proj_id,
        "name": "orchestra-queue",
        "priority": 5,
        "concurrency_limit": 2,
        "retry_policy_id": policy.id
    }, headers=auth_headers)
    active_queue_id = res_queue.json()["id"]

    # Create job
    job_res = await client.post("/jobs", json={
        "queue_id": active_queue_id,
        "payload": {"task_name": "send_email", "email": "test@test.com"},
        "priority": 10
    })
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]

    # Verify enqueued job exists
    job_db_res = await db_session.execute(select(Job).filter(Job.id == job_id))
    job_db = job_db_res.scalars().first()
    assert job_db.status == "QUEUED"

    # Instantiate worker programmatically to claim and execute
    # Override sessionmaker to use testing sessionmaker
    from backend.tests.conftest import TestingSessionLocal
    worker = WorkerService(worker_id="test-worker-1", max_concurrent_jobs=5, session_maker=TestingSessionLocal)
    await worker.register_worker()

    # Claim job
    claimed = await worker.claim_next_job()
    assert claimed is not None
    claimed_job_id, execution_id = claimed
    assert claimed_job_id == job_id

    # Verify status changed to RUNNING and worker_id is assigned
    await db_session.commit() # Sync
    db_session.expire_all()
    job_running_res = await db_session.execute(select(Job).filter(Job.id == job_id))
    job_running = job_running_res.scalars().first()
    assert job_running.status == "RUNNING"
    assert job_running.worker_id == "test-worker-1"

    # Execute the job
    await worker.run_job(job_id, execution_id)

    # Verify job is COMPLETED
    db_session.expire_all()
    job_done_res = await db_session.execute(select(Job).filter(Job.id == job_id))
    job_done = job_done_res.scalars().first()
    assert job_done.status == "COMPLETED"


@pytest.mark.asyncio
async def test_retry_policies_and_dlq(client: AsyncClient, db_session: AsyncSession):
    # Setup a project and queue under our user
    await client.post("/register", json={"name": "DLQ Admin", "email": "dlq@test.com", "password": "PassWord456!"})
    login_res = await client.post("/login", data={"username": "dlq@test.com", "password": "PassWord456!"})
    token = login_res.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    res_org = await client.post("/organizations", json={"name": "DLQ Org"}, headers=auth_headers)
    org_id = res_org.json()["id"]
    res_proj = await client.post("/projects", json={"organization_id": org_id, "name": "DLQ Proj"}, headers=auth_headers)
    proj_id = res_proj.json()["id"]

    # Retry Policy with max_retries = 1
    policy_res = await client.post("/retry-policies", json={"strategy": "fixed", "max_retries": 1, "delay": 1})
    policy_id = policy_res.json()["id"]

    res_queue = await client.post("/queues", json={
        "project_id": proj_id,
        "name": "dlq-queue",
        "priority": 1,
        "concurrency_limit": 5,
        "retry_policy_id": policy_id
    }, headers=auth_headers)
    queue_id = res_queue.json()["id"]

    # Enqueue a failing task
    job_res = await client.post("/jobs", json={
        "queue_id": queue_id,
        "payload": {"task_name": "test_fail"},
        "priority": 1
    })
    job_id = job_res.json()["id"]

    from backend.tests.conftest import TestingSessionLocal
    worker = WorkerService(worker_id="test-worker-2", max_concurrent_jobs=5, session_maker=TestingSessionLocal)
    await worker.register_worker()

    # --- ATTEMPT 1 (Fails, schedules retry) ---
    claimed_1 = await worker.claim_next_job()
    assert claimed_1 is not None
    job_id_1, exec_id_1 = claimed_1
    await worker.run_job(job_id_1, exec_id_1)

    db_session.expire_all()
    job_after_1 = (await db_session.execute(select(Job).filter(Job.id == job_id))).scalars().first()
    assert job_after_1.status == "QUEUED" # Put back in queue
    assert job_after_1.retry_count == 1

    # --- ATTEMPT 2 (Fails again, exhausts max_retries, moves to DLQ) ---
    # Fast forward run_at to allow claiming immediately
    job_after_1.run_at = datetime.datetime.utcnow() - datetime.timedelta(seconds=1)
    await db_session.commit()

    claimed_2 = await worker.claim_next_job()
    assert claimed_2 is not None
    job_id_2, exec_id_2 = claimed_2
    await worker.run_job(job_id_2, exec_id_2)

    db_session.expire_all()
    job_after_2 = (await db_session.execute(select(Job).filter(Job.id == job_id))).scalars().first()
    assert job_after_2.status == "FAILED" # Completely failed

    # Verify DLQ entry exists
    dlq_res = (await db_session.execute(select(DeadLetterQueue).filter(DeadLetterQueue.job_id == job_id))).scalars().first()
    assert dlq_res is not None
    assert "Deliberate task failure" in dlq_res.reason


@pytest.mark.asyncio
async def test_worker_concurrency_claiming(client: AsyncClient, db_session: AsyncSession):
    # Setup test queue
    await client.post("/register", json={"name": "Conc Admin", "email": "conc@test.com", "password": "PassWord456!"})
    login_res = await client.post("/login", data={"username": "conc@test.com", "password": "PassWord456!"})
    token = login_res.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    res_org = await client.post("/organizations", json={"name": "Conc Org"}, headers=auth_headers)
    org_id = res_org.json()["id"]
    res_proj = await client.post("/projects", json={"organization_id": org_id, "name": "Conc Proj"}, headers=auth_headers)
    proj_id = res_proj.json()["id"]

    res_queue = await client.post("/queues", json={
        "project_id": proj_id,
        "name": "conc-queue",
        "priority": 1,
        "concurrency_limit": 2, # Concurrency limit is 2
    }, headers=auth_headers)
    queue_id = res_queue.json()["id"]

    # Enqueue 4 jobs
    for i in range(4):
        await client.post("/jobs", json={
            "queue_id": queue_id,
            "payload": {"task_name": "send_email", "email": f"worker{i}@test.com"},
            "priority": 5
        })

    from backend.tests.conftest import TestingSessionLocal
    worker_a = WorkerService(worker_id="worker-a", max_concurrent_jobs=5, session_maker=TestingSessionLocal)
    worker_b = WorkerService(worker_id="worker-b", max_concurrent_jobs=5, session_maker=TestingSessionLocal)
    await worker_a.register_worker()
    await worker_b.register_worker()

    # Worker A claims one job
    claimed_a = await worker_a.claim_next_job()
    assert claimed_a is not None

    # Worker B claims one job
    claimed_b = await worker_b.claim_next_job()
    assert claimed_b is not None
    assert claimed_a[0] != claimed_b[0] # Different jobs claimed!

    # Worker A attempts to claim a 3rd job
    # Concurrency limit of the queue is 2, and we have 2 jobs active (RUNNING) in the queue.
    # Therefore, no more jobs from this queue should be claimable!
    claimed_c = await worker_a.claim_next_job()
    assert claimed_c is None # Concurrency limit blocked claiming!
    
    # Finish one job
    await worker_a.run_job(claimed_a[0], claimed_a[1])
    
    # Concurrency count drops to 1, worker can now claim another job!
    claimed_d = await worker_a.claim_next_job()
    assert claimed_d is not None


@pytest.mark.asyncio
async def test_worker_heartbeats_and_orphan_recovery(client: AsyncClient, db_session: AsyncSession):
    # Setup test queue & jobs
    await client.post("/register", json={"name": "Orphan Admin", "email": "orphan@test.com", "password": "PassWord456!"})
    login_res = await client.post("/login", data={"username": "orphan@test.com", "password": "PassWord456!"})
    token = login_res.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    res_org = await client.post("/organizations", json={"name": "Orphan Org"}, headers=auth_headers)
    org_id = res_org.json()["id"]
    res_proj = await client.post("/projects", json={"organization_id": org_id, "name": "Orphan Proj"}, headers=auth_headers)
    proj_id = res_proj.json()["id"]

    # Create a retry policy
    policy_res = await client.post("/retry-policies", json={"strategy": "fixed", "max_retries": 3, "delay": 2})
    policy_id = policy_res.json()["id"]

    res_queue = await client.post("/queues", json={
        "project_id": proj_id,
        "name": "orphan-queue",
        "priority": 1,
        "concurrency_limit": 5,
        "retry_policy_id": policy_id
    }, headers=auth_headers)
    queue_id = res_queue.json()["id"]

    job_res = await client.post("/jobs", json={
        "queue_id": queue_id,
        "payload": {"task_name": "send_email"},
        "priority": 5
    })
    job_id = job_res.json()["id"]

    # Register worker
    from backend.tests.conftest import TestingSessionLocal
    worker = WorkerService(worker_id="crashed-worker", max_concurrent_jobs=5, session_maker=TestingSessionLocal)
    await worker.register_worker()
    
    # Claim job
    claimed = await worker.claim_next_job()
    assert claimed is not None

    # Simulate worker crash: update worker in DB directly to make its last_seen 30s ago
    db_session.expire_all()
    worker_db = (await db_session.execute(select(Worker).filter(Worker.id == "crashed-worker"))).scalars().first()
    worker_db.last_seen = datetime.datetime.utcnow() - datetime.timedelta(seconds=30)
    await db_session.commit()

    # Verify job is currently RUNNING
    job_db = (await db_session.execute(select(Job).filter(Job.id == job_id))).scalars().first()
    assert job_db.status == "RUNNING"

    # Start BackgroundSchedulerService and run orphan recovery
    scheduler = BackgroundSchedulerService(session_maker=TestingSessionLocal)
    await scheduler.recover_orphans()

    # Verify worker status changed to DEAD
    db_session.expire_all()
    worker_after = (await db_session.execute(select(Worker).filter(Worker.id == "crashed-worker"))).scalars().first()
    assert worker_after.status == "DEAD"

    # Verify job has been rescheduled back to QUEUED
    job_after = (await db_session.execute(select(Job).filter(Job.id == job_id))).scalars().first()
    assert job_after.status == "QUEUED"
    assert job_after.worker_id is None
    assert job_after.retry_count == 1
