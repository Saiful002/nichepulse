"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Clock, Loader2 } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function CheckoutSuccessPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const [status, setStatus] = useState("checking");
  const [planName, setPlanName] = useState("");

  useEffect(() => {
    if (!orgId) return;
    let active = true;
    apiFetch("/api/v1/billing/subscription", { organizationId: orgId })
      .then((res) => {
        if (!active) return;
        const st = res.subscription?.normalized_status;
        setPlanName(res.entitlements?.plan_name || "");
        setStatus(st === "active" || st === "trialing" ? "active" : "pending");
      })
      .catch(() => {
        if (active) setStatus("pending");
      });
    return () => {
      active = false;
    };
  }, [orgId]);

  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center">
      {status === "checking" ? (
        <Loader2 className="mx-auto h-8 w-8 animate-spin text-brand-700" />
      ) : status === "active" ? (
        <>
          <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" />
          <h1 className="mt-3 text-xl font-bold text-slate-900">Subscription Active</h1>
          <p className="mt-2 text-sm text-slate-600">
            Your <strong>{planName}</strong> subscription has been confirmed by our payment
            provider and your entitlements are active.
          </p>
        </>
      ) : (
        <>
          <Clock className="mx-auto h-10 w-10 text-amber-500" />
          <h1 className="mt-3 text-xl font-bold text-slate-900">
            Payment Confirmation Pending
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Checkout finished. SignalIntel is waiting for verified webhook confirmation before
            activating paid entitlements.
          </p>
        </>
      )}
      <Link
        href="/dashboard/billing"
        className="mt-6 inline-flex rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
      >
        Return to Billing Dashboard
      </Link>
    </div>
  );
}
