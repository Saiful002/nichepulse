"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../../lib/permissions";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function MonitoringPreferencesPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canEdit = hasPermission(activeWorkspace, PERMISSIONS.MONITORING_UPDATE);

  const [prefs, setPrefs] = useState([]);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!orgId) return;
    apiFetch("/api/v1/monitoring/preferences", { organizationId: orgId })
      .then((res) => setPrefs(res.preferences || []))
      .catch((e) => setError(e.message));
  }, [orgId]);

  function updateItem(catId, patch) {
    setPrefs((prev) =>
      prev.map((item) =>
        item.intelligence_category_id === catId ? { ...item, ...patch } : item
      )
    );
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await apiFetch("/api/v1/monitoring/preferences", {
        method: "PUT",
        organizationId: orgId,
        body: {
          preferences: prefs.map((p) => ({
            intelligence_category_id: p.intelligence_category_id,
            is_enabled: p.is_enabled,
            desired_frequency: p.desired_frequency,
            importance: p.importance,
            notification_preference: p.notification_preference,
          })),
        },
      });
      setPrefs(res.preferences || []);
      setFeedback("Monitoring preferences saved for future collection runs.");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Monitoring Preferences</h1>
          <p className="text-xs text-slate-500">
            Workspace-wide defaults for future automated monitoring (Milestone 04+).
          </p>
        </div>
        {canEdit ? (
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            Save Preferences
          </button>
        ) : null}
      </div>

      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {feedback}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      <div className="grid gap-3">
        {prefs.map((p) => (
          <div
            key={p.intelligence_category_id}
            className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center"
          >
            <div className="flex items-start gap-3">
              <input
                type="checkbox"
                disabled={!canEdit}
                checked={p.is_enabled}
                onChange={(e) =>
                  updateItem(p.intelligence_category_id, { is_enabled: e.target.checked })
                }
                className="mt-1"
              />
              <div>
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  {p.category_name}
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium uppercase text-slate-600">
                    {p.category_kind}
                  </span>
                </div>
                <div className="text-xs text-slate-500">{p.category_code}</div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                disabled={!canEdit}
                value={p.desired_frequency}
                onChange={(e) =>
                  updateItem(p.intelligence_category_id, { desired_frequency: e.target.value })
                }
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="manual">Manual</option>
              </select>
              <select
                disabled={!canEdit}
                value={p.importance}
                onChange={(e) =>
                  updateItem(p.intelligence_category_id, { importance: e.target.value })
                }
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
