# SignalIntel — Milestone 03 API Reference

All endpoints are mounted under `/api/v1` and documented live in Swagger UI at `http://localhost:8000/docs`.
- **Tenant-scoped endpoints** require an authenticated verified session cookie, `X-Organization-ID` header, and `X-CSRF-Token` header on mutations.
- **Platform Admin endpoints (`/api/v1/admin/*`)** require `platform_role == "super_admin"` (`PlatformPermission`).

## 1. Global Reference Read Endpoints
- `GET /api/v1/industries`, `GET /api/v1/industries/tree`, `GET /api/v1/industries/{industry_id}`
- `GET /api/v1/brands`, `GET /api/v1/brands/search`, `GET /api/v1/brands/{brand_id}`
- `GET /api/v1/data-sources`, `GET /api/v1/data-sources/{data_source_id}`
- `GET /api/v1/intelligence-categories`

## 2. Business Profile, Own Brands & Markets (Tenant-Scoped)
- `GET /api/v1/business-profile`, `PUT /api/v1/business-profile`, `GET /api/v1/business-profile/completeness`
- `GET /api/v1/organization-brands`, `POST /api/v1/organization-brands`, `PATCH /api/v1/organization-brands/{id}`, `POST /api/v1/organization-brands/{id}/set-primary`, `POST /api/v1/organization-brands/{id}/archive`
- `GET /api/v1/markets`, `POST /api/v1/markets`, `PATCH /api/v1/markets/{id}`, `POST /api/v1/markets/{id}/set-primary`, `POST /api/v1/markets/{id}/archive`

## 3. Competitors & Per-Competitor Monitoring (Tenant-Scoped)
- `GET /api/v1/competitors` (search, `competitor_type`, `priority`, `market_id`, `tracking_status`, pagination)
- `POST /api/v1/competitors`, `GET /api/v1/competitors/{id}`, `PATCH /api/v1/competitors/{id}`
- `POST /api/v1/competitors/{id}/pause`, `/resume`, `/archive`, `/restore`
- `GET /api/v1/competitors/{id}/monitoring`, `PUT /api/v1/competitors/{id}/monitoring`, `DELETE /api/v1/competitors/{id}/monitoring`

## 4. Source Subscriptions, Review Requests, Monitoring & Onboarding (Tenant-Scoped)
- `GET /api/v1/source-subscriptions`, `POST /api/v1/source-subscriptions`, `PATCH /api/v1/source-subscriptions/{id}`, `DELETE /api/v1/source-subscriptions/{id}`, `GET /api/v1/source-subscriptions/{id}/eligibility`
- `GET /api/v1/review-requests`, `POST /api/v1/review-requests`, `GET /api/v1/review-requests/{id}`, `POST /api/v1/review-requests/{id}/cancel`
- `GET /api/v1/monitoring/preferences`, `PUT /api/v1/monitoring/preferences`, `GET /api/v1/monitoring/readiness`
- `GET /api/v1/onboarding/status`, `PUT /api/v1/onboarding/steps/{step}`, `POST /api/v1/onboarding/complete`

## 5. Platform Administration (`/api/v1/admin/*`)
- `GET /POST /api/v1/admin/industries`, `PATCH /api/v1/admin/industries/{id}`, `POST /api/v1/admin/industries/{id}/archive`
- `GET /POST /api/v1/admin/brands`, `PATCH /api/v1/admin/brands/{id}`, `POST /api/v1/admin/brands/{id}/merge-preview`, `POST /api/v1/admin/brands/{id}/merge`
- `GET /POST /api/v1/admin/data-sources`, `PATCH /api/v1/admin/data-sources/{id}`, `POST /api/v1/admin/data-sources/{id}/policies`
- `GET /api/v1/admin/review-requests`, `POST /api/v1/admin/review-requests/{id}/approve`, `POST /api/v1/admin/review-requests/{id}/reject`
