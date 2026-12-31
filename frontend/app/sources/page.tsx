"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = {
  source: string;
  mode: string;
  success_count: number;
  error_count: number;
  last_error: string;
  note: string;
  jobs_24h: number;
};

export default function SourcesPage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [paused, setPaused] = useState<string[]>([]);
  const [autoApply, setAutoApply] = useState(false);
  const [log, setLog] = useState<{ action: string; source: string; created_at: string | null }[]>([]);

  useEffect(() => {
    api<Row[]>("/api/sources/health").then(setRows).catch(() => setRows([]));
    api<{ paused_sources: string[]; auto_apply: boolean }>("/api/sources/pauses")
      .then((data) => {
        setPaused(data.paused_sources);
        setAutoApply(data.auto_apply);
      })
      .catch(() => setPaused([]));
    api<{ action: string; source: string; created_at: string | null }[]>("/api/sources/apply-log").then(setLog).catch(() => setLog([]));
  }, []);

  async function pause(source: string, next: boolean) {
    const data = await api<{ paused_sources: string[]; auto_apply: boolean }>("/api/sources/pauses", {
      method: "POST",
      body: JSON.stringify({ source, paused: next }),
    });
    setPaused(data.paused_sources);
    setAutoApply(data.auto_apply);
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Discovery</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Source health</h1>
      <p className="mt-3 text-mute">Greenhouse, Lever, and Ashby boards skew toward technology roles. Failures stay visible below.</p>
      <button
        className="mt-4 text-sm underline"
        onClick={async () => {
          const data = await api<{ paused_sources: string[]; auto_apply: boolean }>("/api/sources/pauses", {
            method: "POST",
            body: JSON.stringify({ source: "all", paused: false, global_pause: autoApply }),
          });
          setAutoApply(data.auto_apply);
        }}
      >
        {autoApply ? "Pause auto-apply globally" : "Resume auto-apply globally"}
      </button>
      <div className="mt-8 space-y-3">
        {rows.map((row) => (
          <article key={row.source} className="panel p-4">
            <div className="flex justify-between">
              <h2 className="text-lg">{row.source}</h2>
              <span className="text-mute text-sm">{row.mode}</span>
            </div>
            <p className="text-sm mt-2">Runs ok {row.success_count} · errors {row.error_count} · jobs 24h {row.jobs_24h}</p>
            {row.last_error && <p className="text-sm mt-2">Last failure: {row.last_error}</p>}
            {row.note && <p className="text-sm text-mute mt-2">{row.note}</p>}
            <button className="mt-2 text-sm underline" onClick={() => pause(row.source, !paused.includes(row.source))}>
              {paused.includes(row.source) ? "Resume auto-apply" : "Pause auto-apply"}
            </button>
          </article>
        ))}
      </div>
      <h2 className="font-display text-2xl mt-10">Apply log</h2>
      <ul className="mt-4 space-y-2 text-sm">
        {log.map((row, index) => (
          <li key={`${row.action}-${index}`}>{row.created_at} · {row.source} · {row.action}</li>
        ))}
      </ul>
    </Shell>
  );
}
