"use client";

import { useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";

export default function AdminBillingControlCenterPage() {
  const [overview, setOverview] = useState(null);
  const [webhooks, setWebhooks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [ov, wh] = await Promise.all([
        apiFetch("/api/v1/admin/billing/overview"),
        apiFetch("/api/v1/admin/billing/webhooks"),
      ]);
      setOverview(ov.overview || null);
      setWebhooks(wh.webhooks || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Admin Billing Control Center</h1>
          <p className="text-sm text-slate-500">
            Verified SaaS revenue analytics, subscription distribution, and webhook monitoring.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      {overview ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">MRR</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              ${(overview.mrr_minor / 100).toFixed(2)}
            </div>
            <div className="text-xs text-slate-500">{overview.paying_accounts} paying account(s)</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">ARR (Annualized)</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              ${(overview.arr_minor / 100).toFixed(2)}
            </div>
            <div className="text-xs text-slate-500">ARPA: ${(overview.arpa_minor / 100).toFixed(2)}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Net Cash Collected</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              ${((overview.cash_collection_minor?.net_collected || 0) / 100).toFixed(2)}
            </div>
            <div className="text-xs text-slate-500">
              Failed payments: {overview.cash_collection_minor?.failed_payment_count || 0}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Customer Churn</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {overview.customer_churn_rate_pct}%
            </div>
            <div className="text-xs text-slate-500">
              Trial conv: {overview.trial_analytics?.conversion_rate_pct || 0}%
            </div>
          </div>
        </div>
      ) : null}

      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Recent Webhook Events ({webhooks.length})</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 text-left font-semibold text-slate-600">
              <tr>
                <th className="px-3 py-2">Provider</th>
                <th className="px-3 py-2">Event Type</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Received</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {webhooks.map((w) => (
                <tr key={w.id}>
                  <td className="px-3 py-2 capitalize">{w.provider}</td>
                  <td className="px-3 py-2 font-mono">{w.event_type}</td>
                  <td className="px-3 py-2 capitalize">{w.processing_status}</td>
                  <td className="px-3 py-2 text-slate-500">{w.received_at.slice(0, 19)}</td>
                </tr>
              ))}
              {webhooks.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-4 text-center text-slate-500">
                    No webhook events recorded yet.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
