"use client";

import { useCallback, useEffect, useState } from "react";
import { Archive, Globe, Loader2, Plus, Star } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../../lib/permissions";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function MarketsSettingsPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canManage = hasPermission(activeWorkspace, PERMISSIONS.MARKETS_MANAGE);

  const [markets, setMarkets] = useState([]);
  const [countryCode, setCountryCode] = useState("US");
  const [currencyCode, setCurrencyCode] = useState("USD");
  const [languageCode, setLanguageCode] = useState("en-US");
  const [timezone, setTimezone] = useState("America/New_York");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const loadMarkets = useCallback(async () => {
    if (!orgId) return;
    const res = await apiFetch("/api/v1/markets", { organizationId: orgId });
    setMarkets(res.markets || []);
  }, [orgId]);

  useEffect(() => {
    loadMarkets().catch((e) => setError(e.message));
  }, [loadMarkets]);

  async function handleAdd(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch("/api/v1/markets", {
        method: "POST",
        organizationId: orgId,
        body: {
          country_code: countryCode,
          currency_code: currencyCode,
          language_code: languageCode,
          timezone,
        },
      });
      await loadMarkets();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleSetPrimary(id) {
    setError(null);
    try {
      await apiFetch(`/api/v1/markets/${id}/set-primary`, {
        method: "POST",
        organizationId: orgId,
      });
      await loadMarkets();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleArchive(id) {
    if (!window.confirm("Archive this market?")) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/markets/${id}/archive`, {
        method: "POST",
        organizationId: orgId,
      });
      await loadMarkets();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Target Markets</h1>
        <p className="text-xs text-slate-500">
          Configure ISO country, currency, language, and timezone markets for competitor tracking.
        </p>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {canManage ? (
        <form
          onSubmit={handleAdd}
          className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-5"
        >
          <input
            required
            maxLength={2}
            value={countryCode}
            onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
            placeholder="US"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
          />
          <input
            required
            maxLength={3}
            value={currencyCode}
            onChange={(e) => setCurrencyCode(e.target.value.toUpperCase())}
            placeholder="USD"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
          />
          <input
            required
            value={languageCode}
            onChange={(e) => setLanguageCode(e.target.value)}
            placeholder="en-US"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            required
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            placeholder="America/New_York"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-700 px-3 py-2 text-xs font-medium text-white hover:bg-brand-600 disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            Add Market
          </button>
        </form>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        {markets.map((m) => (
          <div key={m.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2.5">
                <Globe className="h-5 w-5 text-brand-700" />
                <div>
                  <div className="flex items-center gap-2 font-semibold text-slate-900">
                    {m.country_code} · {m.currency_code}
                    {m.is_primary ? (
                      <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                        Primary
                      </span>
                    ) : null}
                  </div>
                  <div className="text-xs text-slate-500">
                    {m.language_code} · {m.timezone}
                  </div>
                </div>
              </div>
              {canManage ? (
                <div className="flex items-center gap-1">
                  {!m.is_primary ? (
                    <button
                      type="button"
                      onClick={() => handleSetPrimary(m.id)}
                      className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                      title="Set primary"
                    >
                      <Star className="h-4 w-4" />
                    </button>
                  ) : null}
                  {!m.is_primary ? (
                    <button
                      type="button"
                      onClick={() => handleArchive(m.id)}
                      className="rounded-md p-1.5 text-rose-600 hover:bg-rose-50"
                      title="Archive market"
                    >
                      <Archive className="h-4 w-4" />
                    </button>
                  ) : null}
                </div>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
