"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  disabled: boolean;
  mfa_enabled: boolean;
  trial: { active: boolean; expired: boolean };
};

export default function AdminUsersPage() {
  const [users, setUsers] = useState<Row[]>([]);
  const [staffRole, setStaffRole] = useState("");
  const [query, setQuery] = useState("");
  const [note, setNote] = useState("");
  const [days, setDays] = useState("14");
  const [applications, setApplications] = useState("20");

  async function load(q = query) {
    const data = await api<{ users: Row[]; staff_role: string }>(`/api/admin/users?q=${encodeURIComponent(q)}`);
    setUsers(data.users);
    setStaffRole(data.staff_role);
  }

  useEffect(() => {
    api<{ users: Row[]; staff_role: string }>("/api/admin/users")
      .then((data) => {
        setUsers(data.users);
        setStaffRole(data.staff_role);
      })
      .catch((err) => setNote(err instanceof Error ? err.message : "Unable to load users"));
  }, []);

  async function act(path: string, body?: object) {
    const res = await api<{ temporary_password?: string }>(path, {
      method: "POST",
      body: JSON.stringify(body || {}),
    });
    if (res.temporary_password) setNote(`Temporary password: ${res.temporary_password}`);
    await load();
  }

  async function onSearch(e: FormEvent) {
    e.preventDefault();
    await load(query);
  }

  return (
    <Shell>
      <h1 className="font-display text-4xl">Users</h1>
      <form onSubmit={onSearch} className="mt-6 flex gap-3">
        <label className="block text-sm text-mute flex-1">
          Search
          <input value={query} onChange={(e) => setQuery(e.target.value)} className="auth-field mt-1" placeholder="Email or name" />
        </label>
        <button className="auth-submit self-end">Search</button>
      </form>
      {note && <p className="mt-4 text-sm">{note}</p>}
      <ul className="mt-6 space-y-4">
        {users.map((user) => (
          <li key={user.id} className="rounded-2xl border border-raised/70 p-4 space-y-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-medium">{user.full_name || user.email}</div>
                <span className="rounded-full border border-raised px-2 py-0.5 text-xs uppercase tracking-wide">{user.role}</span>
              </div>
              <div className="text-sm text-mute">
                {user.email} · {user.disabled ? "disabled" : "active"} · MFA {user.mfa_enabled ? "on" : "off"}
                {user.trial.expired ? " · trial expired" : user.trial.active ? " · trial active" : ""}
              </div>
            </div>
            <div className="flex flex-wrap gap-3 text-sm">
              {staffRole === "admin" && (
                <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/${user.disabled ? "enable" : "disable"}`)}>
                  {user.disabled ? "Enable account" : "Disable account"}
                </button>
              )}
              <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-password`)}>Reset password</button>
              <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-mfa`)}>Reset MFA</button>
              {staffRole === "admin" && (
                <label className="text-sm text-mute">
                  Role
                  <select
                    className="mt-1 block px-3 py-2"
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
                  <span className="mt-1 block text-xs max-w-md">
                    Support can search users, reset a password or MFA, view billing, export invoices, and mark an invoice paid or disputed. Support cannot change roles, disable accounts, grant trials, change billing settings, waive or discount invoices, or open System.
                  </span>
                </label>
              )}
            </div>
            {staffRole === "admin" && (
              <div className="grid gap-3 sm:grid-cols-[8rem_10rem_auto] items-end">
                <label className="block text-sm text-mute">
                  Trial days
                  <input value={days} onChange={(e) => setDays(e.target.value)} className="auth-field mt-1" inputMode="numeric" />
                  <span className="mt-1 block text-xs">How many days the trial lasts.</span>
                </label>
                <label className="block text-sm text-mute">
                  Trial applications
                  <input value={applications} onChange={(e) => setApplications(e.target.value)} className="auth-field mt-1" inputMode="numeric" />
                  <span className="mt-1 block text-xs">How many applications the trial allows.</span>
                </label>
                <button
                  className="underline text-sm mb-6"
                  onClick={() => act(`/api/admin/users/${user.id}/trial`, { days: Number(days) || null, applications: Number(applications) || null })}
                >
                  Grant trial
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Shell>
  );
}
