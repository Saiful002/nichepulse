"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CreditCard,
  ExternalLink,
  Loader2,
  RefreshCw,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";
import {
  BillingWarning,
  PlanBadge,
  UsageProgress,
} from "../../../components/billing/BillingComponents";

export default function BillingDashboardPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canManage = hasPermission(activeWorkspace, PERMISSIONS.BILLING_MANAGE);

  const [subData, setSubData] = useState(null);
  const [usage, setUsage] = useState(null);
  const [plans, setPlans] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busyPlan, setBusyPlan] = useState(null);

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const [sRes, uRes, pRes, iRes, payRes] = await Promise.all([
        apiFetch("/api/v1/billing/subscription", { organizationId: orgId }),
        apiFetch("/api/v1/billing/usage", { organizationId: orgId }),
        apiFetch("/api/v1/billing/plans"),
        apiFetch("/api/v1/billing/invoices", { organizationId: orgId }),
        apiFetch("/api/v1/billing/payments", { organizationId: orgId }),
      ]);
      setSubData(sRes);
      setUsage(uRes.usage || null);
      setPlans(pRes.plans || []);
      setInvoices(iRes.invoices || []);
      setPayments(payRes.payments || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleSelectPlan(planCode) {
    setBusyPlan(planCode);
    setError(null);
    setNotice(null);
    try {
      if (subData?.has_subscription && subData?.subscription?.normalized_status === "active") {
        const prev = await apiFetch("/api/v1/billing/subscription/change-preview", {
          method: "POST",
          organizationId: orgId,
          body: { target_plan_code: planCode, billing_interval: "monthly" },
        });
        const p = prev.preview;
        const ok = window.confirm(
          `Confirm ${p.change_type} from ${p.current_plan} to ${p.target_plan} ($${(
            p.target_amount_minor / 100
          ).toFixed(2)}/mo, effective ${p.effective_timing.replace(/_/g, " ")})?`
        );
        if (!ok) return;
        await apiFetch("/api/v1/billing/subscription/change-plan", {
          method: "POST",
          organizationId: orgId,
          body: { target_plan_code: planCode, billing_interval: "monthly", confirm: true },
        });
        setNotice(`Plan ${p.change_type} processed cleanly.`);
        await loadAll();
      } else {
        const res = await apiFetch("/api/v1/billing/checkout", {
          method: "POST",
          organizationId: orgId,
          body: { plan_code: planCode, billing_interval: "monthly" },
        });
        if (res.checkout?.checkout_url) {
          window.location.href = res.checkout.checkout_url;
        }
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyPlan(null);
    }
  }

  async function handleOpenPortal() {
    setError(null);
    try {
      const res = await apiFetch("/api/v1/billing/portal", {
        method: "POST",
        organizationId: orgId,
      });
      if (res.portal?.portal_url) window.open(res.portal.portal_url, "_blank", "noopener");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCancel() {
    if (!window.confirm("Schedule subscription cancellation at the end of the current period?"))
      return;
    setError(null);
    try {
      await apiFetch("/api/v1/billing/subscription/cancel", {
        method: "POST",
        organizationId: orgId,
        body: { at_period_end: true },
      });
      setNotice("Cancellation scheduled at end of billing period. Existing data is preserved.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleReactivate() {
    setError(null);
    try {
      await apiFetch("/api/v1/billing/subscription/reactivate", {
        method: "POST",
        organizationId: orgId,
      });
      setNotice("Subscription reactivated.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  const sub = subData?.subscription;
  const ent = subData?.entitlements;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Subscription, Billing &amp; Usage
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage your SignalIntel plan, monitor resource quotas, and download invoices.
          </p>
        </div>
        <div className="flex items-center gap-2">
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
              onClick={handleOpenPortal}
              className="inline-flex items-center gap-1.5 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-800 hover:bg-brand-100"
            >
              <CreditCard className="h-3.5 w-3.5" />
              Billing Portal
              <ExternalLink className="h-3 w-3" />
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
      {sub?.normalized_status === "past_due" ? (
        <BillingWarning
          message={`Your last payment failed. Update your payment method before ${
            sub.grace_period_end?.slice(0, 10) || "grace period ends"
          } to maintain uninterrupted access.`}
        />
      ) : null}

      {loading ? (
        <div className="flex justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
        </div>
      ) : (
        <>
          {/* Current Subscription Card */}
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-xs font-medium text-slate-500">Active Entitlement Tier</div>
                <div className="mt-1 flex flex-wrap items-center gap-2.5">
                  <span className="text-xl font-bold text-slate-900">
                    {ent?.plan_name || "No Active Plan"}
                  </span>
                  <PlanBadge planName={ent?.plan_name} status={ent?.subscription_status} />
                </div>
                {sub ? (
                  <div className="mt-1.5 text-xs text-slate-500">
                    ${(sub.amount_minor / 100).toFixed(2)} {sub.currency}/{sub.billing_interval}
                    {sub.current_period_end
                      ? ` • Period ends ${sub.current_period_end.slice(0, 10)}`
                      : ""}
                  </div>
                ) : (
                  <div className="mt-1.5 text-xs text-slate-500">
                    No paid subscription attached. Select a plan below to start sandbox checkout.
                  </div>
                )}
              </div>
              {canManage && sub ? (
                <div className="flex items-center gap-2">
                  {sub.normalized_status === "cancellation_scheduled" ? (
                    <button
                      type="button"
                      onClick={handleReactivate}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Reactivate
                    </button>
                  ) : sub.normalized_status === "active" ? (
                    <button
                      type="button"
                      onClick={handleCancel}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Cancel at Period End
                    </button>
                  ) : null}
                </div>
              ) : null}
            </div>
          </div>

          {/* Live Usage Dashboard */}
          {usage ? (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Resource Limits &amp; Periodic Quotas
                </h2>
                <span className="text-xs text-slate-500">
                  Resets {usage.billing_period_end?.slice(0, 10)}
                </span>
              </div>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <UsageProgress label="Active Competitors" {...usage.resources.competitors} />
                <UsageProgress
                  label="AI-Discovered Competitors"
                  {...usage.resources.auto_competitors}
                />
                <UsageProgress
                  label="On-Demand Intelligence Runs"
                  {...usage.periodic_quotas.on_demand_analysis}
                />
                <UsageProgress
                  label="Reports Generated"
                  {...usage.periodic_quotas.reports_generated}
                />
                <UsageProgress label="Active Markets" {...usage.resources.markets} />
                <UsageProgress
                  label="Active Report Schedules"
                  {...usage.resources.active_report_schedules}
                />
              </div>
            </div>
          ) : null}

          {/* Available Plans */}
          <div>
            <h2 className="mb-3 text-sm font-semibold text-slate-900">Available Plans</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              {plans.map((p) => {
                const monthly = (p.prices || []).find((pr) => pr.billing_interval === "monthly");
                const dollars = monthly ? (monthly.amount_minor / 100).toFixed(0) : "0";
                const isCurrent = ent?.plan_code === p.code;
                return (
                  <div
                    key={p.id}
                    className={`flex flex-col justify-between rounded-xl border bg-white p-4 ${
                      isCurrent ? "border-brand-600 ring-1 ring-brand-600" : "border-slate-200"
                    }`}
                  >
                    <div>
                      <div className="text-sm font-bold text-slate-900">{p.name}</div>
                      <div className="mt-1 text-2xl font-bold text-slate-900">
                        ${dollars}
                        <span className="text-xs font-normal text-slate-500">/mo</span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">{p.description}</p>
                      <div className="mt-3 space-y-1 text-[11px] text-slate-600">
                        <div>Competitors: {p.limits?.competitors_per_workspace}</div>
                        <div>AI Runs / mo: {p.limits?.on_demand_analysis_per_period}</div>
                        <div>Reports / mo: {p.limits?.reports_per_period}</div>
                      </div>
                    </div>
                    {canManage ? (
                      <button
                        type="button"
                        disabled={isCurrent || busyPlan === p.code}
                        onClick={() => handleSelectPlan(p.code)}
                        className="mt-4 w-full rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800 disabled:bg-slate-200 disabled:text-slate-500"
                      >
                        {isCurrent ? "Current Plan" : busyPlan === p.code ? "Working..." : `Choose ${p.name}`}
                      </button>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Invoices & Payments */}
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">Invoices ({invoices.length})</h2>
              {invoices.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No invoices synchronized yet.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 text-xs">
                  {invoices.map((inv) => (
                    <li key={inv.id} className="flex items-center justify-between py-2">
                      <div>
                        <div className="font-medium text-slate-800">{inv.invoice_number}</div>
                        <div className="text-[11px] text-slate-400">{inv.created_at.slice(0, 10)}</div>
                      </div>
                      <div className="text-right">
                        <div className="font-semibold">
                          ${(inv.total_minor / 100).toFixed(2)} {inv.currency}
                        </div>
                        <div className="capitalize text-emerald-700">{inv.status}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Payment History ({payments.length})
              </h2>
              {payments.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No payment records yet.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 text-xs">
                  {payments.map((pay) => (
                    <li key={pay.id} className="flex items-center justify-between py-2">
                      <div>
                        <div className="font-medium capitalize text-slate-800">
                          {pay.payment_status.replace(/_/g, " ")}
                        </div>
                        <div className="text-[11px] text-slate-400">{pay.created_at.slice(0, 10)}</div>
                      </div>
                      <div className="font-semibold">
                        ${(pay.amount_minor / 100).toFixed(2)} {pay.currency}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
