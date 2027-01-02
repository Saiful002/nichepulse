# Milestone 08 — File & Report Storage (`M08.11`)

> **Status:** Implemented and unit-tested (`VercelBlobReportStorage` + `LocalReportStorage`); live Vercel Blob token `Requires external configuration`.

---

## 1. Storage Architecture
Vercel Functions have an ephemeral filesystem, so persistent PDF reports must use managed object storage in production.

```mermaid
flowchart LR
  Gen["ReportLab PDF Renderer"] -->|"save_bytes()"| Blob["Vercel Blob (Private Store, reports/org_{hex}/...)"]
  User["Authenticated Workspace Member"] -->|"GET /api/v1/reports/{id}/download"| API["FastAPI (Auth + Tenant RLS + HMAC Token Check)"]
  API -->|"read_bytes() with BLOB_READ_WRITE_TOKEN"| Blob
  API -->|"Stream application/pdf (Cache-Control: no-store)"| User
```

---

## 2. Implemented Security Controls (`apps/api/app/services/report_storage_service.py`)
- **Production Guard:** `Settings.validate_production_security()` refuses to boot in `APP_ENV=production` on Vercel (`VERCEL=1`) if `OBJECT_STORAGE_PROVIDER=local`.
- **Private Access:** Reports are streamed through authenticated FastAPI endpoints using short-lived HMAC-SHA256 signed download tokens bound to `(organization_id, report_id, exp)` — never exposed as permanent public URLs.
- **Validation:**
  - Allowed extensions strictly limited to `pdf`, `html`, `json` (`_ALLOWED_MIME`).
  - Maximum size enforced (`REPORT_MAX_PDF_SIZE_MB=25`).
  - Path traversal (`..`, leading `/`, disallowed characters) blocked via `_validate_storage_key()`.
  - Filename sanitization via `sanitize_filename()`.
