const DEFAULT_API_URL = "http://localhost:8000";

export function getApiBaseUrl() {
  return (process.env.NEXT_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, "");
}

async function requestJson(path) {
  const baseUrl = getApiBaseUrl();
  const startedAt = performance.now();

  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "GET",
      headers: {
        Accept: "application/json",
      },
      cache: "no-store",
    });

    const latencyMs = Math.round(performance.now() - startedAt);
    const requestId = response.headers.get("x-request-id") || null;
    const data = await response.json().catch(() => null);

    return {
      ok: response.ok,
      statusCode: response.status,
      latencyMs,
      requestId,
      data,
      error: response.ok ? null : `HTTP ${response.status}`,
    };
  } catch (err) {
    return {
      ok: false,
      statusCode: null,
      latencyMs: null,
      requestId: null,
      data: null,
      error: err instanceof Error ? err.message : "Unable to reach backend API",
    };
  }
}

export async function fetchApiHealth() {
  return requestJson("/api/v1/health");
}

export async function fetchApiReadiness() {
  return requestJson("/api/v1/health/ready");
}
