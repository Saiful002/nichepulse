# Milestone 08 — Frontend Vercel Deployment (`M08.03`)

> **Status:** Implemented and local production build verified (`35/35 routes`, `0` TypeScript files); live Vercel deployment `Requires external configuration` & owner approval.

---

## 1. Verified Local Build Baseline
- **Framework:** Next.js `15.1.0` (`next build` executed locally on Node `v26.13.1`, compiled in `6.6s`).
- **Routes:** `35/35` routes built cleanly (32 static prerendered + 3 dynamic SSR routes).
- **Strict JS-Only Verification:** `0` `.ts`, `.tsx`, or `tsconfig.json` files in `apps/web`.
- **Docker Compatibility:** `output: "standalone"` in [next.config.js](file:///D:/nichepulse/apps/web/next.config.js) is gated behind `DOCKER_BUILD=true` (set in [apps/web/Dockerfile](file:///D:/nichepulse/apps/web/Dockerfile)) so Vercel uses its native Next.js serverless output.

---

## 2. Vercel Project Settings (`signalintel-web`)
- **GitHub Repository:** `Saiful002/signalintel`
- **Root Directory:** `apps/web`
- **Framework Preset:** `Next.js` (also declared in [apps/web/vercel.json](file:///D:/nichepulse/apps/web/vercel.json))
- **Node.js Version:** `22.x`
- **Install Command:** `npm ci`
- **Build Command:** `npm run build`
- **Region:** `iad1` (US East, colocated with backend & managed Postgres)

---

## 3. Required Frontend Environment Variables

| Variable | Preview | Production | Notes |
|---|---|---|---|
| `INTERNAL_API_URL` | `https://<preview-api>.vercel.app` | `https://api.signalintel.com` (or Vercel prod API URL) | Used server-side by `next.config.js` `/api/:path*` rewrite. |
| `NEXT_PUBLIC_API_URL` | `https://<preview-api>.vercel.app` | `https://api.signalintel.com` | Public fallback; never put secrets in `NEXT_PUBLIC_*`. |

---

## 4. Security & Runtime Features Verified
- Security headers (`nosniff`, `DENY`, `strict-origin-when-cross-origin`, `Permissions-Policy`) configured in [apps/web/vercel.json](file:///D:/nichepulse/apps/web/vercel.json).
- `poweredByHeader: false` enabled in `next.config.js`.
- [api-client.js](file:///D:/nichepulse/apps/web/lib/api-client.js) enforces `credentials: "include"`, CSRF `X-CSRF-Token` header on state-changing requests, single-flight JWT refresh on `401`, 30s `AbortController` timeout, and single transient retry for idempotent `GET` requests on `502`/`503`/`504`.
