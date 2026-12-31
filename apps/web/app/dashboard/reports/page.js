"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Archive,
  CalendarClock,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  LayoutTemplate,
  Loader2,
  Mail,
  Pause,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { apiFetch, getApiBaseUrl } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

const REPORT_TYPES = [
  { value: "weekly_market", label: "Weekly Market Intelligence" },
  { value: "monthly_market", label: "Monthly Strategic Report" },
  { value: "competitor", label: "Competitor Intelligence" },
  { value: "pricing", label: "Pricing Intelligence" },
  { value: "product_opportunity", label: "Product Opportunity" },
  { value: "custom", label: "Custom Intelligence Report" },
];

const PERIOD_PRESETS = [
  { value: "previous_7_days", label: "Previous 7 Days" },
  { value: "previous_30_days", label: "Previous 30 Days" },
  { value: "calendar_week", label: "Previous Calendar Week" },
  { value: "calendar_month", label: "Previous Calendar Month" },
  { value: "custom", label: "Custom Date Range" },
];

function statusStyle(st) {
  switch (st) {
    case "ready":
    case "active":
    case "sent":
    case "delivered":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "queued":
    case "generating":
    case "validating":
      return "bg-sky-50 text-sky-700 border-sky-200";
    case "paused":
    case "archived":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "failed":
    case "bounced":
      return "bg-rose-50 text-rose-700 border-rose-200";
    default:
      return "bg-slate-100 text-slate-600 border-slate-200";
  }
}

