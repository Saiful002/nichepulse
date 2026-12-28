"use client";

import Link from "next/link";
import BrandMark from "../BrandMark";

export default function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <Link href="/" aria-label="SignalIntel Home" className="inline-flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-700 text-white shadow-sm">
              <BrandMark className="h-5 w-5" />
            </div>
            <span className="text-xl font-semibold tracking-tight text-slate-900">
              SignalIntel
            </span>
          </Link>
          <h1 className="mt-6 text-2xl font-semibold tracking-tight text-slate-900">
            {title}
          </h1>
          {subtitle ? <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p> : null}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          {children}
        </div>

        {footer ? (
          <div className="mt-6 text-center text-sm text-slate-600">{footer}</div>
        ) : null}
      </div>
    </div>
  );
}
