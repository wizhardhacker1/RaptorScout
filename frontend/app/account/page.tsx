"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api, currentUser, ensureCsrf, type User } from "@/lib/api";

export default function AccountPage() {
  const [user, setUser] = useState<User | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    currentUser().then(setUser);
  }, []);

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const file = form.get("avatar");
    if (!(file instanceof File)) return;
    const body = new FormData();
    body.append("file", file);
    const csrf = await ensureCsrf();
    const res = await fetch("/api/auth/avatar", {
      method: "POST",
      body,
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    });
    if (!res.ok) {
      setError("Could not update profile picture");
      return;
    }
    setUser(await currentUser());
  }

  async function regen(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const res = await api<{ recovery_codes: string[] }>("/api/auth/mfa/recovery-codes", {
        method: "POST",
        body: JSON.stringify({ code: form.get("code") }),
      });
      setCodes(res.recovery_codes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate codes");
    }
  }

  const initials = (user?.full_name || user?.email || "?").slice(0, 2).toUpperCase();
  const trial = user?.trial;

  return (
    <Shell>
      <h1 className="font-display text-4xl">Account</h1>
      <div className="mt-6 flex items-center gap-4">
        {user?.has_avatar ? (
          <img src="/api/auth/avatar" alt="" width={64} height={64} className="rounded-full" />
        ) : (
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-raised">{initials}</div>
        )}
        <div>
          <div>{user?.full_name}</div>
          <div className="text-sm text-mute">{user?.email}</div>
        </div>
      </div>
      {trial && (trial.active || trial.expired) && (
        <p className="mt-4 text-sm">
          Trial {trial.expired ? "expired" : "active"}
          {trial.ends_at ? ` until ${trial.ends_at}` : ""}
          {trial.application_limit != null ? ` · ${trial.applications_used}/${trial.application_limit} applications` : ""}
          {trial.expired ? ". Auto-apply is paused until billing is set up." : ""}
        </p>
      )}
      <form onSubmit={upload} className="mt-8 space-y-3">
        <label className="block text-sm text-mute">
          Profile picture (JPEG, PNG, or WebP, up to 2 MB)
          <input name="avatar" type="file" accept="image/jpeg,image/png,image/webp" required className="mt-2 block" />
        </label>
        <button className="auth-submit">Upload picture</button>
      </form>
      <form onSubmit={regen} className="mt-8 space-y-3">
        <label className="block text-sm text-mute">
          Authenticator or recovery code
          <input name="code" required className="auth-field mt-2" />
        </label>
        <button className="auth-submit">Regenerate recovery codes</button>
      </form>
      {codes && (
        <ul className="mt-4 grid grid-cols-2 gap-2 text-sm">
          {codes.map((code) => (
            <li key={code} className="bg-raised px-2 py-1 font-mono">{code}</li>
          ))}
        </ul>
      )}
      {error && <p className="mt-4 text-sm">{error}</p>}
    </Shell>
  );
}
