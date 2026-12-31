"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Download, History, Loader2 } from "lucide-react";
import { apiFetch, getApiBaseUrl } from "../../../../lib/api-client";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function ReportPreviewPage() {
  const params = useParams();
  const reportId = params?.id;
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [report, setReport] = useState(null);
  const [versions, setVersions] = useState([]);
  const [previewHtml, setPreviewHtml] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!orgId || !reportId) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [repRes, verRes] = await Promise.all([
          apiFetch(`/api/v1/reports/${reportId}`, { organizationId: orgId }),
          apiFetch(`/api/v1/reports/${reportId}/versions`, { organizationId: orgId }),
        ]);
        const rep = repRes.report;
        if (!active) return;
        setReport(rep);
        setVersions(verRes.versions || []);

        if (rep && (rep.report_status === "ready" || rep.report_status === "archived")) {
          const base = getApiBaseUrl();
          const htmlRes = await fetch(`${base}/api/v1/reports/${reportId}/preview`, {
            credentials: "include",
            headers: { "X-Organization-ID": orgId },
          });
          if (htmlRes.ok && active) {
            setPreviewHtml(await htmlRes.text());
          }
        }
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [orgId, reportId]);

  async function handleDownload() {
    if (!report) return;
    const base = getApiBaseUrl();
    const res = await fetch(`${base}/api/v1/reports/${report.id}/download`, {
      credentials: "include",
      headers: { "X-Organization-ID": orgId },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${report.report_title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-v${report.version_number}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="space-y-4">
        <Link
          href="/dashboard/reports"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Reports
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error || "Report not found."}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            href="/dashboard/reports"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Reports
          </Link>
          <h1 className="mt-1 text-xl font-bold text-slate-900">{report.report_title}</h1>
          <div className="text-xs text-slate-500">
            Version {report.version_number} &middot; {report.total_pages} page(s) &middot;{" "}
            {(report.file_size_bytes / 1024).toFixed(1)} KB
          </div>
        </div>
        <button
          type="button"
          onClick={handleDownload}
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-800"
        >
          <Download className="h-3.5 w-3.5" />
          Download PDF
        </button>
      </div>

      {versions.length > 1 ? (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs">
          <span className="inline-flex items-center gap-1 font-semibold text-slate-700">
            <History className="h-3.5 w-3.5" />
            Versions:
          </span>
          {versions.map((v) => (
            <Link
              key={v.id}
              href={`/dashboard/reports/${v.id}`}
              className={`rounded-full px-2.5 py-0.5 font-medium ${
                v.id === report.id
                  ? "bg-brand-700 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              v{v.version_number} ({v.report_status})
            </Link>
          ))}
        </div>
      ) : null}

      {previewHtml ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
          <iframe
            title="SignalIntel Report Preview"
            srcDoc={previewHtml}
            sandbox="allow-popups allow-popups-to-escape-sandbox"
            className="h-[820px] w-full border-0"
          />
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          Report preview is not available yet (status: {report.report_status}).
        </div>
      )}
    </div>
  );
}
