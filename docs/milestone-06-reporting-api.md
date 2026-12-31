# SignalIntel — Milestone 06: Reporting & Delivery REST API Reference

All endpoints require an authenticated session cookie, `X-Organization-ID` header, and `X-CSRF-Token` header on state-changing requests (except `GET /signed-download`, which validates a short-lived HMAC-SHA256 token bound to `organization_id` + `report_id`).

## Permissions
- Read/Preview/Download: `Permission.REPORTS_READ` (`owner`, `admin`, `reviewer`, `member`)
- Create/Regenerate/Archive/Schedules/Templates/Recipients/Retries: `Permission.REPORTS_MANAGE` (`owner`, `admin`, `reviewer`)

## Endpoints

| Method | Path | Permission | Status | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/reports` | `reports.read` | `200` | Paginated report archive with `report_type`, `status`, `search` filters |
| `POST` | `/api/v1/reports` | `reports.manage` | `202` | Create and asynchronously generate a new report |
| `GET` | `/api/v1/reports/{report_id}` | `reports.read` | `200` | Get report metadata |
| `DELETE` | `/api/v1/reports/{report_id}` | `reports.manage` | `200` | Archive a report respecting retention rules |
| `POST` | `/api/v1/reports/{report_id}/generate` | `reports.manage` | `202` | Queue generation for a draft/failed report |
| `POST` | `/api/v1/reports/{report_id}/regenerate` | `reports.manage` | `202` | Create a new report version while preserving previous versions |
| `GET` | `/api/v1/reports/{report_id}/versions` | `reports.read` | `200` | List all versions of a report |
| `GET` | `/api/v1/reports/{report_id}/preview` | `reports.read` | `200` | Return responsive SignalIntel HTML report preview |
| `GET` | `/api/v1/reports/{report_id}/download` | `reports.read` | `200` | Stream authenticated PDF download (`application/pdf`) |
| `GET` | `/api/v1/reports/{report_id}/signed-download` | HMAC Token | `200` | Stream PDF via short-lived expiring email link token |
| `GET` | `/api/v1/reports/jobs/{job_id}` | `reports.read` | `200` | Live generation job stage and progress percentage |
| `POST` | `/api/v1/reports/jobs/{job_id}/cancel` | `reports.manage` | `200` | Cancel a queued or running report job |
| `GET` | `/api/v1/reports/templates` | `reports.read` | `200` | List system + workspace custom templates |
| `POST` | `/api/v1/reports/templates` | `reports.manage` | `201` | Create a custom workspace template |
| `GET` | `/api/v1/reports/templates/{template_id}` | `reports.read` | `200` | Get template details |
| `PATCH` | `/api/v1/reports/templates/{template_id}` | `reports.manage` | `200` | Update custom template (increments `version`) |
| `DELETE` | `/api/v1/reports/templates/{template_id}` | `reports.manage` | `200` | Deactivate custom template |
| `GET` | `/api/v1/reports/schedules` | `reports.read` | `200` | List workspace schedules |
| `POST` | `/api/v1/reports/schedules` | `reports.manage` | `201` | Create weekly, monthly, custom, or one-time schedule |
| `GET` | `/api/v1/reports/schedules/{schedule_id}` | `reports.read` | `200` | Get schedule details |
| `PATCH` | `/api/v1/reports/schedules/{schedule_id}` | `reports.manage` | `200` | Update schedule configuration or timezone |
| `DELETE` | `/api/v1/reports/schedules/{schedule_id}` | `reports.manage` | `200` | Delete schedule |
| `POST` | `/api/v1/reports/schedules/{schedule_id}/pause` | `reports.manage` | `200` | Pause schedule |
| `POST` | `/api/v1/reports/schedules/{schedule_id}/resume` | `reports.manage` | `200` | Resume schedule and recompute `next_run_at` |
| `GET` | `/api/v1/reports/recipients` | `reports.read` | `200` | List workspace recipients |
| `POST` | `/api/v1/reports/recipients` | `reports.manage` | `201` | Add authorized recipient |
| `PATCH` | `/api/v1/reports/recipients/{recipient_id}` | `reports.manage` | `200` | Update recipient preferences or active/unsubscribe status |
| `DELETE` | `/api/v1/reports/recipients/{recipient_id}` | `reports.manage` | `200` | Remove recipient |
| `GET` | `/api/v1/reports/deliveries` | `reports.read` | `200` | List delivery history |
| `GET` | `/api/v1/reports/deliveries/{delivery_id}` | `reports.read` | `200` | Get single delivery record |
| `POST` | `/api/v1/reports/deliveries/{delivery_id}/retry` | `reports.manage` | `200` | Retry eligible failed delivery |
| `GET` | `/api/v1/reports/analytics/overview` | `reports.read` | `200` | Workspace reporting KPIs, plan entitlement & 30d usage |
| `GET` | `/api/v1/reports/analytics/delivery` | `reports.read` | `200` | Delivery status breakdown |
| `GET` | `/api/v1/reports/analytics/schedules` | `reports.read` | `200` | Schedule status breakdown |
