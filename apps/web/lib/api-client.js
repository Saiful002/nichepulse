"use client";

const CSRF_COOKIE_NAME = "np_csrf_token";
const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function getApiBaseUrl() {
  return "";
}

let refreshPromise = null;

function readCookie(name) {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export class ApiError extends Error {
  constructor(message, { status, code, fieldErrors = null, requestId = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code || "api_error";
    this.fieldErrors = fieldErrors;
    this.requestId = requestId;
  }
}

async function performSingleFlightRefresh() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const headers = { Accept: "application/json" };
      const csrf = readCookie(CSRF_COOKIE_NAME);
      if (csrf) headers["X-CSRF-Token"] = csrf;

      const res = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
        headers,
      });
      return res.ok;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function apiFetch(
  path,
  {
    method = "GET",
    body = undefined,
    organizationId = null,
    skipRefresh = false,
    timeoutMs = 30000,
    _retried = false,
    _networkRetried = false,
  } = {}
) {
  const upperMethod = method.toUpperCase();
  const headers = {
    Accept: "application/json",
  };

  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (organizationId) {
    headers["X-Organization-ID"] = organizationId;
  }
  if (STATE_CHANGING_METHODS.has(upperMethod)) {
    const csrf = readCookie(CSRF_COOKIE_NAME);
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller && timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null;

  let response;
  try {
    response = await fetch(path, {
      method: upperMethod,
      credentials: "include",
      cache: "no-store",
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller?.signal,
    });
  } catch (err) {
    if (timer) clearTimeout(timer);
    if (upperMethod === "GET" && !_networkRetried) {
      return apiFetch(path, {
        method: upperMethod,
        body,
        organizationId,
        skipRefresh,
        timeoutMs,
        _retried,
        _networkRetried: true,
      });
    }
    throw new ApiError(
      err?.name === "AbortError" ? "Request timed out. Please try again." : "Network error while contacting SignalIntel API.",
      { status: 0, code: err?.name === "AbortError" ? "request_timeout" : "network_error" }
    );
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (
    upperMethod === "GET" &&
    !_networkRetried &&
    (response.status === 502 || response.status === 503 || response.status === 504)
  ) {
    return apiFetch(path, {
      method: upperMethod,
      body,
      organizationId,
      skipRefresh,
      timeoutMs,
      _retried,
      _networkRetried: true,
    });
  }

  if (
    response.status === 401 &&
    !skipRefresh &&
    !_retried &&
    !path.startsWith("/api/v1/auth/login") &&
    !path.startsWith("/api/v1/auth/refresh")
  ) {
    const refreshed = await performSingleFlightRefresh();
    if (refreshed) {
      return apiFetch(path, {
        method: upperMethod,
        body,
        organizationId,
        skipRefresh,
        _retried: true,
      });
    }
  }

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => null);
  const requestId = response.headers.get("x-request-id") || data?.error?.request_id || null;

  if (!response.ok) {
    throw new ApiError(
      data?.error?.message || `Request failed with status ${response.status}`,
      {
        status: response.status,
        code: data?.error?.code || `http_${response.status}`,
        fieldErrors: data?.error?.field_errors || null,
        requestId,
      }
    );
  }

  return data;
}

export async function apiFetchRaw(path, { organizationId = null, _retried = false } = {}) {
  const headers = {};
  if (organizationId) {
    headers["X-Organization-ID"] = organizationId;
  }
  const response = await fetch(path, {
    method: "GET",
    credentials: "include",
    cache: "no-store",
    headers,
  });

  if (response.status === 401 && !_retried) {
    const refreshed = await performSingleFlightRefresh();
    if (refreshed) {
      return apiFetchRaw(path, { organizationId, _retried: true });
    }
  }

  if (!response.ok) {
    const errData = await response.json().catch(() => null);
    throw new ApiError(
      errData?.error?.message || `Request failed with status ${response.status}`,
      { status: response.status, code: errData?.error?.code || `http_${response.status}` }
    );
  }

  return response;
}
