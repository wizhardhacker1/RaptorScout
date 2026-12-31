"use client";

import { FormEvent, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";

export function ResetPasswordForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      await api("/api/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({
          token: params.get("token") || "",
          new_password: form.get("new_password"),
          code: form.get("code"),
        }),
      });
      router.push("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <label className="block text-sm text-mute">
        New password
        <input name="new_password" type="password" minLength={12} required className="auth-field mt-2" />
      </label>
      <label className="block text-sm text-mute">
        Authenticator or recovery code
        <input name="code" required className="auth-field mt-2" />
      </label>
      {error && <p className="text-sm">{error}</p>}
      <button className="auth-submit">Update password</button>
    </form>
  );
}
