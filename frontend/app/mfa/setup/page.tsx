"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function MFASetupPage() {
  const router = useRouter();
  const [qr, setQr] = useState("");
  const [secret, setSecret] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ qr_svg: string; secret: string }>("/api/auth/mfa/setup", { method: "POST" })
      .then((data) => {
        setQr(data.qr_svg);
        setSecret(data.secret);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to start MFA setup"));
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const res = await api<{ recovery_codes: string[] }>("/api/auth/mfa/verify-setup", {
        method: "POST",
        body: JSON.stringify({ code: form.get("code") }),
      });
      setCodes(res.recovery_codes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid code");
    }
  }

  return (
    <AuthCard title="Set up MFA">
      {qr && (
        <div
          className="mfa-qr mx-auto bg-white p-2 w-48 h-48 rounded-2xl [&>svg]:w-full [&>svg]:h-full"
          dangerouslySetInnerHTML={{ __html: qr }}
        />
      )}
      {secret && <p className="mt-3 text-xs text-mute break-all">Secret: {secret}</p>}
      {!codes ? (
        <form onSubmit={onSubmit} className="mt-6 space-y-5">
          <label className="block text-sm text-mute">
            Authenticator code
            <input name="code" required className="auth-field mt-2" />
          </label>
          {error && <p className="text-sm">{error}</p>}
          <button className="auth-submit">Verify and enable <span aria-hidden="true">→</span></button>
        </form>
      ) : (
        <div className="mt-6 space-y-3">
          <p className="text-sm text-mute">Store these one-time recovery codes. They will not be shown again.</p>
          <ul className="grid grid-cols-2 gap-2 text-sm">
            {codes.map((c) => (
              <li key={c} className="bg-raised px-2 py-1 font-mono">
                {c}
              </li>
            ))}
          </ul>
          <button onClick={() => router.push("/onboarding")} className="auth-submit">
            Continue to onboarding <span aria-hidden="true">→</span>
          </button>
        </div>
      )}
    </AuthCard>
  );
}
