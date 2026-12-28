"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Loader2,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../../lib/api-client";

const STAGE_LABELS = {
  validating_configuration: "Validating workspace configuration",
  analyzing_website: "Analyzing your business website",
  understanding_business: "Understanding your products and services",
  researching_market: "Researching your target market",
  discovering_competitors: "Discovering relevant competitors",
  validating_candidates: "Validating competitor identities",
  calculating_relevance: "Evaluating market relevance",
  filtering_duplicates: "Ranking eligible competitors",
  adding_competitors: "Adding competitors to your workspace",
  finalizing_results: "Finalizing discovery results",
};

const STAGE_ORDER = Object.keys(STAGE_LABELS);

export default function AIDiscoveryModal({
  open,
  onClose,
  orgId,
  availability,
  businessProfile,
  markets,
  initialJobId,
  onCompleted,
}) {
  const [selectedMarketId, setSelectedMarketId] = useState("");
  const [requestedCount, setRequestedCount] = useState(5);
  const [submitting, setSubmitting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState(null);

  const [jobStatus, setJobStatus] = useState(null);
  const [jobResults, setJobResults] = useState(null);

  const activeJobId = jobStatus?.job_id || initialJobId || null;

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (markets.length > 0 && !selectedMarketId) {
      const primary = markets.find((m) => m.is_primary) || markets[0];
      setSelectedMarketId(primary.id);
    }
    const maxSlots = Math.max(1, Math.min(5, availability?.available_auto_slots || 1));
    setRequestedCount((prev) => Math.min(prev, maxSlots));
  }, [open, markets, selectedMarketId, availability]);

  // Poll job status when an activeJobId is set
  useEffect(() => {
    if (!open || !orgId || !activeJobId) return;
    let cancelled = false;
    let timer = null;

    async function poll() {
      try {
        const res = await apiFetch(`/api/v1/competitors/discovery/jobs/${activeJobId}`, {
          organizationId: orgId,
        });
        if (cancelled) return;
        setJobStatus(res);

        if (["completed", "completed_with_partial_results", "failed", "cancelled"].includes(res.status)) {
          const full = await apiFetch(`/api/v1/competitors/discovery/jobs/${activeJobId}/results`, {
            organizationId: orgId,
          });
          if (!cancelled) {
            setJobResults(full);
            if (onCompleted) onCompleted();
          }
          return;
        }
        timer = setTimeout(poll, 2500);
      } catch (err) {
        if (!cancelled) setError(err.message);
      }
    }

    poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [open, orgId, activeJobId, onCompleted]);

  if (!open) return null;

  const isTerminal =
    jobStatus &&
    ["completed", "completed_with_partial_results", "failed", "cancelled"].includes(
      jobStatus.status
    );
  const isRunning = jobStatus && ["queued", "running"].includes(jobStatus.status);

  async function handleStart(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setJobResults(null);
    try {
      const res = await apiFetch("/api/v1/competitors/discovery/jobs", {
        method: "POST",
        organizationId: orgId,
        body: {
          organization_market_id: selectedMarketId || null,
          requested_competitor_count: Number(requestedCount),
        },
      });
      setJobStatus({
        job_id: res.job_id,
        status: res.status,
        current_stage: "validating_configuration",
        progress_percentage: 5,
        candidate_count: 0,
        validated_candidate_count: 0,
        added_competitor_count: 0,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancel() {
    if (!activeJobId) return;
    setCancelling(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/competitors/discovery/jobs/${activeJobId}/cancel`, {
        method: "POST",
        organizationId: orgId,
      });
      setJobStatus(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setCancelling(false);
    }
  }

  function handleClose() {
    if (isTerminal) {
      setJobStatus(null);
      setJobResults(null);
    }
    onClose();
  }

  const maxSelectable = Math.max(1, Math.min(5, availability?.available_auto_slots || 0));

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                AI-Powered Competitor Discovery
              </h2>
              <p className="text-xs text-slate-500">
                Evidence-backed market research powered by Google Gemini
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error ? (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        ) : null}

        {/* SETUP VIEW */}
        {!jobStatus && !initialJobId ? (
          <form onSubmit={handleStart} className="mt-4 space-y-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
              <div className="font-semibold text-slate-800">Workspace Business Context</div>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                <div>
                  <span className="text-slate-400">Business:</span>{" "}
                  <span className="font-medium text-slate-800">
                    {businessProfile?.business_name || "Not configured"}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400">Website:</span>{" "}
                  <span className="font-medium text-slate-800">
                    {businessProfile?.website_url || "Missing website URL"}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400">Business Model:</span>{" "}
                  <span className="font-medium capitalize text-slate-800">
                    {(businessProfile?.business_model || "unknown").replace("_", " ")}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400">Available Auto Slots:</span>{" "}
                  <span className="font-semibold text-brand-700">
                    {availability?.available_auto_slots ?? 0} of{" "}
                    {availability?.max_auto_competitors ?? 5}
                  </span>
                </div>
              </div>
            </div>

            {availability?.blocking_reasons?.length > 0 ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-800">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4" />
                  Discovery currently unavailable
                </div>
                <ul className="mt-1.5 list-disc space-y-1 pl-5">
                  {availability.blocking_reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">Target Market</label>
                <select
                  required
                  value={selectedMarketId}
                  onChange={(e) => setSelectedMarketId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  {markets.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.country_code} {m.region_code ? `(${m.region_code})` : ""} ·{" "}
                      {m.currency_code} {m.is_primary ? "— Primary" : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Competitors to Discover (max {maxSelectable})
                </label>
                <select
                  value={requestedCount}
                  onChange={(e) => setRequestedCount(Number(e.target.value))}
                  disabled={!availability?.can_start_discovery}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  {Array.from({ length: maxSelectable }, (_, i) => i + 1).map((n) => (
                    <option key={n} value={n}>
                      Up to {n} competitor{n > 1 ? "s" : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="rounded-xl border border-brand-100 bg-brand-50/60 p-3.5 text-xs text-slate-700">
              SignalIntel will analyze your business and research relevant competitors in your
              selected market. Eligible competitors meeting the evidence and relevance threshold
              will be automatically added to your workspace.
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={handleClose}
                className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting || !availability?.can_start_discovery || !selectedMarketId}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-50"
              >
                {submitting ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                Discover &amp; Add Competitors
              </button>
            </div>
          </form>
        ) : null}

        {/* PROGRESS VIEW */}
        {isRunning ? (
          <div className="mt-5 space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-800">
                {STAGE_LABELS[jobStatus.current_stage] || jobStatus.current_stage}
              </span>
              <span className="font-semibold text-brand-700">{jobStatus.progress_percentage}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-brand-700 transition-all duration-500"
                style={{ width: `${Math.max(5, jobStatus.progress_percentage || 5)}%` }}
              />
            </div>

            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                <div className="text-slate-400">Candidates</div>
                <div className="mt-0.5 text-base font-semibold text-slate-900">
                  {jobStatus.candidate_count || 0}
                </div>
              </div>
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                <div className="text-slate-400">Validated</div>
                <div className="mt-0.5 text-base font-semibold text-slate-900">
                  {jobStatus.validated_candidate_count || 0}
                </div>
              </div>
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                <div className="text-slate-400">Added</div>
                <div className="mt-0.5 text-base font-semibold text-brand-700">
                  {jobStatus.added_competitor_count || 0}
                </div>
              </div>
            </div>

            <div className="space-y-1.5 rounded-xl border border-slate-100 p-3 text-xs">
              {STAGE_ORDER.map((stageKey) => {
                const currentIdx = STAGE_ORDER.indexOf(jobStatus.current_stage);
                const idx = STAGE_ORDER.indexOf(stageKey);
                const done = idx < currentIdx;
                const active = idx === currentIdx;
                return (
                  <div key={stageKey} className="flex items-center gap-2">
                    {done ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    ) : active ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-700" />
                    ) : (
                      <span className="h-3.5 w-3.5 rounded-full border border-slate-200" />
                    )}
                    <span
                      className={
                        active
                          ? "font-semibold text-slate-900"
                          : done
                          ? "text-slate-600"
                          : "text-slate-400"
                      }
                    >
                      {STAGE_LABELS[stageKey]}
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={handleCancel}
                disabled={
                  cancelling ||
                  ["adding_competitors", "finalizing_results"].includes(jobStatus.current_stage)
                }
                className="rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
              >
                {cancelling ? "Cancelling..." : "Cancel Discovery"}
              </button>
              <button
                type="button"
                onClick={handleClose}
                className="rounded-lg border border-slate-200 px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Continue in Background
              </button>
            </div>
          </div>
        ) : null}

        {/* TERMINAL / RESULTS VIEW */}
        {isTerminal ? (
          <div className="mt-5 space-y-4">
            {jobStatus.status === "failed" ? (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
                <div className="flex items-center gap-1.5 font-semibold">
                  <XCircle className="h-4 w-4" />
                  Discovery failed
                </div>
                <p className="mt-1">
                  {jobStatus.error_message || "Discovery could not be completed."}
                </p>
              </div>
            ) : jobStatus.status === "cancelled" ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700">
                Discovery job was cancelled before competitor persistence.
              </div>
            ) : (
              <>
                <div className="grid grid-cols-4 gap-2 text-center text-xs">
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                    <div className="text-slate-400">Discovered</div>
                    <div className="mt-0.5 text-base font-semibold text-slate-900">
                      {jobStatus.candidate_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                    <div className="text-slate-400">Validated</div>
                    <div className="mt-0.5 text-base font-semibold text-slate-900">
                      {jobStatus.validated_candidate_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-emerald-100 bg-emerald-50/70 p-2.5">
                    <div className="text-emerald-700">Added</div>
                    <div className="mt-0.5 text-base font-semibold text-emerald-800">
                      {jobStatus.added_competitor_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                    <div className="text-slate-400">Skipped</div>
                    <div className="mt-0.5 text-base font-semibold text-slate-700">
                      {jobStatus.skipped_candidate_count}
                    </div>
                  </div>
                </div>

                {jobStatus.status === "completed_with_partial_results" ? (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                    {jobStatus.added_competitor_count > 0
                      ? `We found ${jobStatus.added_competitor_count} competitor(s) that met your market relevance and evidence requirements. Remaining candidates did not meet the quality threshold or capacity limit.`
                      : "No new candidates met both the evidence quality gate and minimum relevance score for automatic addition."}
                  </div>
                ) : null}

                {jobResults?.added_competitors?.length > 0 ? (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-slate-800">
                      Automatically Added Competitors
                    </div>
                    {jobResults.added_competitors.map((c) => (
                      <div
                        key={c.id}
                        className="rounded-xl border border-slate-200 p-3.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-900">{c.brand_name}</span>
                            <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                              <Sparkles className="h-3 w-3" />
                              AI-Discovered
                            </span>
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] capitalize text-slate-600">
                              {c.competitor_type}
                            </span>
                          </div>
                          <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-700">
                            Score: {c.relevance_score}/100
                          </span>
                        </div>
                        {c.official_website_url ? (
                          <a
                            href={c.official_website_url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-1 inline-flex items-center gap-1 text-[11px] text-brand-700 hover:underline"
                          >
                            {c.official_website_url}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : null}
                        <p className="mt-1.5 text-slate-600">{c.discovery_reason}</p>
                      </div>
                    ))}
                  </div>
                ) : null}

                {jobResults?.skipped_competitors?.length > 0 ? (
                  <div className="space-y-1.5">
                    <div className="text-xs font-semibold text-slate-700">
                      Skipped or Filtered Candidates ({jobResults.skipped_competitors.length})
                    </div>
                    <div className="max-h-40 space-y-1 overflow-y-auto rounded-xl border border-slate-100 bg-slate-50/70 p-2.5 text-xs">
                      {jobResults.skipped_competitors.map((c) => (
                        <div key={c.id} className="flex items-start justify-between gap-2 py-1">
                          <div>
                            <span className="font-medium text-slate-800">{c.brand_name}</span>
                            <span className="ml-2 text-slate-500">
                              — {c.rejection_reason || c.selection_status.replace("_", " ")}
                            </span>
                          </div>
                          {c.relevance_score !== null ? (
                            <span className="shrink-0 text-slate-400">
                              {c.relevance_score}/100
                            </span>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </>
            )}

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={handleClose}
                className="rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white hover:bg-brand-600"
              >
                Done
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
