"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, MailOpen } from "lucide-react";
import AuthShell from "../../../components/auth/AuthShell";
import { apiFetch } from "../../../lib/api-client";
import { useAuth } from "../../../contexts/auth-context";
import { useWorkspace } from "../../../contexts/workspace-context";

function AcceptInvitationContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const { user, loading, refreshAuth } = useAuth();
  const { setActiveWorkspace } = useWorkspace();

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [acceptedOrg, setAcceptedOrg] = useState(null);

  async function handleAccept() {
    if (!token) {
      setError("Invitation token is missing.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiFetch("/api/v1/invitations/accept", {
        method: "POST",
        body: { token },
      });
      await refreshAuth();
      setActiveWorkspace(res.organization);
      setAcceptedOrg(res.organization);
      setTimeout(() => router.push("/dashboard"), 900);
    } catch (err) {
      setError(err.message || "Unable to accept this invitation.");
    } finally {
      setSubmitting(false);
    }
  }

  const returnTo = encodeURIComponent(`/accept-invitation?token=${token}`);

  return (
    <AuthShell
      title="Workspace Invitation"
      subtitle="Accept your invitation to join a SignalIntel organization workspace."
    >
      {acceptedOrg ? (
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <p className="text-sm text-slate-700">
            You have joined <strong>{acceptedOrg.name}</strong>. Redirecting to your dashboard...
          </p>
        </div>
      ) : loading ? (
        <div className="flex justify-center py-6">
          <Loader2 className="h-5 w-5 animate-spin text-brand-700" />
        </div>
      ) : !user ? (
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-50 text-brand-700">
            <MailOpen className="h-6 w-6" />
          </div>
          <p className="text-sm text-slate-600">
            Sign in or register with the exact email address that received this invitation to
            accept it.
          </p>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <Link
              href={`/login?next=${returnTo}`}
              className="inline-flex items-center justify-center rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600"
            >
              Sign In
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              Create Account
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {error ? (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
              {error}
            </div>
          ) : null}

          <p className="text-sm text-slate-600">
            Signed in as <strong className="text-slate-900">{user.email}</strong>. Click below to
            confirm and join the workspace.
          </p>

          <button
            type="button"
            onClick={handleAccept}
            disabled={submitting || !token}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Accept Invitation
          </button>
        </div>
      )}
    </AuthShell>
  );
}

export default function AcceptInvitationPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-slate-50" />}>
      <AcceptInvitationContent />
    </Suspense>
  );
}
