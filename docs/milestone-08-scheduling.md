# Milestone 08 — Vercel Schedules & Automation (`M08.09`)

> **Status:** Implemented and verified locally (`GET/POST /api/v1/internal/schedules/tick` + `apps/api/vercel.json` crons).

---

## 1. Scheduled Collection & Automation Architecture

```mermaid
flowchart TD
  Cron["Vercel Cron (*/15 * * * * UTC)"] -->|"Authorization: Bearer CRON_SECRET"| Tick["GET /api/v1/internal/schedules/tick?scope=all"]
  Tick --> Lock["Redis NX+EX Lock (15m dedupe bucket)"]
  Lock --> Coll["Competitor Collection Dispatch"]
  Lock --> NewsLM["NewsLM 15-Min Bounded Collection (Bangladesh + International, recent & past)"]
  Lock --> Rep["Weekly / Monthly Report Schedule Check"]
  Lock --> Bill["Billing Trial Expiration & Reconciliation"]
```

---

## 2. Preserved NewsLM 15-Minute Configuration
- **Coverage:** `Bangladesh` and `International`
- **Cadence:** Every `15 minutes` (`*/15 * * * *` in [apps/api/vercel.json](file:///D:/nichepulse/apps/api/vercel.json))
- **Historical Coverage:** Recent and past observations preserved without destructive overwrites.
- **Bounded Execution:** The cron tick never runs unbounded scraping inside a single HTTP call; it acquires a 15-minute Redis deduplication lock (`schedule_tick:{scope}:{bucket}`) and dispatches bounded jobs.

---

## 3. Security & Timezone Discipline
- Internal schedules run strictly in **UTC**; user-facing report schedules convert using `zoneinfo` (`tzdata`) per workspace timezone.
- Unauthenticated calls to `/api/v1/internal/schedules/tick` return `401 Unauthorized` (or `403 Forbidden` if `CRON_SECRET` is unset).
- **Vercel Plan Note:** Vercel Hobby plans limit Cron frequency to once per day; **Vercel Pro** (or **Upstash QStash Schedules**) is required for 15-minute intervals (`*/15 * * * *`).
