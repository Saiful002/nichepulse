"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { KeyRound, Loader2, LogOut, Monitor, Trash2 } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { useAuth } from "../../../../contexts/auth-context";

export default function SecuritySettingsPage() {
  const router = useRouter();
  const { logoutAll } = useAuth();

  const [sessions, setSessions] = useState([]);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const res = await apiFetch("/api/v1/auth/sessions");
      setSessions(res.sessions || []);
    } catch (err) {
      setError(err.message || "Unable to load active sessions.");
    } finally {
      setLoadingSessions(false);
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  async function handleChangePassword(e) {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    if (newPassword.length < 15) {
      setError("New password must be at least 15 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/auth/change-password", {
        method: "POST",
        body: {
          current_password: currentPassword,
          new_password: newPassword,
        },
      });
      router.replace("/login");
    } catch (err) {
      setError(err.message || "Could not change password.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevokeSession(sessionId, isCurrent) {
    if (!window.confirm("Revoke this session?")) return;
    try {
      await apiFetch(`/api/v1/auth/sessions/${sessionId}`, { method: "DELETE" });
      if (isCurrent) {
        router.replace("/login");
      } else {
        setFeedback("Session revoked.");
        await loadSessions();
      }
    } catch (err) {
      setError(err.message || "Could not revoke session.");
    }
  }

  async function handleLogoutAll() {
    if (!window.confirm("Sign out of all active devices and sessions?")) return;
    await logoutAll();
    router.replace("/login");
  }

  return (
    <div className="space-y-6">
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

      <div className="max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <KeyRound className="h-4 w-4 text-brand-700" />
          Change Password
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Changing your password revokes all active sessions and requires signing in again.
        </p>

        <form onSubmit={handleChangePassword} className="mt-4 space-y-4">
          <div>
            <label htmlFor="cur_pw" className="block text-xs font-medium text-slate-700">
              Current password
            </label>
            <input
              id="cur_pw"
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="new_pw" className="block text-xs font-medium text-slate-700">
              New passphrase (15+ characters)
            </label>
            <input
              id="new_pw"
              type="password"
              required
              minLength={15}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="confirm_pw" className="block text-xs font-medium text-slate-700">
              Confirm new passphrase
            </label>
            <input
              id="confirm_pw"
              type="password"
              required
              minLength={15}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Update Password
          </button>
        </form>
      </div>

      <div className="max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Active Sessions</h2>
            <p className="text-xs text-slate-500">
              Review devices signed in to your account and revoke sessions at any time.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLogoutAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out All Devices
          </button>
        </div>

        {loadingSessions ? (
          <div className="py-6 text-center text-sm text-slate-500">Loading sessions...</div>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {sessions.map((s) => (
              <div key={s.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                <div className="flex items-start gap-2.5">
                  <Monitor className="mt-0.5 h-4 w-4 text-slate-400" />
                  <div>
                    <div className="flex items-center gap-2 font-medium text-slate-900">
                      <span className="max-w-xs truncate">
                        {s.user_agent_summary || "Browser session"}
                      </span>
                      {s.is_current ? (
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                          Current
                        </span>
                      ) : null}
                    </div>
                    <div className="text-xs text-slate-500">
                      Created {new Date(s.created_at).toLocaleString()} · Last used{" "}
                      {new Date(s.last_used_at).toLocaleString()}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleRevokeSession(s.id, s.is_current)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Revoke
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
