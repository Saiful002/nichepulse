"use client";

import Link from "next/link";
import { XCircle } from "lucide-react";

export default function CheckoutCancelPage() {
  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center">
      <XCircle className="mx-auto h-10 w-10 text-slate-400" />
      <h1 className="mt-3 text-xl font-bold text-slate-900">Checkout Cancelled</h1>
      <p className="mt-2 text-sm text-slate-600">
        No charges were made and no subscription was activated. You can select a plan again at any
        time.
      </p>
      <Link
        href="/dashboard/billing"
        className="mt-6 inline-flex rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
      >
        Return to Billing
      </Link>
    </div>
  );
}
