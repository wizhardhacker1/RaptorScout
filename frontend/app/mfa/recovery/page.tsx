"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function MFARecoveryPage() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const res = await api<{ next: string }>("/api/auth/mfa/recovery", {
        method: "POST",
        body: JSON.stringify({ code: form.get("code") }),
      });
      router.push(res.next || "/tracker");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid recovery code");
    }
  }

  return (
    <AuthCard title="Recovery code">
      <form onSubmit={onSubmit} className="space-y-5">
        <label className="block text-sm text-mute">
          One-time recovery code
          <input name="code" required className="auth-field mt-2" />
        </label>
        {error && <p className="text-sm">{error}</p>}
        <button className="auth-submit">Unlock session <span aria-hidden="true">→</span></button>
      </form>
    </AuthCard>
  );
}
