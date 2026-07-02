workspace "ORCHESTRA - Distributed Job Scheduler" {

    model {

        user = person "User (Developer/Operator)" "Uses the job scheduling platform to provision queues, enqueue jobs, monitor workers, and audit executions."

        scheduler = softwareSystem "ORCHESTRA" "Production-grade, distributed job scheduler and monitoring platform." {

            # 1. Frontend Container
            frontend = container "React Dashboard" "Web dashboard for monitoring jobs, queues, workers and metrics." "React, Tailwind CSS, Recharts, React Query" {
                user -> this "Manages queues, enqueues jobs, inspects timelines, and monitors daemon nodes."
            }

            # 2. FastAPI Backend
            backend = container "FastAPI Backend" "Provides secure REST APIs for authentication, queue provisioning, job dispatching, and system telemetry." "FastAPI, Pydantic, PyJWT, bcrypt" {
                authService = component "Auth Service" "Handles user registration, login, and password hashing." "PyJWT, bcrypt"
                apiEndpoints = component "API Endpoints" "Exposes REST endpoints for managing queues, scheduling jobs, and checking worker metrics." "FastAPI, Pydantic"
                dbClient = component "DB Client" "Manages database connections and asynchronous sessions." "SQLAlchemy AsyncSession"

                frontend -> apiEndpoints "Makes API requests (HTTPS / JWT Auth)"
                frontend -> authService "Submits credentials for JWT tokens"
                authService -> dbClient "Queries and updates User accounts"
                apiEndpoints -> dbClient "Queries/Creates queues, jobs, and worker configurations"
            }

            # 3. Worker Process
            worker = container "Worker Service" "Asynchronous worker daemon that polls queues, claims jobs atomically, executes them, and writes logs." "Python asyncio, httpx, croniter" {
                poller = component "Job Poller" "Polls active queues and claims eligible jobs using FOR UPDATE SKIP LOCKED." "Python asyncio"
                executor = component "Task Executor" "Executes registered Python tasks or triggers external HTTP webhooks." "Python asyncio, httpx"
                heartbeatDaemon = component "Heartbeat Daemon" "Regularly updates worker status and job counts in the database." "Python asyncio"

                poller -> executor "Delegates claimed jobs to"
            }

            # 4. Background Scheduler
            schedulerService = container "Scheduler Service" "Monitors worker daemon health, performs crashed-worker orphan recovery, and triggers scheduled tasks." "APScheduler, python-asyncio" {
                recoveryTask = component "Orphan Recovery Manager" "Scans heartbeats, marks stale workers as DEAD, and schedules job retries." "python-asyncio"
                cronScheduler = component "Cron Scheduler" "Reschedules and triggers recurring jobs based on cron expressions." "croniter"
            }

            # 5. Database Container
            database = container "PostgreSQL Database" "Stores tables for Users, Organizations, Projects, Queues, Retry Policies, Jobs, Job Executions, Job Logs, Workers, Worker Heartbeats, and Dead Letter Queue (DLQ)." "PostgreSQL" {
                # Database connections from component variables
                dbClient -> this "Persists data models and executes API queries"
                poller -> this "Claims jobs atomically (SQL 'FOR UPDATE SKIP LOCKED')"
                executor -> this "Appends job execution logs and updates job state to COMPLETED/FAILED"
                heartbeatDaemon -> this "Inserts worker presence heartbeats"
                recoveryTask -> this "Audits last_seen timestamps, updates statuses, and moves failed jobs to DLQ"
                cronScheduler -> this "Queries and updates next scheduled run time"
            }
        }
    }

    views {

        container scheduler {
            include *
            autolayout lr
        }

        component backend {
            include *
            autolayout lr
        }

        component worker {
            include *
            autolayout lr
        }

        theme default
    }
}

