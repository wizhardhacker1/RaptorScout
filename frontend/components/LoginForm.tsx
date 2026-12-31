"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { api, ensureCsrf } from "@/lib/api";

export function LoginForm() {
  const router = useRouter();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      await ensureCsrf();
      const res = await api<{ mfa_required: boolean; next: string }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      router.push(res.next || (res.mfa_required ? "/mfa/verify" : "/mfa/setup"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  return (
    <>
      <form onSubmit={onSubmit} className="space-y-5">
        <label className="block text-sm text-mute">
          Email
          <input name="email" type="email" required className="auth-field mt-2" />
        </label>
        <label className="block text-sm text-mute">
          Password
          <input name="password" type="password" required className="auth-field mt-2" />
        </label>
        {error && <p className="text-sm">{error}</p>}
        <button className="auth-submit">Continue <span aria-hidden="true">→</span></button>
      </form>
      <p className="mt-4 text-sm text-mute">
        New here? <Link href="/register" className="text-ink underline">Create an account</Link>
      </p>
      <p className="mt-2 text-sm text-mute">
        <Link href="/forgot-password" className="text-ink underline">Forgot password</Link>
      </p>
    </>
  );
}
