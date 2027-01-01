"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = { provider: string; last4: string; status: string; last_error: string; last_test_at?: string | null; public_meta?: Record<string, string> };

type Field = { name: string; label: string; secret?: boolean; optional?: boolean; placeholder?: string; options?: string[] };

type Guide = {
  id: string;
  title: string;
  summary: string;
  fields: Field[];
  advanced: Field[];
};

const AI_MODELS: Record<string, string[]> = {
  xai: ["grok-4-1-fast-non-reasoning", "grok-4", "grok-3"],
  openai: ["gpt-4.1-mini", "gpt-4.1", "gpt-4o"],
  anthropic: ["claude-sonnet-4-5", "claude-opus-4-5", "claude-haiku-4-5"],
  openai_compat: [],
};

const GUIDES: Guide[] = [
  {
    id: "adzuna",
    title: "Adzuna",
    summary: "Job search needs both the Adzuna application ID and application key.",
    fields: [
      { name: "app_id", label: "Application ID" },
      { name: "app_key", label: "Application key", secret: true },
    ],
    advanced: [],
  },
  {
    id: "jooble",
    title: "Jooble",
    summary: "Jooble search uses one API key.",
    fields: [{ name: "api_key", label: "API key", secret: true }],
    advanced: [],
  },
  {
    id: "careerjet",
    title: "Careerjet",
    summary: "Careerjet search uses the affiliate ID from your Careerjet account.",
    fields: [{ name: "affiliate_id", label: "Affiliate ID", secret: true }],
    advanced: [],
  },
  {
    id: "usajobs",
    title: "USAJOBS",
    summary: "USAJOBS requires the email on the API account and the authorization key.",
    fields: [
      { name: "email", label: "Account email" },
      { name: "api_key", label: "Authorization key", secret: true },
    ],
    advanced: [],
  },
  {
    id: "muse",
    title: "The Muse",
    summary: "The Muse public job feed works without a key. Add a key only if your account requires one.",
    fields: [{ name: "api_key", label: "API key", secret: true, optional: true }],
    advanced: [],
  },
  {
    id: "smtp",
    title: "Email (SMTP)",
    summary: "Outgoing mail needs a host, port, security mode, and from address. Username and password are optional.",
    fields: [
      { name: "host", label: "SMTP host", placeholder: "smtp.example.com" },
      { name: "port", label: "Port", placeholder: "587" },
      { name: "security", label: "Security", options: ["starttls", "ssl", "none"] },
      { name: "from_addr", label: "From address", placeholder: "jobs@example.com" },
    ],
    advanced: [
      { name: "username", label: "Username", optional: true },
      { name: "password", label: "Password", secret: true, optional: true },
    ],
  },
  {
    id: "sms",
    title: "SMS",
    summary: "Text alerts need the account SID, auth token, and the sending number.",
    fields: [
      { name: "account_sid", label: "Account SID", secret: true },
      { name: "auth_token", label: "Auth token", secret: true },
      { name: "from_number", label: "From number" },
    ],
    advanced: [],
  },
  {
    id: "webhook",
    title: "Webhook",
    summary: "Send application events to an HTTPS URL. A signing secret is created when you save.",
    fields: [{ name: "url", label: "HTTPS URL", placeholder: "https://example.com/hooks/raptorscout" }],
    advanced: [],
  },
];

