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

  useEffect(() => {
    api<Row[]>("/api/sources/health").then(setRows).catch(() => setRows([]));
  }, []);

  return (
    <Shell>
      <p className="text-mute text-sm">Discovery</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Source health</h1>
      <p className="mt-3 text-mute">Greenhouse, Lever, and Ashby boards skew toward technology roles. Failures stay visible below.</p>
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
          </article>
        ))}
      </div>
    </Shell>
  );
}
