# SignalIntel — Milestone 04 Data Collection API Reference (M04.79)

All endpoints require authenticated session cookies (`np_access_token`), `X-Organization-ID`, and `X-CSRF-Token` on `POST`/`PATCH`/`DELETE` requests.

## 1. Source Management (M04.43)
- `GET /api/v1/collection/sources` (`sources.read`) — Lists workspace collection sources with approval, policy eligibility, last/failed collection, and next scheduled timestamp.
- `POST /api/v1/collection/sources` (`sources.configure`) — Links an already-approved global `DataSource` or submits a governance `ReviewRequest` (`pending_review`). Never auto-approves unknown URLs.
- `GET /api/v1/collection/sources/{source_id}` (`sources.read`) — Source detail.
- `PATCH /api/v1/collection/sources/{source_id}` (`sources.configure`) — Pause/resume (`is_enabled`) or change `desired_frequency` (`daily` | `weekly` | `manual`).
- `DELETE /api/v1/collection/sources/{source_id}` (`sources.configure`) — Safely revokes subscription (`configuration_status="revoked"`).

## 2. Collection Jobs (M04.44 – M04.45)
- `POST /api/v1/collection/jobs` (`sources.configure`) — Validates governance & triggers manual collection (`HTTP 202 Accepted`).
- `GET /api/v1/collection/jobs` (`sources.read`) — Paginated job history (`competitor_id`, `status`, `page`, `page_size`).
- `GET /api/v1/collection/jobs/{job_id}` (`sources.read`) — Live stage progress, page/observation/change counters, and safe error details.
- `POST /api/v1/collection/jobs/{job_id}/cancel` (`sources.configure`) — Cancels a `queued` or `running` job safely.

## 3. Products & Price History (M04.46 – M04.47)
- `GET /api/v1/collection/products` (`competitors.read`) — Lists all normalized products & services across workspace competitors.
- `GET /api/v1/collection/competitors/{competitor_id}/products` (`competitors.read`) — Lists products/services for a specific competitor.
- `GET /api/v1/collection/products/{product_id}` (`competitors.read`) — Normalized product detail + `variants`.
- `GET /api/v1/collection/products/{product_id}/history` (`competitors.read`) — Historical `product_snapshots`.
- `GET /api/v1/collection/products/{product_id}/prices` & `/price-history` (`competitors.read`) — Currency-separated `price_snapshots` with `latest_observed_price`, `previous_observed_price`, `lowest_observed_price`, `highest_observed_price`, `latest_change_percentage`, and explicit observation-period coverage note.

## 4. Change Intelligence Feed & Analytics (M04.48 – M04.49)
- `GET /api/v1/collection/changes` (`intelligence.read`) — Filterable chronological change feed (`competitor_id`, `event_type`, `product_id`, `verification_status`, pagination) with embedded Gemini interpretation when available.
- `GET /api/v1/collection/changes/{change_id}` (`intelligence.read`) — Single change event detail + evidence & Gemini interpretation.
- `GET /api/v1/collection/analytics/overview` & `/analytics/competitors/{competitor_id}` (`intelligence.read`) — Real workspace/competitor collection metrics & data quality counts.
