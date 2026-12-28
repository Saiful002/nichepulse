"use client";

import { useEffect, useState } from "react";
import { Loader2, Lock } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../../lib/permissions";
import { useAuth } from "../../../../contexts/auth-context";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function WorkspaceSettingsPage() {
  const { refreshAuth } = useAuth();
  const { activeWorkspace, setActiveWorkspace } = useWorkspace();

  const [name, setName] = useState("");
  const [countryCode, setCountryCode] = useState("US");
  const [timezone, setTimezone] = useState("America/New_York");
  const [defaultCurrency, setDefaultCurrency] = useState("USD");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);

  const canEdit = hasPermission(activeWorkspace, PERMISSIONS.ORGANIZATION_UPDATE);

  useEffect(() => {
    if (activeWorkspace) {
      setName(activeWorkspace.name || "");
      setCountryCode(activeWorkspace.country_code || "US");
      setTimezone(activeWorkspace.timezone || "America/New_York");
      setDefaultCurrency(activeWorkspace.default_currency || "USD");
    }
  }, [activeWorkspace]);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!activeWorkspace || !canEdit) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/organizations/${activeWorkspace.id}`, {
        method: "PATCH",
        organizationId: activeWorkspace.id,
        body: {
          name,
          country_code: countryCode,
          timezone,
          default_currency: defaultCurrency,
        },
      });
      setActiveWorkspace(res.organization);
      await refreshAuth();
      setMessage("Workspace settings saved.");
    } catch (err) {
      setError(err.message || "Could not update workspace.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Workspace Settings</h1>
          <p className="mt-1 text-sm text-slate-500">
            Configure organization details, region, and reporting defaults.
          </p>
        </div>
        {!canEdit ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
            <Lock className="h-3.5 w-3.5" />
            Read-only
          </span>
        ) : null}
      </div>

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        {message ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800">
            {message}
          </div>
        ) : null}
        {error ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Workspace slug</label>
            <div className="mt-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-600">
              {activeWorkspace?.slug || "—"}
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Your role</label>
            <div className="mt-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm capitalize text-slate-600">
              {activeWorkspace?.current_user_role || "—"}
            </div>
          </div>
        </div>

        <div>
          <label htmlFor="ws_name" className="block text-xs font-medium text-slate-700">
            Workspace name
          </label>
          <input
            id="ws_name"
            type="text"
            required
            disabled={!canEdit}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 shadow-sm disabled:bg-slate-50 disabled:text-slate-500"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="ws_country" className="block text-xs font-medium text-slate-700">
              Country (ISO-2)
            </label>
            <input
              id="ws_country"
              type="text"
              maxLength={2}
              disabled={!canEdit}
              value={countryCode}
              onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm uppercase text-slate-900 shadow-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label htmlFor="ws_currency" className="block text-xs font-medium text-slate-700">
              Currency (ISO-3)
            </label>
            <input
              id="ws_currency"
              type="text"
              maxLength={3}
              disabled={!canEdit}
              value={defaultCurrency}
              onChange={(e) => setDefaultCurrency(e.target.value.toUpperCase())}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm uppercase text-slate-900 shadow-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label htmlFor="ws_tz" className="block text-xs font-medium text-slate-700">
              Timezone
            </label>
            <input
              id="ws_tz"
              type="text"
              disabled={!canEdit}
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 shadow-sm disabled:bg-slate-50"
            />
          </div>
        </div>

        {canEdit ? (
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Save Workspace
          </button>
        ) : null}
      </form>
    </div>
  );
}
