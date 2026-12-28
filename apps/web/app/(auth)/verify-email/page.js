"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, MailCheck, ShieldAlert } from "lucide-react";
import AuthShell from "../../../components/auth/AuthShell";
import { apiFetch } from "../../../lib/api-client";

function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const initialEmail = searchParams.get("email") || "";

  const [email, setEmail] = useState(initialEmail);
  const [status, setStatus] = useState(token ? "ready_to_confirm" : "instructions");
  const [message, setMessage] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  async function handleVerify() {
    if (!token) return;
    setSubmitting(true);
    setMessage("");
    try {
      await apiFetch("/api/v1/auth/verify-email", {
        method: "POST",
        body: { token },
        skipRefresh: true,
      });
      setStatus("verified");
      setMessage("Your email address has been verified. You can now sign in.");
    } catch {
      setStatus("error");
      setMessage("This verification link is invalid or has expired.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend(e) {
    e.preventDefault();
    if (!email || cooldown > 0) return;
    setSubmitting(true);
    setMessage("");
    try {
      const res = await apiFetch("/api/v1/auth/resend-verification", {
        method: "POST",
        body: { email },
        skipRefresh: true,
      });
      setMessage(res.message);
      setCooldown(60);
    } catch (err) {
      setMessage(err.message || "Unable to resend verification email right now.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      title="Verify your email address"
      subtitle="Email verification is required before creating or accessing workspaces."
      footer={
        <Link href="/login" className="font-medium text-brand-700 hover:text-brand-600">
          Return to Sign In
        </Link>
      }
    >
      {status === "verified" ? (
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <p className="text-sm text-slate-700">{message}</p>
          <Link
            href="/login"
            className="inline-flex w-full items-center justify-center rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
          >
            Continue to Sign In
          </Link>
        </div>
      ) : status === "ready_to_confirm" ? (
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-50 text-brand-700">
            <MailCheck className="h-6 w-6" />
          </div>
          <p className="text-sm text-slate-600">
            Click below to confirm your email address and activate your SignalIntel account.
          </p>
          <button
            type="button"
            onClick={handleVerify}
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Confirm Email Address
          </button>
        </div>
      ) : (
        <div className="space-y-5">
          {status === "error" ? (
            <div className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{message}</span>
            </div>
          ) : (
            <p className="text-sm text-slate-600">
              Check your inbox for a verification link. In local development, open Mailpit at{" "}
              <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">
                http://localhost:8025
              </code>
              .
            </p>
          )}

          {message && status !== "error" ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">
              {message}
            </div>
          ) : null}

          <form onSubmit={handleResend} className="space-y-3 border-t border-slate-100 pt-4">
            <label htmlFor="resend_email" className="block text-xs font-medium text-slate-700">
              Need a new verification link?
            </label>
            <input
              id="resend_email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="alex@skincarebrand.com"
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            />
            <button
              type="submit"
              disabled={submitting || cooldown > 0}
              className="inline-flex w-full items-center justify-center rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-60"
            >
              {cooldown > 0 ? `Resend available in ${cooldown}s` : "Resend Verification Email"}
            </button>
          </form>
        </div>
      )}
    </AuthShell>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-slate-50" />}>
      <VerifyEmailContent />
    </Suspense>
  );
}
