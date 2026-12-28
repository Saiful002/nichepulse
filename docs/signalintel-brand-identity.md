# SignalIntel — Brand Identity & Technical Naming Guidelines

## 1. Official Brand Identity

- **Official Brand Name:** SignalIntel
- **Tagline:** *"Turn Market Signals Into Business Intelligence."*
- **Product Category:** AI-Powered Business Intelligence SaaS
- **Short Description:** SignalIntel helps businesses discover competitors, understand market movements, analyze competitive intelligence, and identify growth opportunities through AI-powered research.
- **Brand Positioning:** Professional, intelligent, data-driven, reliable, modern, and enterprise-ready.
- **Historical Traceability:** Previously branded as NichePulse.

---

## 2. Visual & Logo Usage

- **Primary Mark:** Geometric radar/signal emblem (`apps/web/components/BrandMark.jsx` and `apps/web/public/favicon.svg`), featuring concentric signal rings and a precision radar vector in teal (`#0f766e`) with an active signal accent (`#5eead4`).
- **Wordmark:** `SignalIntel` in clean semibold sans-serif typography, paired with the radar mark in top navigation, auth shells, and dashboard sidebars.
- **Accessibility:** Brand marks inside links use `aria-hidden="true"` with descriptive link labels (`aria-label="SignalIntel Home"`).
- **Browser Metadata:** Default title `SignalIntel — AI-Powered Business Intelligence`, PWA short name `SignalIntel`, theme color `#0f766e`.

---

## 3. Technical Naming Conventions

| Surface | Official Identifier |
| --- | --- |
| **Display / Product Name** | `SignalIntel` |
| **GitHub Repository** | `signalintel` |
| **Backend Package (`pyproject.toml`)** | `signalintel-api` |
| **Frontend Package (`package.json`)** | `signalintel-web` |
| **Docker Compose Project** | `signalintel` |
| **Docker Containers** | `signalintel-api`, `signalintel-worker`, `signalintel-web`, `signalintel-postgres`, `signalintel-redis`, `signalintel-mailpit` |
| **Docker Network** | `signalintel_net` |
| **JWT Issuer / Audience** | `signalintel` / `signalintel-web` |
| **Redis Queue Keys** | `signalintel:discovery:queue`, `signalintel:discovery:processing` |
| **Crawler User-Agent** | `SignalIntelBot/1.0` |
| **Existing Live DB / Roles (Preserved)** | Database `nichepulse`, roles `nichepulse_user` & `nichepulse_app`, persistent volumes `nichepulse_nichepulse_postgres_data` & `nichepulse_nichepulse_redis_data` (preserved to guarantee zero data loss and immutable historical migrations). |
