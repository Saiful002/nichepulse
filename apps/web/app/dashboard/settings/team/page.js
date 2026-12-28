"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, MailPlus, Trash2, UserX } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../../lib/permissions";
import { useAuth } from "../../../../contexts/auth-context";
import { useWorkspace } from "../../../../contexts/workspace-context";

export default function TeamSettingsPage() {
  const { user } = useAuth();
  const { activeWorkspace } = useWorkspace();

  const [members, setMembers] = useState([]);
  const [invitations, setInvitations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);

  const canInvite = hasPermission(activeWorkspace, PERMISSIONS.MEMBERS_INVITE);
  const canUpdateRole = hasPermission(activeWorkspace, PERMISSIONS.MEMBERS_UPDATE_ROLE);
  const canRemove = hasPermission(activeWorkspace, PERMISSIONS.MEMBERS_REMOVE);
  const canRevokeInvite = hasPermission(activeWorkspace, PERMISSIONS.INVITATIONS_REVOKE);
  const isOwner = activeWorkspace?.current_user_role === "owner";

  const loadTeam = useCallback(async () => {
    if (!activeWorkspace?.id) return;
    setLoading(true);
    try {
      const [mRes, iRes] = await Promise.all([
        apiFetch(`/api/v1/organizations/${activeWorkspace.id}/members`, {
          organizationId: activeWorkspace.id,
        }),
        apiFetch(`/api/v1/organizations/${activeWorkspace.id}/invitations`, {
          organizationId: activeWorkspace.id,
        }),
      ]);
      setMembers(mRes.members || []);
      setInvitations(iRes.invitations || []);
    } catch (err) {
      setError(err.message || "Unable to load team members.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace?.id]);

  useEffect(() => {
    loadTeam();
  }, [loadTeam]);

  async function handleInvite(e) {
    e.preventDefault();
    if (!activeWorkspace) return;
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/organizations/${activeWorkspace.id}/invitations`, {
        method: "POST",
        organizationId: activeWorkspace.id,
        body: { email: inviteEmail, role: inviteRole },
      });
      setInviteEmail("");
      setFeedback("Invitation sent.");
      await loadTeam();
    } catch (err) {
      setError(err.message || "Could not send invitation.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRoleChange(memberId, newRole) {
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/organizations/${activeWorkspace.id}/members/${memberId}`, {
        method: "PATCH",
        organizationId: activeWorkspace.id,
        body: { role: newRole },
      });
      setFeedback("Member role updated.");
      await loadTeam();
    } catch (err) {
      setError(err.message || "Could not update member role.");
    }
  }

  async function handleRemoveMember(memberId, memberName) {
    if (!window.confirm(`Remove ${memberName} from this workspace?`)) return;
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/organizations/${activeWorkspace.id}/members/${memberId}`, {
        method: "DELETE",
        organizationId: activeWorkspace.id,
      });
      setFeedback("Member removed.");
      await loadTeam();
    } catch (err) {
      setError(err.message || "Could not remove member.");
    }
  }

  async function handleRevokeInvitation(invitationId) {
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/organizations/${activeWorkspace.id}/invitations/${invitationId}`, {
        method: "DELETE",
        organizationId: activeWorkspace.id,
      });
      setFeedback("Invitation revoked.");
      await loadTeam();
    } catch (err) {
      setError(err.message || "Could not revoke invitation.");
    }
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

      {canInvite ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <MailPlus className="h-4 w-4 text-brand-700" />
            Invite Team Member
          </div>
          <form onSubmit={handleInvite} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="teammate@brand.com"
              className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 shadow-sm focus:border-brand-600 focus:outline-none"
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="member">Member</option>
              <option value="reviewer">Reviewer</option>
              {isOwner ? <option value="admin">Admin</option> : null}
            </select>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
            >
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Send Invite
            </button>
          </form>
        </div>
      ) : null}

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Active Members</h2>
        {loading ? (
          <div className="py-6 text-center text-sm text-slate-500">Loading members...</div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4">Name</th>
                  <th className="py-2.5 pr-4">Email</th>
                  <th className="py-2.5 pr-4">Role</th>
                  <th className="py-2.5 pr-4">Joined</th>
                  <th className="py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {members.map((m) => {
                  const isTargetOwner = m.role === "owner";
                  const isSelf = m.user_id === user?.id;
                  const canEditThis =
                    canUpdateRole && !isTargetOwner && !isSelf && (isOwner || m.role !== "admin");
                  const canRemoveThis =
                    canRemove && !isTargetOwner && !isSelf && (isOwner || m.role !== "admin");

                  return (
                    <tr key={m.id}>
                      <td className="py-3 pr-4 font-medium text-slate-900">{m.full_name}</td>
                      <td className="py-3 pr-4 text-slate-600">{m.email}</td>
                      <td className="py-3 pr-4">
                        {canEditThis ? (
                          <select
                            value={m.role}
                            onChange={(e) => handleRoleChange(m.id, e.target.value)}
                            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs capitalize"
                          >
                            <option value="member">Member</option>
                            <option value="reviewer">Reviewer</option>
                            {isOwner ? <option value="admin">Admin</option> : null}
                          </select>
                        ) : (
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-700">
                            {m.role}
                          </span>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-xs text-slate-500">
                        {new Date(m.joined_at).toLocaleDateString()}
                      </td>
                      <td className="py-3 text-right">
                        {canRemoveThis ? (
                          <button
                            type="button"
                            onClick={() => handleRemoveMember(m.id, m.full_name)}
                            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
                          >
                            <UserX className="h-3.5 w-3.5" />
                            Remove
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Invitations</h2>
        {invitations.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">No invitations sent yet.</p>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {invitations.map((inv) => (
              <div
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
              >
                <div>
                  <div className="font-medium text-slate-900">{inv.email}</div>
                  <div className="text-xs text-slate-500">
                    Role: <span className="capitalize">{inv.role}</span> · Status:{" "}
                    <span className="capitalize">{inv.status}</span> · Expires{" "}
                    {new Date(inv.expires_at).toLocaleDateString()}
                  </div>
                </div>
                {inv.status === "pending" && canRevokeInvite ? (
                  <button
                    type="button"
                    onClick={() => handleRevokeInvitation(inv.id)}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Revoke
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