export default function ReportsDashboardPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canManage = hasPermission(activeWorkspace, PERMISSIONS.REPORTS_MANAGE);

  const [tab, setTab] = useState("library");
  const [analytics, setAnalytics] = useState(null);
  const [reports, setReports] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [recipients, setRecipients] = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [markets, setMarkets] = useState([]);
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  // Create Report Modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [repTitle, setRepTitle] = useState("");
  const [repType, setRepType] = useState("weekly_market");
  const [repPreset, setRepPreset] = useState("previous_7_days");
  const [repStart, setRepStart] = useState("");
  const [repEnd, setRepEnd] = useState("");
  const [repMarketId, setRepMarketId] = useState("");
  const [repTemplateId, setRepTemplateId] = useState("");
  const [repIntro, setRepIntro] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Schedule Modal
  const [showSchedModal, setShowSchedModal] = useState(false);
  const [schedName, setSchedName] = useState("Weekly Executive Brief");
  const [schedType, setSchedType] = useState("weekly_market");
  const [schedFreq, setSchedFreq] = useState("weekly");
  const [schedTz, setSchedTz] = useState("UTC");
  const [schedHour, setSchedHour] = useState(9);

  // Recipient form
  const [recEmail, setRecEmail] = useState("");
  const [recName, setRecName] = useState("");

  // Custom Template form
  const [tplName, setTplName] = useState("");
  const [tplDesc, setTplDesc] = useState("");

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const tQs = typeFilter ? `&report_type=${encodeURIComponent(typeFilter)}` : "";
      const [anRes, repRes, tplRes, schRes, recRes, delRes, mktRes] = await Promise.all([
        apiFetch("/api/v1/reports/analytics/overview", { organizationId: orgId }),
        apiFetch(`/api/v1/reports?page_size=50${tQs}`, { organizationId: orgId }),
        apiFetch("/api/v1/reports/templates", { organizationId: orgId }),
        apiFetch("/api/v1/reports/schedules", { organizationId: orgId }),
        apiFetch("/api/v1/reports/recipients", { organizationId: orgId }),
        apiFetch("/api/v1/reports/deliveries", { organizationId: orgId }),
        apiFetch("/api/v1/markets", { organizationId: orgId }),
      ]);
      setAnalytics(anRes.analytics || null);
      setReports(repRes.reports || []);
      setTemplates(tplRes.templates || []);
      setSchedules(schRes.schedules || []);
      setRecipients(recRes.recipients || []);
      setDeliveries(delRes.deliveries || []);
      setMarkets(mktRes.markets || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgId, typeFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleCreateReport(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const body = {
        report_type: repType,
        period: {
          preset: repPreset,
          ...(repPreset === "custom" ? { start: repStart || null, end: repEnd || null } : {}),
        },
        auto_generate: true,
      };
      if (repTitle.trim()) body.report_title = repTitle.trim();
      if (repMarketId) body.market_id = repMarketId;
      if (repTemplateId) body.template_id = repTemplateId;
      if (repIntro.trim()) body.introduction_note = repIntro.trim();

      await apiFetch("/api/v1/reports", {
        method: "POST",
        organizationId: orgId,
        body,
      });
      setShowCreateModal(false);
      setRepTitle("");
      setRepIntro("");
      setNotice("Report generation queued. Refresh in a few seconds to preview or download PDF.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRegenerate(reportId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/${reportId}/regenerate`, {
        method: "POST",
        organizationId: orgId,
        body: { reason: "Updated intelligence snapshot regeneration" },
      });
      setNotice("New report version queued while preserving the previous version.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleArchive(reportId) {
    if (!window.confirm("Archive this report?")) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/${reportId}`, {
        method: "DELETE",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDownloadPdf(report) {
    setError(null);
    try {
      const base = getApiBaseUrl();
      const res = await fetch(`${base}/api/v1/reports/${report.id}/download`, {
        credentials: "include",
        headers: { "X-Organization-ID": orgId },
      });
      if (!res.ok) throw new Error("Failed to download PDF report.");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${report.report_title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-v${report.version_number}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateSchedule(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch("/api/v1/reports/schedules", {
        method: "POST",
        organizationId: orgId,
        body: {
          schedule_name: schedName,
          report_type: schedType,
          schedule_frequency: schedFreq,
          timezone: schedTz,
          delivery_hour: Number(schedHour),
          recipient_ids: recipients.filter((r) => r.is_active).map((r) => r.id),
        },
      });
      setShowSchedModal(false);
      setNotice("Recurring report schedule created.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleSchedule(sched) {
    setError(null);
    try {
      const action = sched.enabled ? "pause" : "resume";
      await apiFetch(`/api/v1/reports/schedules/${sched.id}/${action}`, {
        method: "POST",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteSchedule(schedId) {
    if (!window.confirm("Delete this report schedule?")) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/schedules/${schedId}`, {
        method: "DELETE",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAddRecipient(e) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/v1/reports/recipients", {
        method: "POST",
        organizationId: orgId,
        body: { email: recEmail, full_name: recName, is_verified: true },
      });
      setRecEmail("");
      setRecName("");
      setNotice("Report recipient added.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteRecipient(id) {
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/recipients/${id}`, {
        method: "DELETE",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateTemplate(e) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/v1/reports/templates", {
        method: "POST",
        organizationId: orgId,
        body: {
          template_name: tplName,
          template_type: "custom",
          description: tplDesc,
        },
      });
      setTplName("");
      setTplDesc("");
      setNotice("Custom report template saved.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRetryDelivery(id) {
    setError(null);
    try {
      await apiFetch(`/api/v1/reports/deliveries/${id}/retry`, {
        method: "POST",
        organizationId: orgId,
      });
      setNotice("Delivery retry attempted.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  const tabs = [
    { key: "library", label: `Report Library (${reports.length})`, icon: FileText },
    { key: "schedules", label: `Schedules (${schedules.length})`, icon: CalendarClock },
    { key: "recipients", label: `Recipients (${recipients.length})`, icon: Users },
    { key: "templates", label: `Templates (${templates.length})`, icon: LayoutTemplate },
    { key: "deliveries", label: `Delivery History (${deliveries.length})`, icon: Send },
  ];

  const entPlan = analytics?.entitlement_and_usage?.plan;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Automated Intelligence Reports
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Generate, preview, download PDF, schedule, and deliver evidence-backed SignalIntel
            reports.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {canManage ? (
            <button
              type="button"
              onClick={() => setShowCreateModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-brand-800"
            >
              <Plus className="h-3.5 w-3.5" />
              Create Report
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {notice ? (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      ) : null}

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Total Reports</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {analytics?.total_reports ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {analytics?.ready_reports ?? 0} ready &middot; {analytics?.pending_reports ?? 0} pending
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Active Schedules</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {analytics?.entitlement_and_usage?.usage_30d?.active_schedules ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {analytics?.next_scheduled_report?.next_run_at
              ? `Next: ${new Date(analytics.next_scheduled_report.next_run_at).toLocaleDateString()}`
              : "No active schedule"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Email Deliveries (30d)</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {analytics?.entitlement_and_usage?.usage_30d?.email_deliveries ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {analytics?.entitlement_and_usage?.usage_30d?.active_recipients ?? 0} active
            recipient(s)
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Plan Entitlement</div>
          <div className="mt-1 text-base font-bold text-slate-900">
            {entPlan?.display_name || "Development"}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {analytics?.entitlement_and_usage?.usage_30d?.reports_generated ?? 0} /{" "}
            {entPlan?.reports_per_month ?? "∞"} reports (30d)
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1.5 overflow-x-auto border-b border-slate-200 pb-2">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-brand-700 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
        </div>
      ) : null}

      {/* Tab: Report Library */}
      {!loading && tab === "library" ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-500">
              Immutable, versioned PDF &amp; HTML intelligence publications.
            </span>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700"
            >
              <option value="">All Report Types</option>
              {REPORT_TYPES.map((rt) => (
                <option key={rt.value} value={rt.value}>
                  {rt.label}
                </option>
              ))}
            </select>
          </div>
          {reports.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
              No reports generated yet. Click &ldquo;Create Report&rdquo; to generate your first
              intelligence report.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Report</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Period</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Details</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {reports.map((r) => (
                    <tr key={r.id}>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">{r.report_title}</div>
                        <div className="text-[11px] text-slate-400">
                          v{r.version_number} &middot; {r.timezone}
                        </div>
                      </td>
                      <td className="px-4 py-3 capitalize text-slate-600">
                        {r.report_type.replace(/_/g, " ")}
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {r.reporting_period_start.slice(0, 10)} –{" "}
                        {r.reporting_period_end.slice(0, 10)}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 font-medium capitalize ${statusStyle(
                            r.report_status
                          )}`}
                        >
                          {r.report_status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-500">
                        {r.total_pages > 0
                          ? `${r.total_pages} pg • ${(r.file_size_bytes / 1024).toFixed(1)} KB`
                          : "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {r.report_status === "ready" || r.report_status === "archived" ? (
                            <>
                              <Link
                                href={`/dashboard/reports/${r.id}`}
                                className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                <Eye className="h-3 w-3" />
                                Preview
                              </Link>
                              <button
                                type="button"
                                onClick={() => handleDownloadPdf(r)}
                                className="inline-flex items-center gap-1 rounded border border-brand-200 bg-brand-50 px-2 py-1 text-[11px] font-medium text-brand-800 hover:bg-brand-100"
                              >
                                <Download className="h-3 w-3" />
                                PDF
                              </button>
                            </>
                          ) : null}
                          {canManage ? (
                            <>
                              <button
                                type="button"
                                onClick={() => handleRegenerate(r.id)}
                                title="Regenerate as new version"
                                className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50"
                              >
                                <RotateCcw className="h-3 w-3" />
                              </button>
                              {r.report_status !== "archived" ? (
                                <button
                                  type="button"
                                  onClick={() => handleArchive(r.id)}
                                  title="Archive report"
                                  className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-amber-50 hover:text-amber-700"
                                >
                                  <Archive className="h-3 w-3" />
                                </button>
                              ) : null}
                            </>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}

      {/* Tab: Schedules */}
      {!loading && tab === "schedules" ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            {canManage ? (
              <button
                type="button"
                onClick={() => setShowSchedModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
              >
                <Plus className="h-3.5 w-3.5" />
                New Schedule
              </button>
            ) : null}
          </div>
          {schedules.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
              No recurring schedules configured yet.
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {schedules.map((s) => (
                <div key={s.id} className="rounded-xl border border-slate-200 bg-white p-5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-900">{s.schedule_name}</h3>
                      <div className="mt-0.5 text-xs capitalize text-slate-500">
                        {s.schedule_frequency} &middot; {s.report_type.replace(/_/g, " ")} &middot;{" "}
                        {s.timezone}
                      </div>
                    </div>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${statusStyle(
                        s.status
                      )}`}
                    >
                      {s.status}
                    </span>
                  </div>
                  <div className="mt-3 text-xs text-slate-600">
                    Next run:{" "}
                    <strong>
                      {s.next_run_at ? new Date(s.next_run_at).toLocaleString() : "Paused"}
                    </strong>
                  </div>
                  {canManage ? (
                    <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-3">
                      <button
                        type="button"
                        onClick={() => handleToggleSchedule(s)}
                        className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {s.enabled ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                        {s.enabled ? "Pause" : "Resume"}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSchedule(s.id)}
                        className="inline-flex items-center gap-1 rounded border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                      >
                        <Trash2 className="h-3 w-3" />
                        Delete
                      </button>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* Tab: Recipients */}
      {!loading && tab === "recipients" ? (
        <div className="space-y-4">
          {canManage ? (
            <form
              onSubmit={handleAddRecipient}
              className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4"
            >
              <div className="flex-1 min-w-[200px]">
                <label className="block text-xs font-medium text-slate-700">Email Address</label>
                <input
                  type="email"
                  required
                  value={recEmail}
                  onChange={(e) => setRecEmail(e.target.value)}
                  placeholder="executive@company.com"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                />
              </div>
              <div className="flex-1 min-w-[160px]">
                <label className="block text-xs font-medium text-slate-700">Full Name</label>
                <input
                  type="text"
                  value={recName}
                  onChange={(e) => setRecName(e.target.value)}
                  placeholder="Jane Doe"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-800"
              >
                <Mail className="h-3.5 w-3.5" />
                Add Recipient
              </button>
            </form>
          ) : null}
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-4 py-3">Recipient</th>
                  <th className="px-4 py-3">Verified</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recipients.map((rec) => (
                  <tr key={rec.id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{rec.email}</div>
                      {rec.full_name ? (
                        <div className="text-[11px] text-slate-500">{rec.full_name}</div>
                      ) : null}
                    </td>
                    <td className="px-4 py-3">{rec.is_verified ? "Verified" : "Pending"}</td>
                    <td className="px-4 py-3">{rec.is_active ? "Active" : "Unsubscribed"}</td>
                    <td className="px-4 py-3 text-right">
                      {canManage ? (
                        <button
                          type="button"
                          onClick={() => handleDeleteRecipient(rec.id)}
                          className="text-rose-600 hover:underline"
                        >
                          Remove
                        </button>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
                {recipients.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                      No email recipients added yet.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {/* Tab: Templates */}
      {!loading && tab === "templates" ? (
        <div className="space-y-4">
          {canManage ? (
            <form
              onSubmit={handleCreateTemplate}
              className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4"
            >
              <div className="flex-1 min-w-[200px]">
                <label className="block text-xs font-medium text-slate-700">
                  Custom Template Name
                </label>
                <input
                  type="text"
                  required
                  value={tplName}
                  onChange={(e) => setTplName(e.target.value)}
                  placeholder="Executive Board Brief"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                />
              </div>
              <div className="flex-1 min-w-[220px]">
                <label className="block text-xs font-medium text-slate-700">Description</label>
                <input
                  type="text"
                  value={tplDesc}
                  onChange={(e) => setTplDesc(e.target.value)}
                  placeholder="Focused executive summary & pricing view"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-800"
              >
                <Plus className="h-3.5 w-3.5" />
                Save Custom Template
              </button>
            </form>
          ) : null}
          <div className="grid gap-4 md:grid-cols-2">
            {templates.map((t) => (
              <div key={t.id} className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">{t.template_name}</h3>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {t.is_system_template ? "System" : `Custom v${t.version}`}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-600">{t.description}</p>
                <div className="mt-2 text-[11px] text-slate-400">
                  {(t.section_configuration_json || []).length} configured sections
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {/* Tab: Delivery History */}
      {!loading && tab === "deliveries" ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 text-left font-semibold text-slate-600">
              <tr>
                <th className="px-4 py-3">Recipient</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Provider</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Attempts</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {deliveries.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{d.recipient_email}</td>
                  <td className="px-4 py-3">{d.delivery_method}</td>
                  <td className="px-4 py-3 capitalize">{d.provider}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 font-medium capitalize ${statusStyle(
                        d.delivery_status
                      )}`}
                    >
                      {d.delivery_status}
                    </span>
                  </td>
                  <td className="px-4 py-3">{d.attempt_count}</td>
                  <td className="px-4 py-3 text-right">
                    {canManage && d.delivery_status === "failed" ? (
                      <button
                        type="button"
                        onClick={() => handleRetryDelivery(d.id)}
                        className="rounded border border-brand-200 px-2 py-1 text-[11px] font-medium text-brand-700 hover:bg-brand-50"
                      >
                        Retry
                      </button>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
              {deliveries.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No report email deliveries recorded yet.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Create Report Modal */}
      {showCreateModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-900">Create Intelligence Report</h2>
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreateReport} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Report Title (optional)
                </label>
                <input
                  type="text"
                  value={repTitle}
                  onChange={(e) => setRepTitle(e.target.value)}
                  placeholder="Weekly US Skincare Competitive Brief"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Report Type</label>
                  <select
                    value={repType}
                    onChange={(e) => setRepType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    {REPORT_TYPES.map((rt) => (
                      <option key={rt.value} value={rt.value}>
                        {rt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Reporting Period</label>
                  <select
                    value={repPreset}
                    onChange={(e) => setRepPreset(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    {PERIOD_PRESETS.map((p) => (
                      <option key={p.value} value={p.value}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {repPreset === "custom" ? (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Start Date</label>
                    <input
                      type="date"
                      required
                      value={repStart}
                      onChange={(e) => setRepStart(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">End Date</label>
                    <input
                      type="date"
                      required
                      value={repEnd}
                      onChange={(e) => setRepEnd(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Market</label>
                  <select
                    value={repMarketId}
                    onChange={(e) => setRepMarketId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">Workspace Default Market</option>
                    {markets.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.country_code} ({m.currency_code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Template</label>
                  <select
                    value={repTemplateId}
                    onChange={(e) => setRepTemplateId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">Default for Report Type</option>
                    {templates.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.template_name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Optional Introduction Note
                </label>
                <textarea
                  rows={2}
                  value={repIntro}
                  onChange={(e) => setRepIntro(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  placeholder="Context for stakeholders reviewing this report..."
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
                >
                  {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                  Generate Report
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Create Schedule Modal */}
      {showSchedModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-900">Create Report Schedule</h2>
              <button
                type="button"
                onClick={() => setShowSchedModal(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreateSchedule} className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Schedule Name</label>
                <input
                  type="text"
                  required
                  value={schedName}
                  onChange={(e) => setSchedName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Frequency</label>
                  <select
                    value={schedFreq}
                    onChange={(e) => setSchedFreq(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                    <option value="custom">Custom Interval</option>
                    <option value="one_time">One-Time</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Report Type</label>
                  <select
                    value={schedType}
                    onChange={(e) => setSchedType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    {REPORT_TYPES.map((rt) => (
                      <option key={rt.value} value={rt.value}>
                        {rt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">IANA Timezone</label>
                  <input
                    type="text"
                    value={schedTz}
                    onChange={(e) => setSchedTz(e.target.value)}
                    placeholder="America/New_York"
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Delivery Hour (0-23)</label>
                  <input
                    type="number"
                    min={0}
                    max={23}
                    value={schedHour}
                    onChange={(e) => setSchedHour(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowSchedModal(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
                >
                  Save Schedule
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
