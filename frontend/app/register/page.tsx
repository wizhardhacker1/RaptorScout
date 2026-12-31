"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api, ensureCsrf } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      await ensureCsrf();
      await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
          full_name: form.get("full_name"),
        }),
      });
      router.push("/mfa/setup");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    }
  }

  return (
    <AuthCard title="Create account">
      <form onSubmit={onSubmit} method="post" className="space-y-5">
        <label className="block text-sm text-mute">
          Full name
          <input name="full_name" required className="auth-field mt-2" />
        </label>
        <label className="block text-sm text-mute">
          Email
          <input name="email" type="email" required className="auth-field mt-2" />
        </label>
        <label className="block text-sm text-mute">
          Password (12+ characters)
          <input name="password" type="password" minLength={12} required className="auth-field mt-2" />
        </label>
        {error && <p className="text-sm text-ink">{error}</p>}
        <button className="auth-submit">Register <span aria-hidden="true">→</span></button>
      </form>
      <p className="mt-4 text-sm text-mute">
        Already flying? <Link href="/login" className="text-ink underline">Sign in</Link>
      </p>
    </AuthCard>
  );
}
