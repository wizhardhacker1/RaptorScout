"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function ChangePasswordPage() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const res = await api<{ next: string }>("/api/auth/password", {
        method: "POST",
        body: JSON.stringify({
          current_password: form.get("current_password"),
          new_password: form.get("new_password"),
        }),
      });
      router.push(res.next || "/tracker");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password");
    }
  }

  return (
    <AuthCard title="Choose a new password">
      <form onSubmit={onSubmit} className="space-y-5">
        <label className="block text-sm text-mute">
          Temporary password
          <input name="current_password" type="password" required className="auth-field mt-2" />
        </label>
        <label className="block text-sm text-mute">
          New password
          <input name="new_password" type="password" minLength={12} required className="auth-field mt-2" />
        </label>
        {error && <p className="text-sm">{error}</p>}
        <button className="auth-submit">Save password</button>
      </form>
    </AuthCard>
  );
}
