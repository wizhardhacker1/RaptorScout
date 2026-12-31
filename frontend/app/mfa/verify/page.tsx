"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function MFAVerifyPage() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const res = await api<{ next: string }>("/api/auth/mfa/verify", {
        method: "POST",
        body: JSON.stringify({ code: form.get("code") }),
      });
      router.push(res.next || "/tracker");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid code");
    }
  }

  return (
    <AuthCard title="Verify MFA">
      <form onSubmit={onSubmit} className="space-y-5">
        <label className="block text-sm text-mute">
          Authenticator code
          <input name="code" required className="auth-field mt-2" />
        </label>
        {error && <p className="text-sm">{error}</p>}
        <button className="auth-submit">Verify <span aria-hidden="true">→</span></button>
      </form>
      <p className="mt-4 text-sm text-mute">
        Lost your device? <Link href="/mfa/recovery" className="text-ink underline">Use a recovery code</Link>
      </p>
    </AuthCard>
  );
}
