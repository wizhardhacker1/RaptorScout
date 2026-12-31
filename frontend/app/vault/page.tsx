"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Status = {
  mfa_enabled: boolean;
  backup_codes_remaining: number;
  items: { provider: string; kind: string; key_age_days: number | null; rotation_due: boolean; last4: string }[];
};

export default function VaultPage() {
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    api<Status>("/api/vault/status").then(setStatus).catch(() => setStatus(null));
  }, []);

  return (
    <Shell>
      <p className="text-mute text-sm">Credentials</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Vault status</h1>
      {status && (
        <div className="mt-8 space-y-3">
          <p>MFA {status.mfa_enabled ? "on" : "off"} · recovery codes left {status.backup_codes_remaining}</p>
          {status.items.map((item) => (
            <div key={`${item.kind}-${item.provider}`} className="panel p-4">
              {item.provider} · age {item.key_age_days ?? "n/a"} days {item.rotation_due ? "· rotation due" : ""} {item.last4 ? `· ••••${item.last4}` : ""}
            </div>
          ))}
        </div>
      )}
    </Shell>
  );
}
