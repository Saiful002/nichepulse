"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Building2, Loader2 } from "lucide-react";
import AuthShell from "../../../components/auth/AuthShell";
import { apiFetch } from "../../../lib/api-client";
import { useAuth } from "../../../contexts/auth-context";
import { useWorkspace } from "../../../contexts/workspace-context";

const TIMEZONES = [
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "UTC",
  "Europe/London",
  "Asia/Dhaka",
];

const CURRENCIES = ["USD", "CAD", "GBP", "EUR", "AUD"];
const COUNTRIES = [
  { code: "US", label: "United States (US)" },
  { code: "CA", label: "Canada (CA)" },
  { code: "GB", label: "United Kingdom (GB)" },
  { code: "AU", label: "Australia (AU)" },
  { code: "BD", label: "Bangladesh (BD)" },
];

export default function CreateWorkspacePage() {
  const router = useRouter();
  const { user, loading, refreshAuth } = useAuth();
  const { setActiveWorkspace } = useWorkspace();

  const [name, setName] = useState("");
  const [countryCode, setCountryCode] = useState("US");
  const [timezone, setTimezone] = useState("America/New_York");
  const [defaultCurrency, setDefaultCurrency] = useState("USD");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiFetch("/api/v1/organizations", {
        method: "POST",
        body: {
          name,
          country_code: countryCode,
          timezone,
          default_currency: defaultCurrency,
        },
      });
      await refreshAuth();
      setActiveWorkspace(res.organization);
      router.push("/dashboard");
    } catch (err) {
      setError(err.message || "Could not create workspace.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  return (
    <AuthShell
      title="Create your workspace"
      subtitle="Step 1 of 1 — Configure your isolated organization workspace."
    >
      <div className="mb-5 flex items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-xs font-medium text-brand-800">
        <Building2 className="h-4 w-4 shrink-0" />
        <span>You will be assigned as the Owner of this workspace.</span>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {error ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        ) : null}

        <div>
          <label htmlFor="org_name" className="block text-xs font-medium text-slate-700">
            Workspace name
          </label>
          <input
            id="org_name"
            type="text"
            required
            minLength={2}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="GlowLab Skincare Co."
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="country" className="block text-xs font-medium text-slate-700">
              Country
            </label>
            <select
              id="country"
              value={countryCode}
              onChange={(e) => setCountryCode(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            >
              {COUNTRIES.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="currency" className="block text-xs font-medium text-slate-700">
              Default currency
            </label>
            <select
              id="currency"
              value={defaultCurrency}
              onChange={(e) => setDefaultCurrency(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            >
              {CURRENCIES.map((cur) => (
                <option key={cur} value={cur}>
                  {cur}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="timezone" className="block text-xs font-medium text-slate-700">
            Timezone
          </label>
          <select
            id="timezone"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
          >
            {TIMEZONES.map((tz) => (
              <option key={tz} value={tz}>
                {tz}
              </option>
            ))}
          </select>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
        >
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {submitting ? "Creating workspace..." : "Create Workspace"}
        </button>
      </form>
    </AuthShell>
  );
}