export default function IntegrationsPage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [open, setOpen] = useState("adzuna");
  const [aiProvider, setAiProvider] = useState("xai");
  const [agentToken, setAgentToken] = useState("");
  const [message, setMessage] = useState("");
  const [aiNote, setAiNote] = useState("");
  const guide = useMemo(() => GUIDES.find((item) => item.id === open) || GUIDES[0], [open]);
  const saved = rows.find((row) => row.provider === guide.id);

  async function load() {
    setRows(await api<Row[]>("/api/integrations"));
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch((err) => setMessage(err instanceof Error ? err.message : "Failed"));
  }, []);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const config: Record<string, string> = {};
    for (const field of [...guide.fields, ...guide.advanced]) {
      const value = String(form.get(field.name) || "").trim();
      if (value) config[field.name] = value;
    }
    try {
      const result = await api<{ last4: string; signing_secret_once?: string }>(`/api/integrations/${guide.id}`, {
        method: "PUT",
        body: JSON.stringify({ config }),
      });
      setMessage(result.signing_secret_once ? `Saved. Signing secret, shown once: ${result.signing_secret_once}` : `Saved. Last 4: ${result.last4 || "none"}`);
      await load();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not save");
    }
  }

  async function test() {
    try {
      const result = await api<{ ok: boolean; mode: string }>(`/api/integrations/${guide.id}/test`, { method: "POST" });
      setMessage(result.ok ? `Connection test passed (${result.mode}).` : "Connection test failed.");
      await load();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Connection test failed");
    }
  }

  function fieldControl(field: Field) {
    const current = field.secret ? "" : saved?.public_meta?.[field.name] || "";
    return (
      <label key={field.name} className="block text-sm text-mute">
        {field.label}
        {field.optional ? " (optional)" : ""}
        {field.options ? (
          <select name={field.name} defaultValue={current || field.options[0]} className="mt-1 block w-full px-3 py-2">
            {field.options.map((option) => (
              <option key={option} value={option}>
                {option === "starttls" ? "STARTTLS" : option === "ssl" ? "SSL" : option === "none" ? "None" : option}
              </option>
            ))}
          </select>
        ) : (
          <input
            name={field.name}
            type={field.secret ? "password" : "text"}
            defaultValue={current}
            placeholder={field.secret && saved ? "Saved. Leave blank to keep it." : field.placeholder}
            className="mt-1 block w-full px-3 py-2"
            autoComplete="off"
          />
        )}
      </label>
    );
  }

  const ai = rows.find((row) => row.provider === "llm");
  const aiStatus = !ai
    ? "Not configured"
    : ai.status === "failing"
      ? `Error: ${ai.last_error || "The last test failed."}`
      : ai.last_test_at
        ? "Connected"
        : "Saved, not tested";

  async function saveAi(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const config: Record<string, string> = {
      provider: aiProvider,
      model: String(form.get("model") || ""),
      api_key: String(form.get("api_key") || ""),
    };
    if (aiProvider === "openai_compat") config.base_url = String(form.get("base_url") || "");
    try {
      await api("/api/integrations/llm", { method: "PUT", body: JSON.stringify({ config }) });
      setMessage("AI key saved. It will not be shown again.");
      await load();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not save the AI key");
    }
  }

  async function testAi() {
    setAiNote("Testing…");
    try {
      const result = await api<{ detail?: string; ok?: boolean }>("/api/integrations/llm/test", { method: "POST" });
      setAiNote(result.detail || "Connected.");
      await load();
    } catch (err) {
      setAiNote(err instanceof Error ? err.message : "AI connection test failed");
      await load();
    }
  }

  async function createAgentToken() {
    const created = await api<{ token: string }>("/api/agent-tokens", { method: "POST", body: JSON.stringify({ name: "agent" }) });
    setAgentToken(created.token);
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Settings</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Integrations</h1>
      <section className="panel mt-8 p-6 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-2xl">AI</h2>
            <p className="mt-2 text-sm text-mute">AI drafts resume summaries, explains job matches, tailors application materials, and suggests answers. The key is encrypted and never shown again.</p>
          </div>
          <p className="text-sm">{aiStatus}</p>
        </div>
        {aiNote && <p className="text-sm">{aiNote}</p>}
        <form onSubmit={saveAi} className="grid gap-3 md:grid-cols-2">
          <label className="text-sm text-mute">Provider
            <select className="mt-1 block w-full px-3 py-2" value={aiProvider} onChange={(e) => setAiProvider(e.target.value)}>
              <option value="xai">xAI</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="openai_compat">OpenAI-compatible endpoint</option>
            </select>
          </label>
          <label className="text-sm text-mute">Model
            {AI_MODELS[aiProvider].length ? (
              <select name="model" className="mt-1 block w-full px-3 py-2" defaultValue={ai?.public_meta?.model || AI_MODELS[aiProvider][0]}>
                {AI_MODELS[aiProvider].map((model) => <option key={model}>{model}</option>)}
              </select>
            ) : (
              <input name="model" className="mt-1 block w-full px-3 py-2" placeholder="Model name" defaultValue={ai?.public_meta?.model || ""} />
            )}
          </label>
          {aiProvider === "openai_compat" && (
            <label className="text-sm text-mute md:col-span-2">HTTPS base URL
              <input name="base_url" className="mt-1 block w-full px-3 py-2" placeholder="https://llm.example.com/v1" defaultValue={ai?.public_meta?.base_url || ""} />
            </label>
          )}
          <label className="text-sm text-mute md:col-span-2">API key
            <input name="api_key" type="password" autoComplete="off" className="mt-1 block w-full px-3 py-2" placeholder={ai ? "Saved. Leave blank to keep it." : "Paste the provider key"} />
          </label>
          <div className="flex gap-3 md:col-span-2">
            <button className="rounded-full bg-ink text-bg px-4 py-2">Save AI key</button>
            <button type="button" className="rounded-full border border-raised px-4 py-2" onClick={testAi}>Test</button>
          </div>
        </form>
        <div className="border-t border-raised pt-4">
          <h3 className="text-lg">Bring your own agent</h3>
          <p className="mt-1 text-sm text-mute">Create a token for an external agent. The token is shown once. See Docs for the agent API.</p>
          <button type="button" className="mt-3 text-sm underline" onClick={createAgentToken}>Create agent token</button>
          {agentToken && <p className="mt-2 text-sm break-all">Token, shown once: {agentToken}</p>}
        </div>
      </section>
      <p className="mt-8 text-sm text-mute">Other services</p>
      <div className="mt-4 grid gap-6 lg:grid-cols-[16rem_1fr]">
        <div className="space-y-2">
          {GUIDES.map((item) => {
            const row = rows.find((entry) => entry.provider === item.id);
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setOpen(item.id)}
                className={`w-full text-left rounded-2xl px-4 py-3 ${open === item.id ? "bg-ink text-bg" : "panel"}`}
              >
                <div>{item.title}</div>
                <div className={`text-xs ${open === item.id ? "text-bg/70" : "text-mute"}`}>{row ? row.status : "Not connected"}</div>
              </button>
            );
          })}
        </div>
        <form key={guide.id} onSubmit={save} className="panel p-6 space-y-4">
          <h2 className="text-2xl">{guide.title}</h2>
          <p className="text-sm text-mute">{guide.summary}</p>
          {guide.fields.map(fieldControl)}
          {guide.advanced.length > 0 && (
            <details>
              <summary className="cursor-pointer text-sm">Advanced</summary>
              <div className="mt-3 space-y-3">{guide.advanced.map(fieldControl)}</div>
            </details>
          )}
          <div className="flex gap-3">
            <button className="rounded-full bg-ink text-bg px-4 py-2">Save</button>
            <button type="button" className="rounded-full border border-raised px-4 py-2" onClick={test}>
              Test connection
            </button>
          </div>
          {saved && <p className="text-sm text-mute">Saved secret ends in {saved.last4 || "n/a"}.</p>}
          {message && <p className="text-sm">{message}</p>}
        </form>
      </div>
    </Shell>
  );
}
