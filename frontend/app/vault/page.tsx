"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Item = {
  provider: string;
  kind: string;
  key_age_days: number | null;
  key_version?: number;
  rotation_due: boolean;
  last4: string;
};

type Status = {
  mfa_enabled: boolean;
  backup_codes_remaining: number;
  rotate_after_days: number;
  items: Item[];
};

export default function VaultPage() {
  const [status, setStatus] = useState<Status | null>(null);
  const [days, setDays] = useState("90");
  const [note, setNote] = useState("");
  const [open, setOpen] = useState("");

  async function load() {
    const data = await api<Status>("/api/vault/status");
    setStatus(data);
    setDays(String(data.rotate_after_days || 90));
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch(() => setStatus(null));
  }, []);

  async function rotate(e: FormEvent<HTMLFormElement>, item: Item) {
    e.preventDefault();
    const secret = String(new FormData(e.currentTarget).get("secret") || "");
    try {
      const result = await api<{ verified: boolean; key_version: number; retired_version: number }>("/api/vault/rotate", {
        method: "POST",
        body: JSON.stringify({ kind: item.kind, provider: item.provider, secret }),
      });
      setNote(result.verified ? `Rotated ${item.provider}. New key version ${result.key_version}. Previous version ${result.retired_version} is retired.` : "Rotation was not verified.");
      setOpen("");
      await load();
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Rotation failed");
    }
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Credentials</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Vault status</h1>
      {status && (
        <div className="mt-8 space-y-3">
          <p>MFA {status.mfa_enabled ? "on" : "off"} · recovery codes left {status.backup_codes_remaining}</p>
          <label className="block text-sm text-mute max-w-xs">
            Warn when a secret is older than this many days
            <input className="mt-1 block w-full px-3 py-2" value={days} onChange={(e) => setDays(e.target.value)} inputMode="numeric" />
          </label>
          <button
            className="text-sm underline"
            onClick={async () => {
              await api("/api/vault/rotate-days", { method: "PUT", body: JSON.stringify({ days: Number(days) || 90 }) });
              await load();
            }}
          >
            Save warning age
          </button>
          {note && <p className="text-sm">{note}</p>}
          {status.items.map((item) => (
            <div key={`${item.kind}-${item.provider}`} className="panel p-4">
              <p>
                {item.provider} · version {item.key_version ?? "n/a"} · age {item.key_age_days ?? "n/a"} days
                {item.rotation_due ? " · rotation due" : ""} {item.last4 ? ` · ••••${item.last4}` : ""}
              </p>
              <button className="mt-2 text-sm underline" onClick={() => setOpen(open === item.provider ? "" : item.provider)}>
                Rotate
              </button>
              {open === item.provider && (
                <form className="mt-3 space-y-2" onSubmit={(e) => rotate(e, item)}>
                  <label className="block text-sm text-mute">
                    New secret
                    <input name="secret" type="password" autoComplete="off" className="mt-1 block w-full px-3 py-2" />
                  </label>
                  <p className="text-xs text-mute">The new value is encrypted, checked, and the previous version is retired. It is not shown again.</p>
                  <button className="rounded-full bg-ink text-bg px-4 py-2 text-sm">Save rotation</button>
                </form>
              )}
            </div>
          ))}
        </div>
      )}
    </Shell>
  );
}
