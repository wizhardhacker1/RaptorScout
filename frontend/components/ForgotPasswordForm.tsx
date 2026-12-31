"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";

export function ForgotPasswordForm() {
  const [message, setMessage] = useState("");
  const [smtp, setSmtp] = useState(true);

  useEffect(() => {
    api<{ smtp_configured: boolean; message: string }>("/api/auth/password-reset")
      .then((data) => {
        setSmtp(data.smtp_configured);
        if (!data.smtp_configured) setMessage(data.message || "Ask an administrator to reset your password.");
      })
      .catch(() => setSmtp(false));
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const res = await api<{ message: string }>("/api/auth/password-reset", {
      method: "POST",
      body: JSON.stringify({ email: form.get("email") }),
    });
    setMessage(res.message);
  }

  return (
    <>
      {!smtp ? (
        <p className="text-sm text-mute">{message || "Ask an administrator to reset your password."}</p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-5">
          <label className="block text-sm text-mute">
            Email
            <input name="email" type="email" required className="auth-field mt-2" />
          </label>
          <button className="auth-submit">Send reset link</button>
          {message && <p className="text-sm">{message}</p>}
        </form>
      )}
      <p className="mt-4 text-sm text-mute">
        <Link href="/login" className="text-ink underline">Back to sign in</Link>
      </p>
    </>
  );
}
