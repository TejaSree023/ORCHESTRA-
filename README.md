# ORCHESTRA - Distributed Job Scheduler & Monitoring Platform

ORCHESTRA is a production-grade, distributed job scheduler and queue manager built with **FastAPI**, **React (Vite + Tailwind CSS)**, and **PostgreSQL**. 

It is designed to demonstrate key patterns of robust distributed systems (similar to RabbitMQ, Celery, and AWS SQS) such as atomic job claiming, queue-level concurrency limits, exponential backoff retries, dead-letter routing, worker heartbeats, and automatic crashed-worker recovery.

---

## 🎨 System Architecture Overview

Below is the C4 Level 2 Container Model showing the logical boundaries and communication protocols between the client dashboard, APIs, worker daemons, and PostgreSQL database:

![Orchestra End-to-End Systems Architecture](orchestra_architecture.png)

### Core Architectural Strategy
Rather than introducing external message brokers (like RabbitMQ or Redis/Celery) which require dedicated hosting, complex monitoring, and state synchronization, **ORCHESTRA uses PostgreSQL as a single source of truth**. Transactions manage all state updates atomically, and indexes keep read-write queries extremely fast.

---

## ⚡ Key System Features

1. **Atomic Job Claiming (`SKIP LOCKED`)**: Multiple worker nodes poll the database simultaneously. By utilizing `FOR UPDATE SKIP LOCKED`, workers lock matched job rows. Other workers executing the query will skip those locked rows and immediately select the next available ones, preventing duplicate executions.
2. **Queue-Level Concurrency Limits**: Workers enforce concurrency limits atomically in the database claim query. The database joins the `queues` table with a subquery counting running/claimed jobs, skipping queues that have reached their limit.
3. **Queue Pause/Resume Lifecycle**: Pause and resume queues via the UI or REST API. Pausing a queue updates a `paused` column, causing workers to bypass claiming any new jobs from that queue instantly.
4. **Fault-Tolerant Retry Policies**: Supports three backoff strategies:
   * **Fixed**: Wait $delay$ seconds.
   * **Linear**: Wait $delay \times retry\_count$ seconds.
   * **Exponential**: Wait $delay \times multiplier^{(retry\_count - 1)}$ seconds.
5. **Worker Heartbeats & Crash Recovery (Orphan Rescue)**:
   * **Heartbeats**: Active workers ping the database every 5 seconds, updating their `last_seen` timestamp.
   * **Orphan Rescue**: A background scheduler service runs every 10 seconds. It identifies workers where `last_seen < now - 20s`, marks them as `DEAD`, and recovers all of their active running jobs back to the active queue (respecting retry policy counts) or routes them to the Dead Letter Queue (DLQ).
6. **Interactive Web Dashboard**: React dashboard utilizing Tailwind CSS, Lucide icons, and Recharts area graphs to visualize metrics like total enqueued jobs, active workers, system resource utilization, and throughput (successes/failures per minute).

---

## 🛠️ Technology Stack

| Layer | Component | Description |
| :--- | :--- | :--- |
| **Frontend** | React 19 / Vite | Dynamic Single Page Application (SPA) dashboard. |
| | Tailwind CSS | Sleek branding directives and glassmorphism styling. |
| | Recharts | Live SVG throughput charts. |
| | React Query | Real-time auto-refetching cache layer (updates every 3s). |
| **Backend** | FastAPI | Asynchronous REST API host with Pydantic schemas. |
| | PyJWT & bcrypt | Secure user authorization and password hashing. |
| | SQLAlchemy | Asynchronous engine and declarative mapping layers. |
| | python-asyncio | Event-loop executor for workers and scheduler engines. |
| **Database** | PostgreSQL 15+ | Single source of truth database. |
| **Scheduler**| APScheduler / croniter| Background cron scheduling and heartbeat auditing. |

---

## 📁 Project Directory Structure

