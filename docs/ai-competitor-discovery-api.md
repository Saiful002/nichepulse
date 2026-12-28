# AI Competitor Discovery API Reference (M03E.73)

All tenant-scoped endpoints require authenticated session cookies (`np_access_token`), the `X-Organization-ID` header, and `X-CSRF-Token` on state-changing `POST` requests.

---

## 1. Endpoints Overview

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/competitors/discovery/availability` | `competitors.read` | Returns workspace total/AI capacity, profile readiness, active job status, and blocking reasons. |
| `POST` | `/api/v1/competitors/discovery/jobs` | `competitors.create` | Queues an asynchronous AI competitor discovery job (`HTTP 202 Accepted`). Supports `idempotency_key`. |
| `GET` | `/api/v1/competitors/discovery/jobs` | `competitors.read` | Lists workspace discovery history with pagination (`page`, `page_size`), `status`, and `market_id` filters. |
| `GET` | `/api/v1/competitors/discovery/jobs/{job_id}` | `competitors.read` | Returns live job status, current stage, progress percentage, and candidate counters. |
| `GET` | `/api/v1/competitors/discovery/jobs/{job_id}/results` | `competitors.read` | Returns business analysis summary, selected market, added competitors, skipped candidates, and evidence. |
| `POST` | `/api/v1/competitors/discovery/jobs/{job_id}/cancel` | `competitors.create` | Cancels a `queued` or `running` job before final competitor persistence begins. |
| `GET` | `/api/v1/competitors/{competitor_id}/discovery-details` | `competitors.read` | Returns addition method, 6-dimension relevance breakdown, supporting source evidence, and discovery timestamp. |
| `GET` | `/api/v1/admin/discovery/gemini-diagnostics` | `global_sources.manage` (`super_admin`) | Reports Gemini API key, model, SDK, and search-grounding readiness (`?live_probe=true` optional). |

---

## 2. Extended Competitor List Endpoint

`GET /api/v1/competitors` now supports:
- `addition_method`: `manual` | `ai_discovery`
- `min_relevance_score`: `0`–`100`
- Returns full capacity breakdown under `limits` (`max_active_competitors`, `max_auto_competitors`, `active_total_competitors`, `active_manual_competitors`, `active_auto_competitors`, `available_total_slots`, `available_auto_slots`).

`PATCH /api/v1/competitors/{competitor_id}` forbids `addition_method` (`extra="forbid"`, HTTP 422), keeping origin immutable.

---

## 3. Example Requests & Responses

### Check Availability
```http
GET /api/v1/competitors/discovery/availability
X-Organization-ID: <org_uuid>
```
```json
{
  "success": true,
  "enabled": true,
  "max_total_competitors": 10,
  "max_auto_competitors": 5,
  "active_total_competitors": 3,
  "active_manual_competitors": 3,
  "active_auto_competitors": 0,
  "available_total_slots": 7,
  "available_auto_slots": 5,
  "business_profile_ready": true,
  "discovery_job_running": false,
  "active_job_id": null,
  "can_start_discovery": true,
  "blocking_reasons": []
}
```

### Start Discovery Job
```http
POST /api/v1/competitors/discovery/jobs
X-Organization-ID: <org_uuid>
X-CSRF-Token: <csrf_token>
Content-Type: application/json

{
  "organization_market_id": "<market_uuid>",
  "requested_competitor_count": 5,
  "idempotency_key": "workspace-run-2026-12-28"
}
```
Response (`202 Accepted`):
```json
{
  "success": true,
  "job_id": "<job_uuid>",
  "status": "queued",
  "requested_competitor_count": 5,
  "effective_competitor_limit": 5
}
```

---

## 4. Error Codes
- `400 Bad Request`: Missing business profile/website/market, zero remaining automatic slots, daily job limit or cooldown reached, invalid job state transition.
- `403 Forbidden`: Missing `competitors.create` / `competitors.read` permission or CSRF validation failure.
- `404 Not Found`: Job or competitor does not exist in the authenticated workspace (cross-tenant isolated).
- `409 Conflict`: Another discovery job is already `queued` or `running` in the workspace, or cancellation attempted during final persistence.
- `422 Unprocessable Entity`: Invalid request schema or attempted mass assignment of immutable fields (`addition_method`).
