"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api, ensureCsrf } from "@/lib/api";

export default function LoginPage() {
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
    <AuthCard title="Sign in">
      <form onSubmit={onSubmit} method="post" className="space-y-4">
        <label className="block text-sm text-mute">
          Email
          <input name="email" type="email" required className="mt-1 w-full px-3 py-2" />
        </label>
        <label className="block text-sm text-mute">
          Password
          <input name="password" type="password" required className="mt-1 w-full px-3 py-2" />
        </label>
        {error && <p className="text-sm">{error}</p>}
        <button className="w-full bg-ink text-bg py-2 font-medium">Continue</button>
      </form>
      <p className="mt-4 text-sm text-mute">
        New here? <Link href="/register" className="text-ink underline">Create an account</Link>
      </p>
    </AuthCard>
  );
}