```text
distributed-job-scheduler/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── endpoints.py         # REST API routes (Auth, Org, Proj, Queue, Job, Worker, Stats)
│   │   ├── auth/
│   │   │   └── auth.py              # JWT tokens & bcrypt password hashing
│   │   ├── models.py                # SQLAlchemy ORM models & Indexes
│   │   ├── schemas/
│   │   │   └── schemas.py           # Pydantic validation schemas
│   │   ├── retry/
│   │   │   └── retry_service.py     # Retry calculations (Fixed, Linear, Exponential)
│   │   ├── workers/
│   │   │   ├── tasks.py             # Custom Python tasks & Webhook HTTP executor
│   │   │   └── worker_manager.py    # Async worker polling & heartbeat loops
│   │   ├── scheduler/
│   │   │   └── scheduler_manager.py # Background dead-worker recovery service
│   │   ├── database.py              # Async engine and settings config
│   │   └── main.py                  # FastAPI entry point & startup hooks
│   ├── tests/
│   │   ├── conftest.py              # Pytest transactional sandbox config
│   │   └── test_scheduler.py        # Integration & unit test suites
│   ├── requirements.txt             # Python packages lists
│   └── .env                         # Server environment variables
├── frontend/
│   ├── src/
│   │   ├── App.jsx                  # React dashboard, auth context & view routers
│   │   ├── index.css                # Custom CSS tokens & Tailwind directives
│   │   └── main.jsx                 # Vite mounting script
│   ├── tailwind.config.js           # Tailwind branding configurations
│   ├── package.json                 # Node packages
│   └── index.html                   # HTML template
├── README.md                        # Project documentation (this file)
├── orchestra_architecture.png       # Systems architecture diagram
└── dashboard_screenshot.png         # Live UI dashboard screenshot
```

---

## 🚀 Installation & Local Setup

### Prerequisites
* Python 3.10+
* Node.js v18+
* PostgreSQL 15+

---

### 1. Database Creation
Create the required PostgreSQL databases on your local server:
```sql
CREATE DATABASE distributed_jobs;
CREATE DATABASE distributed_jobs_test;
```

---

### 2. Backend Server Setup
1. Navigate to the `backend` directory:
   ```bash
   cd backend
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure the `.env` file (refer to the **Environment Variables** section below).
4. Launch the FastAPI server:
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

---

### 3. Worker Daemon Startup
Open a new terminal tab and start one or more worker daemons to process enqueued jobs:
```bash
cd backend
python -m app.workers.worker_manager
```
*Tip: You can run this command in multiple tabs to simulate a cluster of worker nodes.*

---

### 4. Frontend Dashboard Setup
1. Navigate to the `frontend` directory:
   ```bash
   cd frontend
   ```
2. Install Node packages:
   ```bash
   npm install
   ```
3. Launch the Vite development server:
   ```bash
   npm run dev
   ```
4. Open your browser and navigate to **[http://localhost:5173](http://localhost:5173)**.

---

## 🔒 Environment Variables

Create a `.env` file in the `backend` directory with the following configuration:

```env
# Database connection URL
DATABASE_URL=postgresql+asyncpg://<postgres_username>:<postgres_password>@localhost:5432/distributed_jobs

# JWT Secret Key and Algorithms for User Auth
JWT_SECRET=your_jwt_secret_key_here
JWT_ALGORITHM=HS256
```

---

## 🧪 Running Automated Tests

To execute the test suite (Auth, Queue CRUD, Concurrency Claiming, Retries, and Orphan Recovery):
```bash
python -m pytest backend/tests/test_scheduler.py -vv
```
*All integration tests run in isolated transactions against the `distributed_jobs_test` database, leaving your main database clean.*

---

## 📖 API Documentation

FastAPI automatically generates interactive Swagger/OpenAPI documentation. You can access it locally at:
* **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Redoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🖼️ Live Verification Screenshot

Below is a screenshot of the ORCHESTRA dashboard displaying live throughput charts, resource consumption indicators, and execution counters:

![Dashboard Screenshot](dashboard_screenshot.png)

---

## 🚀 Future Improvements

* **Distributed Lock Manager**: Implement Redis-based `Redlock` or PostgreSQL advisory locks for recovery scheduler loops to ensure only one instance performs recovery audits in clustered server environments.
* **Cache Layer**: Introduce Redis cache layers to offload high-frequency worker heartbeat writes from the main database tables.
* **DAG Scheduling**: Support advanced batch workflows with task dependencies (Direct Acyclic Graph execution).
* **Alert Notifications**: Integrate email/Slack alerts when tasks are routed to the Dead Letter Queue.
