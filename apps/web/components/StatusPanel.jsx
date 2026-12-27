"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Database,
  RefreshCw,
  Server,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { fetchApiHealth, fetchApiReadiness, getApiBaseUrl } from "../lib/api";

function StatusBadge({ status }) {
  if (status === "healthy" || status === "ready") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
        {status === "ready" ? "Ready" : "Healthy"}
      </span>
    );
  }
  if (status === "degraded") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        Degraded
      </span>
    );
  }
  if (status === "checking") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 ring-1 ring-inset ring-slate-200">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-slate-400" />
        Checking
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 ring-1 ring-inset ring-rose-200">
      <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
      Unavailable
    </span>
  );
}

export default function StatusPanel() {
  const [loading, setLoading] = useState(true);
  const [health, setHealth] = useState(null);
  const [readiness, setReadiness] = useState(null);
  const [lastChecked, setLastChecked] = useState(null);

  const runChecks = useCallback(async () => {
    setLoading(true);
    const [healthRes, readyRes] = await Promise.all([
      fetchApiHealth(),
      fetchApiReadiness(),
    ]);
    setHealth(healthRes);
    setReadiness(readyRes);
    setLastChecked(new Date().toLocaleTimeString());
    setLoading(false);
  }, []);

  useEffect(() => {
    runChecks();
  }, [runChecks]);

  const apiStatus = loading
    ? "checking"
    : health?.ok
      ? health.data?.status || "healthy"
      : "unavailable";

  const postgresStatus = loading
    ? "checking"
    : readiness?.data?.checks?.postgres?.status || "unavailable";

  const redisStatus = loading
    ? "checking"
    : readiness?.data?.checks?.redis?.status || "unavailable";

  const overallReady = loading
    ? "checking"
    : readiness?.ok
      ? "ready"
      : health?.ok
        ? "degraded"
        : "unavailable";

  return (
    <section
      id="status"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-5 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-lg font-semibold text-slate-900">
              Platform Connectivity &amp; Readiness
            </h2>
            <StatusBadge status={overallReady} />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Live verification against{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-700">
              {getApiBaseUrl()}
            </code>
          </p>
        </div>

        <button
          type="button"
          onClick={runChecks}
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Status
        </button>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
              <Server className="h-4 w-4 text-brand-600" />
              FastAPI Backend
            </div>
            <StatusBadge status={apiStatus} />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            {health?.ok
              ? `${health.data?.application} v${health.data?.version} responded in ${health.latencyMs} ms`
              : health?.error || "Waiting for health check response..."}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
              <Database className="h-4 w-4 text-brand-600" />
              PostgreSQL
            </div>
            <StatusBadge status={postgresStatus} />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            {readiness?.data?.checks?.postgres?.status === "healthy"
              ? `Connected (${readiness.data.checks.postgres.latency_ms} ms)`
              : readiness?.data?.checks?.postgres?.detail ||
                "PostgreSQL readiness unavailable"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
              <Zap className="h-4 w-4 text-brand-600" />
              Redis Cache &amp; Broker
            </div>
            <StatusBadge status={redisStatus} />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            {readiness?.data?.checks?.redis?.status === "healthy"
              ? `Connected (${readiness.data.checks.redis.latency_ms} ms)`
              : readiness?.data?.checks?.redis?.detail ||
                "Redis readiness unavailable"}
          </p>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-4 py-2.5 text-xs text-slate-500">
        <div className="flex items-center gap-2">
          {health?.ok ? (
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
          ) : (
            <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
          )}
          <span>
            Trace Request ID:{" "}
            <code className="font-mono text-slate-700">
              {health?.requestId || "n/a"}
            </code>
          </span>
        </div>
        <span>Last checked: {lastChecked || "—"}</span>
      </div>
    </section>
  );
}
