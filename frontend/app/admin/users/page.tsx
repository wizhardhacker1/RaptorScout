"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Trial = {
  active: boolean;
  expired: boolean;
  label?: string;
  days?: number | null;
  application_limit?: number | null;
  days_left?: number | null;
  applications_left?: number | null;
};

type Row = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  disabled: boolean;
  mfa_enabled: boolean;
  trial: Trial;
};

function trialLabel(trial: Trial) {
  if (trial.label) return trial.label;
  if (trial.expired) return "Trial expired";
  if (trial.active) return "Trial active";
  return "No trial";
}

export default function AdminUsersPage() {
  const [users, setUsers] = useState<Row[]>([]);
  const [staffRole, setStaffRole] = useState("");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [trial, setTrial] = useState("");
  const [note, setNote] = useState("");
  const [toast, setToast] = useState("");
  const [drafts, setDrafts] = useState<Record<string, { days: string; applications: string }>>({});

  function draftFor(user: Row) {
    if (drafts[user.id]) return drafts[user.id];
    return {
      days: user.trial.days ? String(user.trial.days) : "14",
      applications: user.trial.application_limit ? String(user.trial.application_limit) : "20",
    };
  }

  async function load(next = { q: query, role, status, trial }) {
    const params = new URLSearchParams();
    if (next.q) params.set("q", next.q);
    if (next.role) params.set("role", next.role);
    if (next.status) params.set("status", next.status);
    if (next.trial) params.set("trial", next.trial);
    const data = await api<{ users: Row[]; staff_role: string }>(`/api/admin/users?${params.toString()}`);
    setUsers(data.users);
    setStaffRole(data.staff_role);
    setDrafts({});
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load({ q: "", role: "", status: "", trial: "" }).catch((err) => setNote(err instanceof Error ? err.message : "Unable to load users"));
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 3500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  async function act(path: string, body?: object) {
    try {
      const res = await api<{ temporary_password?: string }>(path, {
        method: "POST",
        body: JSON.stringify(body || {}),
      });
      if (res.temporary_password) setNote(`Temporary password: ${res.temporary_password}`);
      else setNote("");
      await load();
      return res;
    } catch (err) {
      setNote(err instanceof Error ? err.message : "The change could not be saved.");
      setToast("");
      return null;
    }
  }

  async function onSearch(e: FormEvent) {
    e.preventDefault();
    await load();
  }

  return (
    <Shell>
      <h1 className="font-display text-4xl">Users</h1>
      <form onSubmit={onSearch} className="mt-6 space-y-4">
        <label className="block text-sm text-mute">
          Search
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="mt-2 block w-full rounded-2xl border border-raised bg-surface px-4 py-3 text-base text-ink"
            placeholder="Name or email"
          />
        </label>
        <div className="grid gap-3 md:grid-cols-4">
          <label className="text-sm text-mute">
            Role
            <select value={role} onChange={(e) => setRole(e.target.value)} className="mt-1 block w-full px-3 py-2">
              <option value="">All roles</option>
              <option value="user">User</option>
              <option value="support">Support</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <label className="text-sm text-mute">
            Status
            <select value={status} onChange={(e) => setStatus(e.target.value)} className="mt-1 block w-full px-3 py-2">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="disabled">Disabled</option>
            </select>
          </label>
          <label className="text-sm text-mute">
            Trial
            <select value={trial} onChange={(e) => setTrial(e.target.value)} className="mt-1 block w-full px-3 py-2">
              <option value="">All trials</option>
              <option value="none">No trial</option>
              <option value="active">Trial active</option>
              <option value="expired">Trial expired</option>
            </select>
          </label>
          <button className="self-end rounded-full bg-ink text-bg px-4 py-2">Search</button>
        </div>
      </form>
      {staffRole === "admin" && (
        <p className="mt-4 text-sm text-mute">
          Support can search users, reset a password or MFA, view billing, export invoices, and mark an invoice paid or disputed. Support cannot change roles, disable accounts, grant trials, change billing settings, waive or discount invoices, or open System.
        </p>
      )}
      {note && <p className="mt-4 text-sm">{note}</p>}
      {toast && (
        <p className="fixed bottom-6 right-6 z-20 rounded-2xl bg-ink px-4 py-3 text-sm text-bg" role="status">
          {toast}
        </p>
      )}
      <div className="mt-6 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-mute">
            <tr>
              <th className="py-2 pr-3">Name</th>
              <th className="py-2 pr-3">Email</th>
              <th className="py-2 pr-3">Role</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3">Trial</th>
              <th className="py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => {
              const draft = draftFor(user);
              return (
                <tr key={user.id} className="border-t border-raised align-top">
                  <td className="py-4 pr-3">{user.full_name || "—"}</td>
                  <td className="py-4 pr-3">{user.email}</td>
                  <td className="py-4 pr-3">
                    <span className="rounded-full border border-raised px-2 py-0.5 text-xs uppercase tracking-wide">{user.role}</span>
                    {staffRole === "admin" && (
                      <select
                        className="mt-2 block px-2 py-1"
                        value={user.role}
                        title="Support can list users, reset passwords and MFA, and mark invoices paid or disputed. Support cannot change roles, disable accounts, grant trials, edit billing settings, waive invoices, or open System."
                        onChange={async (e) => {
                          const next = e.target.value;
                          if (next === user.role) return;
                          const ok = window.confirm(`Change ${user.email} from ${user.role} to ${next}?`);
                          if (!ok) {
                            e.target.value = user.role;
                            return;
                          }
                          await act(`/api/admin/users/${user.id}/role`, { role: next });
                        }}
                      >
                        <option value="user">User</option>
                        <option value="support">Support</option>
                        <option value="admin">Admin</option>
                      </select>
                    )}
                  </td>
                  <td className="py-4 pr-3">
                    {user.disabled ? "Disabled" : "Active"}
                    <div className="text-mute">MFA {user.mfa_enabled ? "on" : "off"}</div>
                  </td>
                  <td className="py-4 pr-3">{trialLabel(user.trial)}</td>
                  <td className="py-4 space-y-3">
                    <div className="flex flex-wrap gap-3">
                      {staffRole === "admin" && (
                        <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/${user.disabled ? "enable" : "disable"}`)}>
                          {user.disabled ? "Enable account" : "Disable account"}
                        </button>
                      )}
                      <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-password`)}>Reset password</button>
                      <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-mfa`)}>Reset MFA</button>
                    </div>
                    {staffRole === "admin" && (
                      <div className="flex flex-wrap items-end gap-3">
                        <label className="text-xs text-mute">
                          Trial days
                          <input
                            value={draft.days}
                            onChange={(e) => setDrafts((current) => ({ ...current, [user.id]: { ...draft, days: e.target.value } }))}
                            className="mt-1 block w-24 px-2 py-1"
                            inputMode="numeric"
                          />
                        </label>
                        <label className="text-xs text-mute">
                          Trial applications
                          <input
                            value={draft.applications}
                            onChange={(e) => setDrafts((current) => ({ ...current, [user.id]: { ...draft, applications: e.target.value } }))}
                            className="mt-1 block w-28 px-2 py-1"
                            inputMode="numeric"
                          />
                        </label>
                        <button
                          className="rounded-full bg-ink text-bg px-3 py-1.5"
                          onClick={async () => {
                            const days = Number(draft.days);
                            const applications = Number(draft.applications);
                            if (!Number.isInteger(days) || days < 1 || !Number.isInteger(applications) || applications < 1) {
                              setNote("Enter trial days and trial applications as whole numbers of at least 1.");
                              setToast("");
                              return;
                            }
                            const saved = await act(`/api/admin/users/${user.id}/trial`, { days, applications });
                            if (saved) setToast(`Trial saved for ${user.email}.`);
                          }}
                        >
                          Save trial
                        </button>
                        <button
                          className="underline"
                          onClick={async () => {
                            const ended = await act(`/api/admin/users/${user.id}/trial/end`);
                            if (ended) setToast(`Trial ended for ${user.email}.`);
                          }}
                        >
                          End trial
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {users.length === 0 && <p className="mt-4 text-sm text-mute">No users match this search.</p>}
      </div>
    </Shell>
  );
}
