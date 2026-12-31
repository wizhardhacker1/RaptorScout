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
        <input value={query} onChange={(e) => setQuery(e.target.value)} className="auth-field" placeholder="Search email or name" />
        <button className="auth-submit">Search</button>
      </form>
      {note && <p className="mt-4 text-sm">{note}</p>}
      <ul className="mt-6 space-y-4">
        {users.map((user) => (
          <li key={user.id} className="rounded-2xl border border-raised/70 p-4">
            <div className="font-medium">{user.full_name || user.email}</div>
            <div className="text-sm text-mute">
              {user.email} · {user.role} · {user.disabled ? "disabled" : "active"} · MFA {user.mfa_enabled ? "on" : "off"}
              {user.trial.expired ? " · trial expired" : user.trial.active ? " · trial active" : ""}
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-sm">
              {staffRole === "admin" && (
                <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/${user.disabled ? "enable" : "disable"}`)}>
                  {user.disabled ? "Enable" : "Disable"}
                </button>
              )}
              <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-password`)}>Reset password</button>
              <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/reset-mfa`)}>Reset MFA</button>
              {staffRole === "admin" && (
                <>
                  <input value={days} onChange={(e) => setDays(e.target.value)} className="auth-field w-16" aria-label="Trial days" />
                  <input value={applications} onChange={(e) => setApplications(e.target.value)} className="auth-field w-16" aria-label="Trial applications" />
                  <button
                    className="underline"
                    onClick={() => act(`/api/admin/users/${user.id}/trial`, { days: Number(days) || null, applications: Number(applications) || null })}
                  >
                    Grant trial
                  </button>
                  <button className="underline" onClick={() => act(`/api/admin/users/${user.id}/role`, { role: user.role === "support" ? "user" : "support" })}>
                    {user.role === "support" ? "Make user" : "Make support"}
                  </button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
