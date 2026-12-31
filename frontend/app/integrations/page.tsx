"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = { provider: string; last4: string; status: string; last_error: string };

const PROVIDERS = ["llm", "adzuna", "jooble", "careerjet", "usajobs", "muse", "webhook", "sms", "smtp"];

export default function IntegrationsPage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [provider, setProvider] = useState("adzuna");
  const [secret, setSecret] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    setRows(await api<Row[]>("/api/integrations"));
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch((err) => setMessage(err instanceof Error ? err.message : "Failed"));
  }, []);

  async function save(e: FormEvent) {
    e.preventDefault();
    const config = provider === "adzuna" ? { app_id: "user", app_key: secret } : { api_key: secret, url: secret };
    const saved = await api<{ last4: string }>(`/api/integrations/${provider}`, { method: "PUT", body: JSON.stringify({ config }) });
    setSecret("");
    setMessage(`Saved. Last 4: ${saved.last4}`);
    await load();
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Settings</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Integrations</h1>
      <form onSubmit={save} className="panel mt-8 p-6 grid gap-3">
        <select className="px-3 py-2" value={provider} onChange={(e) => setProvider(e.target.value)}>
          {PROVIDERS.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <input className="px-3 py-2" type="password" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="Secret or key" />
        <button className="rounded-full bg-ink text-bg px-4 py-2 w-fit">Save key</button>
        {message && <p className="text-sm text-mute">{message}</p>}
      </form>
      <div className="mt-6 space-y-2">
        {rows.map((row) => (
          <div key={row.provider} className="panel p-4 flex justify-between">
            <span>{row.provider}</span>
            <span className="text-mute">••••{row.last4} · {row.status}{row.last_error ? ` · ${row.last_error}` : ""}</span>
          </div>
        ))}
      </div>
    </Shell>
  );
}
