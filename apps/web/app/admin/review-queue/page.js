"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";

export default function AdminReviewQueuePage() {
  const [requests, setRequests] = useState([]);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await apiFetch("/api/v1/admin/review-requests");
    setRequests(res.review_requests || []);
  }, []);

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function decide(id, action) {
    const notes = window.prompt(`Optional reviewer notes for ${action}:`, "") || "";
    setError(null);
    try {
      await apiFetch(`/api/v1/admin/review-requests/${id}/${action}`, {
        method: "POST",
        body: { reviewer_notes: notes },
      });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-lg font-semibold text-slate-900">Admin — Review Queue</h1>
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      <div className="space-y-3">
        {requests.map((r) => (
          <div
            key={r.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="space-y-1 text-xs">
              <div className="flex items-center gap-2">
                <span className="font-semibold uppercase text-brand-700">{r.request_type}</span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 capitalize text-slate-600">
                  {r.status}
                </span>
              </div>
              <pre className="rounded bg-slate-50 p-2 text-[11px] text-slate-700">
                {JSON.stringify(r.submitted_payload_json)}
              </pre>
            </div>
            {r.status === "pending" ? (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => decide(r.id, "approve")}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  <Check className="h-3.5 w-3.5" />
                  Approve
                </button>
                <button
                  type="button"
                  onClick={() => decide(r.id, "reject")}
                  className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                >
                  <X className="h-3.5 w-3.5" />
                  Reject
                </button>
              </div>
            ) : null}
          </div>
        ))}
        {requests.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-xs text-slate-500">
            No review requests in the queue.
          </div>
        ) : null}
      </div>
    </div>
  );
}
