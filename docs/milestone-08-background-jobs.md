# Milestone 08 — Background Job Architecture Migration (`M08.08`)

> **Status:** Implemented and unit-tested (`job_dispatcher_service.py` + `internal_jobs.py`); live QStash provisioning `Requires external configuration`.

---

## 1. Old vs. New Architecture Comparison

| Aspect | Local / Docker (M03E–M07) | Production on Vercel (M08) |
|---|---|---|
| **Worker Process** | Long-running Docker containers (`discovery_worker`, `collection_worker`, `intelligence_worker`, `report_worker`) | **Zero persistent workers inside Vercel Functions** — bounded HTTP execution via `/api/v1/internal/jobs/execute` |
| **Celery Status** | **Not used** (SignalIntel already used lightweight Redis-list Python workers) | No Celery needed; business logic remains in reusable service modules |
| **Queue Transport** | `JOB_DISPATCH_MODE=redis` (Redis `RPUSH`/`BLPOP`) | `JOB_DISPATCH_MODE=qstash` (Upstash QStash durable HTTP queue with retries, backoff, deduplication ID, and dead-letter queue) |
| **State Persistence** | PostgreSQL job tables (`competitor_discovery_jobs`, `collection_jobs`, `intelligence_runs`, `reports`, `webhook_events`) | Same authoritative PostgreSQL tables; zero reliance on process memory |
| **Long-Running Jobs (>60s)** | Single container loop | Split into bounded per-competitor / per-section QStash tasks, or optional external worker container pointing to the same Neon PostgreSQL + Upstash Redis |

---

## 2. Durable Job Processing Flow

```mermaid
flowchart LR
  API["FastAPI Request (Vercel Function)"] -->|"1. Persist queued job"| PG[("PostgreSQL Job Table")]
  API -->|"2. dispatch_job(mode=qstash)"| QStash["Upstash QStash Durable Queue"]
  QStash -->|"3. Signed HTTP POST + X-Internal-Job-Secret"| Exec["/api/v1/internal/jobs/execute"]
  Exec -->|"4. Run reusable service + update state"| PG
  QStash -->|"Max retries exceeded"| DLQ["QStash Dead-Letter Queue + Alert"]
```

---

## 3. Rollback & Hybrid Capability
Because [job_dispatcher_service.py](file:///D:/nichepulse/apps/api/app/services/job_dispatcher_service.py) switches cleanly via `JOB_DISPATCH_MODE` (`redis` | `qstash` | `inline`), SignalIntel preserves 100% rollback compatibility with Docker/external workers without duplicating any business logic.
